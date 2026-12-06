#!/usr/bin/env python3
"""按 Sensors 2024 (PMC11013971) 的流程做心率估计：
   降采样30Hz → CSI ratio → SG滤波 → 旋转投影 → 频域子载波选择(HSR/CME) → 加权融合
"""
import sys, os, time
import numpy as np
from scipy.signal import savgol_filter, butter, filtfilt, find_peaks

CACHE = "/mnt/vault/csi_cache"


def load(csi):
    cp = os.path.join(CACHE, os.path.basename(csi) + ".npz")
    if os.path.exists(cp):
        d = np.load(cp); return d["t"], d["H"]
    from picoscenes import Picoscenes
    f = Picoscenes(csi); ts, hs = [], []; tones = nrx = None
    for fr in f.raw:
        b = fr.get("RxSBasic") or {}; c = fr.get("CSI") or {}
        m = c.get("Mag"); ph = c.get("Phase"); nt = c.get("numTones")
        if not m or not ph or not nt or len(m) % nt: continue
        if tones is None: tones, nrx = nt, len(m) // nt
        if nt != tones or len(m) // nt != nrx: continue
        ts.append(b.get("systemns") or 0)
        hs.append(np.asarray(m, np.float32) * np.exp(1j * np.asarray(ph, np.float32)))
    t = np.array(ts, float); H = np.array(hs, np.complex64).reshape(-1, nrx, tones)
    o = np.argsort(t); t, H = t[o], H[o]; t = (t - t.min()) / 1e9
    np.savez_compressed(cp, t=t, H=H)
    return t, H


def resample(t, X, fs):
    tg = np.arange(t[0], t[-1], 1.0 / fs)
    idx = np.searchsorted(t, tg).clip(1, len(t) - 1)
    w = ((tg - t[idx-1]) / (t[idx] - t[idx-1])).astype(X.real.dtype)[:, None]
    return tg, X[idx-1] * (1 - w) + X[idx] * w


def band(x, fs, lo, hi, order=4):
    b, a = butter(order, [lo/(fs/2), hi/(fs/2)], btype="band")
    return filtfilt(b, a, x, axis=0)


def run(csi, pair=(0, 1), fs=30.0, hb=(0.8, 2.0), resp=(0.1, 0.5), win=None, step=None):
    t, H = load(csi)
    tones = H.shape[2]
    lo_c, hi_c = tones // 8, tones - tones // 8
    Hn = H[:, pair[1], lo_c:hi_c]
    Hn = np.where(np.abs(Hn) < 1e-6, 1e-6, Hn)
    C = (H[:, pair[0], lo_c:hi_c] / Hn).astype(np.complex64)
    C = np.nan_to_num(C, nan=0.0, posinf=0.0, neginf=0.0)
    tg, C = resample(t, C, fs)
    dur = tg[-1]
    print(f"[{os.path.basename(csi)}] {len(t)} 帧 → 重采样到 {fs:.0f}Hz, {dur:.1f}s, 子载波 {C.shape[1]}")

    # SG 平滑
    C = savgol_filter(C.real, 11, 3, axis=0) + 1j * savgol_filter(C.imag, 11, 3, axis=0)

    win = win or dur
    step = step or win
    out = []
    for s in np.arange(0, max(dur - win, 0) + 1e-9, step):
        m = (tg >= s) & (tg < s + win)
        if m.sum() < fs * 4: continue
        Cs = C[m]
        n = Cs.shape[0]
        # 1) 去直流+慢漂移
        Xr = Cs.real - Cs.real.mean(0); Xi = Cs.imag - Cs.imag.mean(0)
        # 2) 分别带通到心跳带，再在该二维平面上做主方向旋转投影
        Xrh = band(Xr, fs, *hb); Xih = band(Xi, fs, *hb)
        proj = np.zeros_like(Xrh)
        for k in range(Cs.shape[1]):
            Z = np.stack([Xrh[:, k], Xih[:, k]], 1)
            if Z.std() < 1e-12: continue
            Zc = Z - Z.mean(0)
            cov = Zc.T @ Zc
            if not np.all(np.isfinite(cov)): continue
            w_, V_ = np.linalg.eigh(cov)
            proj[:, k] = Zc @ V_[:, -1]
        # 3) 每个子载波的谱 + HSR（心跳带能量 / 呼吸带能量）
        Xr2 = band(Xr, fs, *resp); Xih2 = band(Xi, fs, *resp)
        resp_e = np.abs(np.fft.rfft(Xr2, axis=0))**2 + np.abs(np.fft.rfft(Xih2, axis=0))**2
        fr = np.fft.rfftfreq(n, 1/fs)
        P = np.abs(np.fft.rfft(proj * np.hanning(n)[:, None], axis=0))**2
        mhb = (fr >= hb[0]) & (fr <= hb[1])
        mres = (fr >= resp[0]) & (fr <= resp[1])
        hb_e = P[mhb].sum(0); re_e = resp_e[mres].sum(0) + 1e-12
        hsr = hb_e / re_e
        # 4) CME：各子载波能量最大频点的众数区间
        peaks = np.argmax(P[mhb], axis=0)
        hist, edges = np.histogram(fr[mhb][peaks], bins=20)
        cme = 0.5 * (edges[hist.argmax()] + edges[hist.argmax()+1])
        # 5) CME 附近 ±0.15Hz 内 HSR 最高的 5 个子载波，加权融合
        near = (fr[mhb] > cme - 0.15) & (fr[mhb] < cme + 0.15)
        if near.sum() == 0: continue
        top = np.argsort(hsr)[-5:]
        wsum = 0; fsum = 0
        for k in top:
            Pk = P[mhb, k]
            pk = fr[mhb][np.argmax(Pk)]
            wk = hsr[k] / (hsr[top].sum() + 1e-12)
            fsum += pk * wk; wsum += wk
        hr = (fsum / wsum) * 60
        out.append((s + win/2, hr, hsr[top].mean()))
    return np.array(out)


if __name__ == "__main__":
    csi = sys.argv[1] if len(sys.argv) > 1 else "hb4.csi"
    t0 = time.time()
    res = run(csi)
    print(f"耗时 {time.time()-t0:.1f}s")
    if len(res):
        print(f"{'t(s)':>6} {'HR(bpm)':>8} {'HSR':>7}")
        for a, b, c in res: print(f"{a:6.1f} {b:8.1f} {c:7.2f}")
        print(f"\n中位心率 {np.median(res[:,1]):.1f} bpm, 区间 {res[:,1].min():.0f}-{res[:,1].max():.0f}")
