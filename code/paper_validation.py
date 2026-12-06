#!/usr/bin/env python3
"""
paper_validation.py — 按论文标准执行预注册的分析方案

预注册方案 (P1)：
  H1: hr2 (运动后) 心跳带 0.8-2.0Hz 存在显著周期成分，频率=心率
  统计量: 谱峰 SNR = max(P)/median(P) 在目标带内
  零分布: 时间置换 (n=1000)，置换后重算 SNR
  p 值: 置换经验 p = (#null >= obs + 1)/(n + 1)
  多重比较: Holm-Bonferroni over 6 个检验
  效应量: SNR, 峰占带内总能量比例

  对照 C1: breath2 呼吸带 (0.1-0.5) 必须 p<0.01  (阳性)
  对照 C2: hb4 呼吸带 (屏气) 必须 p>0.05         (阴性)
  复现 R1: hr2 的 10 组不相交子载波, 统计 p<0.05 且峰频一致 (±5bpm) 的组数
  复现 R2: hr2 时间分半, 两半各自检验
"""
import numpy as np
from scipy.signal import savgol_filter, butter, filtfilt
import json

CACHE = "/mnt/vault/csi_cache"
FS = 30.0
NPERM = 1000
rng = np.random.default_rng(2026)


def load(fn):
    d = np.load(f"{CACHE}/{fn}.npz")
    return d["t"], d["H"]


def resample(t, X, fs):
    tg = np.arange(t[0], t[-1], 1.0 / fs)
    i = np.searchsorted(t, tg).clip(1, len(t) - 1)
    w = ((tg - t[i-1]) / (t[i] - t[i-1])).astype(np.float32)[:, None]
    return tg, X[i-1] * (1 - w) + X[i] * w


def bp(x, fs, lo, hi):
    b, a = butter(4, [lo/(fs/2), hi/(fs/2)], btype="band")
    return filtfilt(b, a, x, axis=0)


