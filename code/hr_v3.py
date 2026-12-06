#!/usr/bin/env python3
"""hr_v3: 呼吸相位驱动的高次谐波回归抵消（比固定陷波强）
   流程: CSI ratio → 重采样 → SG → 呼吸相位 Hilbert → 谐波基回归去除 → 心跳带谱峰
"""
import sys, os
import numpy as np
from scipy.signal import savgol_filter, butter, filtfilt, hilbert

CACHE = "/mnt/vault/csi_cache"


def load(csi):
    cp = os.path.join(CACHE, os.path.basename(csi) + ".npz")
    d = np.load(cp)
    return d["t"], d["H"]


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
    den = H[:, pair[1], lo:hi]
    den = np.where(np.abs(den) < 1e-6, 1e-6, den)
    C = np.nan_to_num((H[:, pair[0], lo:hi] / den).astype(np.complex64))
    tg, C = resample(t, C, fs)
    C = savgol_filter(C.real, 11, 3, axis=0) + 1j * savgol_filter(C.imag, 11, 3, axis=0)
    return tg, C, fs


def resp_phase(tg, C, fs, band=(0.10, 0.50)):
    """呼吸瞬时相位：取低带能量最强的投影，Hilbert 得解析相位"""
    Xr = bp(C.real - C.real.mean(0), fs, *band)
    Xi = bp(C.imag - C.imag.mean(0), fs, *band)
    P = (np.abs(np.fft.rfft(Xr, axis=0))**2 + np.abs(np.fft.rfft(Xi, axis=0))**2).sum(1)
    fr = np.fft.rfftfreq(len(tg), 1/fs); m = (fr >= band[0]) & (fr <= band[1])
    # 用该频点最强的若干子载波合成呼吸波形
    k = np.argsort(P)[-30:]
    r = (Xr[:, k] * np.cos(np.angle(np.fft.rfft(Xr[:, k], axis=0)[m][np.argmax(P[m])]))).sum(1)
    r = r / (r.std() + 1e-12)
    phi = np.unwrap(np.angle(hilbert(r)))
    return phi, fr[m][np.argmax(P[m])]


def cancel_harmonics(y, phi, kmax=12, fs=30.0):
    """用 sin(kφ), cos(kφ) 作基做最小二乘，减掉呼吸全部谐波"""
    G = [np.ones_like(y)]
    for k in range(2, kmax + 1):
        G.append(np.sin(k * phi)); G.append(np.cos(k * phi))
    G = np.stack(G, 1)
    coef, *_ = np.linalg.lstsq(G, y, rcond=None)
    return y - G @ coef


def estimate(tg, C, fs=30.0, band=(0.8, 2.0), win=None, step=None):
    phi, f0 = resp_phase(tg, C, fs)
    Xr = bp(C.real - C.real.mean(0), fs, *band)
    Xi = bp(C.imag - C.imag.mean(0), fs, *band)
    dur = tg[-1]
    win = win or dur; step = step or win
    out = []
    for s in np.arange(0, max(dur - win, 0) + 1e-9, step):
        m = (tg >= s) & (tg < s + win)
        if m.sum() < fs * 10: continue
        n = m.sum(); phim = phi[m] - phi[m][0]
        phim = phim * (2*np.pi / max(abs(phim).max(), 1e-9)) * (f0 * win)  # 归一化为呼吸周期数
        # 旋转投影角扫描
        best = (-1, 0.0)
        fr = np.fft.rfftfreq(n, 1/fs); mh = (fr >= band[0]) & (fr <= band[1])
        for th in np.linspace(0, np.pi, 24, endpoint=False):
            s_tot = (Xr[m] * np.cos(th) + Xi[m] * np.sin(th)).mean(1)
            s_tot = cancel_harmonics(s_tot, phim, 12, fs)
            P = np.abs(np.fft.rfft(s_tot * np.hanning(n)))**2
            v = P[mh].max() / (np.median(P[mh]) + 1e-12)
            if v > best[0]: best = (v, th, P, s_tot)
        v, th, P, s_tot = best
        i = np.argmax(P[mh])
        out.append((s + win/2, fr[mh][i]*60, v))
    return np.array(out), f0


if __name__ == "__main__":
    csi = sys.argv[1] if len(sys.argv) > 1 else "hr2.csi"
    tg, C, fs = prep(csi)
    phi, f0 = resp_phase(tg, C, fs)
    print(f"[{os.path.basename(csi)}] {tg[-1]:.1f}s, 呼吸峰 {f0*60:.1f} 次/分, "
          f"呼吸相位范围 {np.degrees(phi.max()-phi.min()):.0f}°")
    res, _ = estimate(tg, C, fs)
    for a, b, c in res:
        print(f"  整段: {b:6.1f} bpm  SNR={c:5.1f}")
    res2, _ = estimate(tg, C, fs, win=20.0, step=5.0)
    if len(res2):
        print(f"\n{'t(s)':>6} {'HR':>7} {'SNR':>6}")
        for a, b, c in res2: print(f"{a:6.1f} {b:7.1f} {c:6.1f}")
