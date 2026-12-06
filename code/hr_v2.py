#!/usr/bin/env python3
"""hr_v2: 呼吸谐波陷波 + 投影角优化 + HSR软加权 + 逐拍检测"""
import sys, os
import numpy as np
from scipy.signal import (savgol_filter, butter, filtfilt, iirnotch,
                          find_peaks, medfilt)

CACHE = "/mnt/vault/csi_cache"


def load(csi):
    cp = os.path.join(CACHE, os.path.basename(csi) + ".npz")
    if os.path.exists(cp):
        d = np.load(cp); return d["t"], d["H"]
    raise SystemExit("先跑一次 hr_paper.py 生成缓存")


def resample(t, X, fs):
    tg = np.arange(t[0], t[-1], 1.0 / fs)
    idx = np.searchsorted(t, tg).clip(1, len(t) - 1)
    w = ((tg - t[idx-1]) / (t[idx] - t[idx-1])).astype(np.float32)[:, None]
    return tg, X[idx-1] * (1 - w) + X[idx] * w


def bp(x, fs, lo, hi, order=4):
    b, a = butter(order, [lo/(fs/2), hi/(fs/2)], btype="band")
    return filtfilt(b, a, x, axis=0)


def prep(csi, pair=(0, 1), fs=30.0):
    t, H = load(csi)
    tones = H.shape[2]
    lo, hi = tones // 8, tones - tones // 8
    Hn = np.where(np.abs(H[:, pair[1], lo:hi]) < 1e-6, 1e-6, H[:, pair[1], lo:hi])
    C = np.nan_to_num((H[:, pair[0], lo:hi] / Hn).astype(np.complex64))
    tg, C = resample(t, C, fs)
    C = savgol_filter(C.real, 11, 3, axis=0) + 1j * savgol_filter(C.imag, 11, 3, axis=0)
    return tg, C, fs


def resp_freq(tg, C, fs):
    """呼吸基频：对复数比值的幅度+相位能量做低带谱峰"""
    lo, hi = 0.08, 0.60
    Xr = bp(C.real - C.real.mean(0), fs, lo, hi)
    Xi = bp(C.imag - C.imag.mean(0), fs, lo, hi)
    P = (np.abs(np.fft.rfft(Xr * np.hanning(len(tg))[:, None], axis=0))**2 +
         np.abs(np.fft.rfft(Xi * np.hanning(len(tg))[:, None], axis=0))**2).sum(1)
    fr = np.fft.rfftfreq(len(tg), 1/fs)
    m = (fr >= lo) & (fr <= hi)
    return fr[m][np.argmax(P[m])]


def notch_harmonics(x, fs, f0, band, q=30):
    y = x.copy()
    k = 2
    while k * f0 < band[1] + 0.2:
        f = k * f0
        if f >= band[0] - 0.05:
            b, a = iirnotch(f, q, fs)
            y = filtfilt(b, a, y, axis=0)
        k += 1
    return y


def best_angle(Xr, Xi, fs, band, n_ang=72):
    """扫描投影角，选心跳带谱峰 SNR 最大的方向"""
    n = Xr.shape[0]
    fr = np.fft.rfftfreq(n, 1/fs)
    m = (fr >= band[0]) & (fr <= band[1])
    win = np.hanning(n)[:, None]
    best, best_ang = -1, 0.0
    for th in np.linspace(0, np.pi, n_ang, endpoint=False):
        s = Xr * np.cos(th) + Xi * np.sin(th)
        P = np.abs(np.fft.rfft(s * win, axis=0))**2
        snr = P[m].max(0) / (np.median(P[m], axis=0) + 1e-12)
        v = np.median(snr)
        if v > best:
            best, best_ang = v, th
    return best_ang