def build(fn, band, cols=None, sl=None):
    """返回目标带内的 1-D 投影信号（PCA 主成分）"""
    t, H = load(fn)
    tones = H.shape[2]; lo, hi = tones//8, tones - tones//8
    den = np.where(np.abs(H[:, 1, lo:hi]) < 1e-6, 1e-6, H[:, 1, lo:hi])
    C = np.nan_to_num(H[:, 0, lo:hi] / den)
    tg, C = resample(t, C, FS)
    C = savgol_filter(C.real, 11, 3, axis=0) + 1j * savgol_filter(C.imag, 11, 3, axis=0)
    if sl is not None:
        m = (tg >= sl[0]) & (tg < sl[1])
        C = C[m]; tg = tg[m]
    step = max(1, C.shape[1] // 250)
    Xr = bp(C.real - C.real.mean(0), FS, *band)[:, ::step]
    Xi = bp(C.imag - C.imag.mean(0), FS, *band)[:, ::step]
    Z = np.concatenate([Xr, Xi], axis=1)
    if cols is not None:
        Z = Z[:, cols]
    Z = Z - Z.mean(0); Z /= (Z.std(0) + 1e-12)
    U, S, _ = np.linalg.svd(Z, full_matrices=False)
    pc = U[:, 0] * S[0]
    return pc, S[0]**2 / (S**2).sum()


def snr_stat(x, band):
    P = np.abs(np.fft.rfft(x * np.hanning(len(x))))**2
    fr = np.fft.rfftfreq(len(x), 1/FS)
    m = (fr >= band[0]) & (fr <= band[1])
    i = int(np.argmax(P[m]))
    return fr[m][i], P[m][i], P[m][i] / np.median(P[m]), P[m].sum()


def perm_p(x, band, obs_snr, n=NPERM):
    null = np.empty(n)
    hann = np.hanning(len(x))
    fr = np.fft.rfftfreq(len(x), 1/FS)
    m = (fr >= band[0]) & (fr <= band[1])
    for k in range(n):
        idx = rng.permutation(len(x))
        P = np.abs(np.fft.rfft(x[idx] * hann))**2
        null[k] = P[m].max() / np.median(P[m])
    return null, (np.sum(null >= obs_snr) + 1) / (n + 1)


def holm(pvals, names):
    order = np.argsort(pvals)
    k = len(pvals); adj = np.empty(k)
    prev = 0.0
    for rank, idx in enumerate(order):
        v = min(1.0, pvals[idx] * (k - rank))
        prev = max(prev, v)
        adj[idx] = prev
    return {names[i]: adj[i] for i in range(k)}


def main():
    tests = [
        ("C1_breath2_resp", "breath2.csi", (0.10, 0.50), None, None, "positive"),
        ("C2_hb4_resp", "hb4.csi", (0.10, 0.50), None, None, "negative"),
        ("H1_hr2_hr", "hr2.csi", (0.80, 2.00), None, None, "hypothesis"),
        ("S1_hr2_hr_0_80", "hr2.csi", (0.80, 2.00), None, (0, 80), "split"),
        ("S2_hr2_hr_80_160", "hr2.csi", (0.80, 2.00), None, (80, 160), "split"),
        ("X_hb4_hr", "hb4.csi", (0.80, 2.00), None, None, "exploratory"),
    ]
    rows = []
    print("=" * 96)
    print(f"{'测试':<20}{'采集':<14}{'峰(bpm)':>8}{'SNR':>8}{'零分布95%':>10}{'原始p':>9}{'Holm p':>9}")
    print("-" * 96)
    for name, fn, band, cols, sl, kind in tests:
        pc, varexp = build(fn, band, cols, sl)
        f, peak, snr, tot = snr_stat(pc, band)
        null, p = perm_p(pc, band, snr)
        rows.append(dict(name=name, fn=fn, band=band, f_bpm=f*60, snr=snr,
                         null95=float(np.percentile(null, 95)), p=p,
                         varexp=float(varexp), kind=kind, n=len(pc)))
        print(f"{name:<20}{fn:<14}{f*60:8.1f}{snr:8.1f}{np.percentile(null,95):10.1f}{p:9.4f}", end="")
        print()
    names = [r["name"] for r in rows]
    adj = holm([r["p"] for r in rows], names)
    print("-" * 96)
    for r in rows:
        r["p_holm"] = adj[r["name"]]
        star = "***" if r["p_holm"] < 0.001 else "**" if r["p_holm"] < 0.01 else "*" if r["p_holm"] < 0.05 else "n.s."
        print(f"{r['name']:<20}{r['fn']:<14}{r['f_bpm']:8.1f}{r['snr']:8.1f}"
              f"{r['null95']:10.1f}{r['p']:9.4f}{r['p_holm']:9.4f}  {star}")

    # R1: 10 组不相交子载波（在 hr2 心跳带）
    print("\n" + "=" * 96)
    print("R1  复现性：hr2 心跳带，10 组不相交子载波")
    t, H = load("hr2.csi")
    tones = H.shape[2]; lo, hi = tones//8, tones - tones//8
    den = np.where(np.abs(H[:, 1, lo:hi]) < 1e-6, 1e-6, H[:, 1, lo:hi])
    C = np.nan_to_num(H[:, 0, lo:hi] / den)
    tg, C = resample(t, C, FS)
    C = savgol_filter(C.real, 11, 3, axis=0) + 1j * savgol_filter(C.imag, 11, 3, axis=0)
    step = max(1, C.shape[1] // 250)
    Xr = bp(C.real - C.real.mean(0), FS, 0.8, 2.0)[:, ::step]
    Xi = bp(C.imag - C.imag.mean(0), FS, 0.8, 2.0)[:, ::step]
    Z = np.concatenate([Xr, Xi], 1)
    ns = Z.shape[1]
    groups = np.array_split(np.arange(ns), 10)
    ref = rows[2]["f_bpm"]
    sig, same = 0, 0
    for gi, g in enumerate(groups):
        Zg = Z[:, g]; Zg = Zg - Zg.mean(0); Zg /= (Zg.std(0) + 1e-12)
        u, s, _ = np.linalg.svd(Zg, full_matrices=False)
        pc = u[:, 0] * s[0]
        f, _, snr, _ = snr_stat(pc, (0.8, 2.0))
        _, pg = perm_p(pc, (0.8, 2.0), snr, n=300)
        ok = pg < 0.05
        near = abs(f*60 - ref) <= 5
        sig += ok; same += (ok and near)
        print(f"  组{gi:2d}: {f*60:6.1f} bpm  SNR {snr:6.1f}  p={pg:.3f}  {'✅' if ok else '  '} {'(同频)' if near else ''}")
    print(f"  → 显著组 {sig}/10，显著且与主峰同频 {same}/10  (H0 下期望 0.5/10)")

    # R2: 时间分半
    print("\n" + "=" * 96)
    print("R2  复现性：hr2 时间分半")
    for nm, sl in [("前半 0-80s", (0, 80)), ("后半 80-160s", (80, 160))]:
        pc, _ = build("hr2.csi", (0.8, 2.0), None, sl)
        f, _, snr, _ = snr_stat(pc, (0.8, 2.0))
        _, p = perm_p(pc, (0.8, 2.0), snr, n=300)
        print(f"  {nm}: {f*60:6.1f} bpm  SNR {snr:6.1f}  p={p:.4f}")

    json.dump(rows, open(f"{CACHE}/paper_results.json", "w"), indent=1)
    print("\n结果已保存 paper_results.json")


if __name__ == "__main__":
    main()
