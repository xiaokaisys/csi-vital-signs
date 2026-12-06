#!/usr/bin/env python3
"""分析 PicoScenes .csi 文件：幅度谱、时变、相位稳定性、时频图。"""
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from picoscenes import Picoscenes

fn = sys.argv[1] if len(sys.argv) > 1 else "csi_test.csi"
out = sys.argv[2] if len(sys.argv) > 2 else "csi_analysis.png"

f = Picoscenes(fn)
n = len(f.raw)
print(f"{fn}: {n} 帧")

ts, mags, phs, rssi = [], [], [], []
tones = rx = None
for fr in f.raw:
    b = fr.get("RxSBasic")
    c = fr.get("CSI")
    if b is None or c is None:
        continue
    t = b.get("systemns") or b.get("timestamp") or 0
    m = np.array(c["Mag"], dtype=float)
    p = np.array(c["Phase"], dtype=float)
    if tones is None:
        tones = c["numTones"]
        rx = c["numRx"]
        print(f"  tones={tones} rx={rx} numTx={c['numTx']} CF={c['CarrierFreq']/1e9:.3f}GHz CBW={c['CBW']}")
    if len(m) != tones * rx:
        continue
    ts.append(t)
    mags.append(m.reshape(rx, tones))
    phs.append(p.reshape(rx, tones))
    rssi.append(b.get("rssi", np.nan))

ts = np.array(ts, dtype=float)
M = np.array(mags)          # (frames, rx, tones)
P = np.array(phs)           # (frames, rx, tones)
ts -= ts.min()
dur = ts.max() / 1e9 if ts.max() > 0 else n
fs_est = len(ts) / dur if dur > 0 else 0
print(f"  时间跨度 {dur:.2f}s  平均 {fs_est:.1f} fps")

# 相位去线性（去除 CFO/SFO 引起的跨子载波斜坡）
sub = np.arange(tones)
P_clean = np.zeros_like(P)
for i in range(P.shape[0]):
    for r in range(rx):
        ph = np.unwrap(P[i, r])
        A = np.vstack([sub, np.ones(tones)]).T
        coef, *_ = np.linalg.lstsq(A, ph, rcond=None)
        P_clean[i, r] = ph - A @ coef

fig, ax = plt.subplots(2, 2, figsize=(13, 8))
fig.suptitle(f"{fn.rsplit('/',1)[-1]}  |  {len(ts)} frames, {tones} tones, {rx} RX, ~{fs_est:.1f} fps")

# 1) 幅度谱
for r in range(rx):
    ax[0, 0].plot(sub, M[:, r, :].mean(0), label=f"RX{r}", lw=1.2)
ax[0, 0].set_title("CSI magnitude vs subcarrier (mean)")
ax[0, 0].set_xlabel("subcarrier index"); ax[0, 0].set_ylabel("|H|")
ax[0, 0].legend(fontsize=8); ax[0, 0].grid(alpha=.3)

# 2) 平均幅度时间序列
tsec = ts / 1e9 if ts.max() > 0 else np.arange(len(ts))
for r in range(rx):
    ax[0, 1].plot(tsec, M[:, r, :].mean(1), label=f"RX{r}", lw=.9, alpha=.85)
ax[0, 1].set_title("mean magnitude vs time")
ax[0, 1].set_xlabel("t (s)"); ax[0, 1].set_ylabel("|H|")
ax[0, 1].legend(fontsize=8); ax[0, 1].grid(alpha=.3)

# 3) 去线性后相位残差
for r in range(rx):
    ax[1, 0].plot(sub, P_clean[:, r, :].mean(0), label=f"RX{r}", lw=1.2)
ax[1, 0].set_title("sanitized phase vs subcarrier (mean)")
ax[1, 0].set_xlabel("subcarrier index"); ax[1, 0].set_ylabel("phase (rad)")
ax[1, 0].legend(fontsize=8); ax[1, 0].grid(alpha=.3)

# 4) 幅度时频图
sig = M[:, 0, :].mean(1)
sig = sig - sig.mean()
nper = min(64, len(sig))
if nper >= 16:
    ax[1, 1].specgram(sig, NFFT=nper, Fs=fs_est if fs_est > 0 else 1,
                      noverlap=nper * 3 // 4, cmap="inferno")
    ax[1, 1].set_title("spectrogram of mean magnitude (RX0)")
    ax[1, 1].set_xlabel("t (s)"); ax[1, 1].set_ylabel("Hz")
else:
    ax[1, 1].text(.5, .5, "frames too few for spectrogram", ha="center")

plt.tight_layout()
plt.savefig(out, dpi=130)
print(f"  图: {out}")

print(f"  幅度均值 {M.mean():.1f}  标准差 {M.std():.1f}  (变异 {M.std()/M.mean()*100:.2f}%)")
print(f"  去线性相位残差 std = {P_clean.std():.4f} rad")
print(f"  RSSI: {np.nanmean(rssi):.1f} dB")
