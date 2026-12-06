#!/usr/bin/env python3
"""快速心率分析：解析缓存 + 向量化 + 多进程。"""
import os, sys, time, pickle, glob
import numpy as np
from scipy.signal import butter, filtfilt
from concurrent.futures import ProcessPoolExecutor

CACHE = "/mnt/vault/csi_cache"
os.makedirs(CACHE, exist_ok=True)


def cache_path(csi):
    return os.path.join(CACHE, os.path.basename(csi) + ".npz")


def load_csi(csi):
    cp = cache_path(csi)
    if os.path.exists(cp):
        d = np.load(cp)
        return d["t"], d["H"]
    t0 = time.time()
    from picoscenes import Picoscenes
    f = Picoscenes(csi)
    ts, hs = [], []
    tones = nrx = None
    for fr in f.raw:
        b = fr.get("RxSBasic") or {}
        c = fr.get("CSI") or {}
        m = c.get("Mag"); ph = c.get("Phase"); nt = c.get("numTones")
        if not m or not ph or not nt or len(m) % nt:
            continue
        if tones is None:
            tones, nrx = nt, len(m) // nt
        if nt != tones or len(m) // nt != nrx:
            continue
        ts.append(b.get("systemns") or 0)
        hs.append((np.asarray(m, dtype=np.float32) * np.exp(1j * np.asarray(ph, dtype=np.float32))))
    t = np.array(ts, dtype=np.float64)
    H = np.array(hs, dtype=np.complex64).reshape(-1, nrx, tones)
    o = np.argsort(t)
    t, H = t[o], H[o]
    t = (t - t.min()) / 1e9
    np.savez_compressed(cp, t=t, H=H)
    print(f"[parse] {len(t)} 帧, {tones} tones, {nrx} streams, {time.time()-t0:.1f}s → 已缓存")
    return t, H


def prep_pair(H, pair, lo, hi):
    """返回 (frames, subcarriers) 的相位差，已去跨子载波线性项。"""
    C = H[:, pair[0], :] * np.conj(H[:, pair[1], :])
    phi = np.angle(C[:, lo:hi]).astype(np.float32)
    ph = np.unwrap(phi, axis=1)
    n = phi.shape[1]
    # 投影矩阵一次性去线性项（向量化）
    x = np.arange(n, dtype=np.float32)
    xm = x.mean()
    sxx = ((x - xm) ** 2).sum()
    ph = ph - (ph.mean(1, keepdims=True) + np.outer((ph @ (x - xm)) / sxx, (x - xm)))
    return ph.astype(np.float32)


def interp_uniform(tt, X, fs):
    tg = np.arange(tt[0], tt[-1], 1.0 / fs)
    idx = np.searchsorted(tt, tg).clip(1, len(tt) - 1)
    x0, x1 = tt[idx - 1], tt[idx]
    w = ((tg - x0) / (x1 - x0)).astype(np.float32)[:, None]
    return tg, X[idx - 1] * (1 - w) + X[idx] * w


def window_hr(args):
    tt, ph, t0, win, fs, band = args
    if len(tt) < 200:
        return None
    tg, gi = interp_uniform(tt, ph, fs)
    b, a = butter(4, [band[0] / (fs / 2), band[1] / (fs / 2)], btype="band")
    gi = filtfilt(b, a, gi, axis=0)
    gi -= gi.mean(0)
    gi /= (gi.std(0) + 1e-12)
    U, S, _ = np.linalg.svd(gi.astype(np.float64), full_matrices=False)
    pc = U[:, 0] * S[0]
    P = np.abs(np.fft.rfft(pc * np.hanning(len(pc)))) ** 2
    fr = np.fft.rfftfreq(len(pc), 1 / fs)
    m2 = (fr >= band[0]) & (fr <= band[1])
    i = int(np.argmax(P[m2]))
    return t0 + win / 2, fr[m2][i] * 60, P[m2][i] / np.median(P[m2])


def main():
    csi = sys.argv[1] if len(sys.argv) > 1 else "hr2.csi"
    fs = 90.0
    band = (0.8, 2.6)
    win, step = 15.0, 2.0
    t0 = time.time()
    t, H = load_csi(csi)
    print(f"[load] {len(t)} 帧 / {t.max():.1f}s / {len(t)/t.max():.0f} fps  ({time.time()-t0:.1f}s)")
    tones = H.shape[2]
    lo, hi = tones // 6, tones - tones // 6
    # 子载波降采样（生命体征不需要 834 个）
    step_sc = max(1, (hi - lo) // 200)
    phs = []
    for pair in [(0, 1), (2, 3)]:
        p = prep_pair(H, pair, lo, hi)[:, ::step_sc]
        phs.append(p.astype(np.float32))
    print(f"[prep] 子载波 {phs[0].shape[1]} 个, 2 对天线  ({time.time()-t0:.1f}s)")

    jobs = []
    for t0_ in np.arange(0, t.max() - win, step):
        m = (t >= t0_) & (t < t0_ + win)
        if m.sum() < 200:
            continue
        for ph in phs:
            jobs.append((t[m], ph[m], t0_, win, fs, band))
    with ProcessPoolExecutor(max_workers=min(22, os.cpu_count())) as ex:
        res = [r for r in ex.map(window_hr, jobs) if r]
    print(f"[compute] {len(res)} 次测量  ({time.time()-t0:.1f}s)")

    by_t = {}
    for c, hr, ratio in res:
        by_t.setdefault(round(c, 1), []).append((hr, ratio))
    ts = sorted(by_t)
    raw = np.array([[x[0] for x in by_t[k]] for k in ts])
    # 峰值跟踪：每个窗口选最接近前一估计的候选，抑制在多峰间跳动
    hrs = np.zeros(len(ts)); prev = np.median(raw)
    for i, row in enumerate(raw):
        hrs[i] = row[np.argmin(np.abs(row - prev))]
        prev = 0.7 * prev + 0.3 * hrs[i]
    rs = np.array([np.median([x[1] for x in by_t[k]]) for k in ts])
    base = hrs[np.array(ts) < 60]
    print(f"\n基线(0-60s) 中位 {np.median(base):.0f} bpm")
    post = hrs[np.array(ts) > 95]
    if len(post):
        print(f"运动后(>95s) 前 30s {np.median(post[:8]):.0f} bpm → 末段 {np.median(post[-8:]):.0f} bpm")
    print("轨迹:", " ".join(f"{x:.0f}" for x in hrs))
    np.savez(os.path.join(CACHE, "traj_" + os.path.basename(csi) + ".npz"), ts=np.array(ts), hrs=hrs, rs=rs)
    print(f"\n[总耗时] {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