def hsr_weights(Xr, Xi, fs, band, resp_band=(0.1, 0.5)):
    n = Xr.shape[0]
    fr = np.fft.rfftfreq(n, 1/fs)
    mhb = (fr >= band[0]) & (fr <= band[1]); mrs = (fr >= resp_band[0]) & (fr <= resp_band[1])
    Pr = (np.abs(np.fft.rfft(Xr * np.hanning(n)[:, None], axis=0))**2 +
          np.abs(np.fft.rfft(Xi * np.hanning(n)[:, None], axis=0))**2)
    hb = Pr[mhb].sum(0)
    rs = Pr[mrs].sum(0) + 1e-12
    w = hb / rs
    w = np.clip(w, 0, np.percentile(w, 95))
    return w / (w.sum() + 1e-12)


def run(csi, win=60.0, step=5.0, fs=30.0, band=(0.8, 2.0)):
    tg, C, fs = prep(csi, fs=fs)
    dur = tg[-1]
    f0 = resp_freq(tg, C, fs)
    print(f"[{os.path.basename(csi)}] {dur:.1f}s | 呼吸基频 {f0*60:.1f} 次/分 → 陷波 {[round(k*f0,3) for k in range(2,10) if k*f0<2.2]}")
    out = []
    for s in np.arange(0, max(dur - win, 0) + 1e-9, step):
        m = (tg >= s) & (tg < s + win)
        if m.sum() < fs * 20: continue
        Cs = C[m]; n = Cs.shape[0]
        Xr = Cs.real - Cs.real.mean(0); Xi = Cs.imag - Cs.imag.mean(0)
        Xr = notch_harmonics(Xr, fs, f0, band)
        Xi = notch_harmonics(Xi, fs, f0, band)
        w = hsr_weights(Xr, Xi, fs, band)
        th = best_angle(bp(Xr, fs, *band), bp(Xi, fs, *band), fs, band)
        s_tot = (Xr * np.cos(th) + Xi * np.sin(th)) @ w
        s_tot = bp(s_tot[:, None], fs, *band)[:, 0]
        P = np.abs(np.fft.rfft(s_tot * np.hanning(n)))**2
        fr = np.fft.rfftfreq(n, 1/fs); m2 = (fr >= band[0]) & (fr <= band[1])
        i = np.argmax(P[m2])
        out.append((s + win/2, fr[m2][i] * 60, P[m2][i] / (np.median(P[m2]) + 1e-12)))
    return np.array(out), f0


def beats(csi, fs=30.0, band=(0.8, 2.2)):
    tg, C, fs = prep(csi, fs=fs)
    f0 = resp_freq(tg, C, fs)
    Xr = C.real - C.real.mean(0); Xi = C.imag - C.imag.mean(0)
    Xr = notch_harmonics(Xr, fs, f0, band); Xi = notch_harmonics(Xi, fs, f0, band)
    w = hsr_weights(Xr, Xi, fs, band)
    th = best_angle(bp(Xr, fs, *band), bp(Xi, fs, *band), fs, band)
    s = bp(((Xr * np.cos(th) + Xi * np.sin(th)) @ w)[:, None], fs, *band)[:, 0]
    s = (s - s.mean()) / (s.std() + 1e-12)
    pk, _ = find_peaks(s, distance=int(0.42 * fs), prominence=0.5, height=0.2)
    iv = np.diff(pk) / fs
    return tg, s, pk, iv, f0


if __name__ == "__main__":
    csi = sys.argv[1] if len(sys.argv) > 1 else "hr2.csi"
    res, f0 = run(csi)
    print(f"{'t(s)':>6} {'HR':>7} {'SNR':>7}")
    for a, b, c in res:
        print(f"{a:6.1f} {b:7.1f} {c:7.1f}")
    if len(res):
        t, hr = res[:, 0], res[:, 1]
        base = hr[t < 60]; post = hr[t > 100]
        print(f"\n基线(0-60s) {np.median(base):.1f} bpm" + (f" | 运动后(>100s) {np.median(post):.1f} bpm" if len(post) else ""))
    tg2, s, pk, iv, _ = beats(csi)
    if len(iv) > 5:
        print(f"\n逐拍检测: {len(pk)} 拍, RR 中位 {np.median(iv):.3f}s → {60/np.median(iv):.1f} bpm, "
              f"变异系数 {iv.std()/iv.mean()*100:.1f}%")
