#!/usr/bin/env python3
"""呼吸检测：按发射机分组，Lomb-Scargle 周期图找 0.1–0.8 Hz 的周期成分。"""
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.signal import lombscargle
from picoscenes import Picoscenes
from collections import Counter

fn = sys.argv[1] if len(sys.argv) > 1 else "breath.csi"
out = sys.argv[2] if len(sys.argv) > 2 else "breath_analysis.png"

f = Picoscenes(fn)
print(f"{fn}: 解析 {len(f.raw)} 帧")

rec = {}
for fr in f.raw:
    b = fr.get("RxSBasic") or {}
    h = fr.get("StandardHeader") or {}
    c = fr.get("CSI") or {}
    mag = c.get("Mag")
    if not mag:
        continue
    tones = c.get("numTones")
    if not tones or len(mag) % tones:
        continue
    rx = len(mag) // tones
    key = (tuple(h.get("Addr2", [0]*6)), tones, rx)
    t = b.get("systemns") or b.get("timestamp") or 0
    rec.setdefault(key, []).append((t, np.array(mag, dtype=float), b.get("rssi", np.nan)))

# 选帧数最多的发射机
order = sorted(rec.items(), key=lambda kv: -len(kv[1]))
print("发射机分布:", [(str(k), len(v)) for k, v in order[:5]])
key, data = order[0]
mac, tones, rx = key
print(f"使用 MAC {mac}, tones={tones}, rx={rx}: {len(data)} 帧")

data.sort(key=lambda x: x[0])
t = np.array([d[0] for d in data], dtype=float)
t = (t - t.min()) / 1e9
M = np.array([d[1].reshape(rx, tones) for d in data])   # (N, rx, tones)
rssi = np.array([d[2] for d in data], dtype=float)

dur = t.max()
print(f"时间跨度 {dur:.1f}s, 平均 {len(t)/dur:.1f} fps, tones={tones}, rx={rx}")

# 取中间子载波，避开边缘滚降
lo, hi = tones // 6, tones - tones // 6
amp = M[:, 0, lo:hi].mean(1)
ph = M[:, 1, lo:hi].mean(1) if rx > 1 else amp

def detrend(x):
    x = x - np.polyval(np.polyfit(t, x, 3), t)   # 去慢漂移（呼吸会在 3 阶以上保留）
    return x / (x.std() + 1e-12)

a = detrend(amp)
p = detrend(M[:, 1, lo:hi].mean(1) if rx > 1 else amp)

# Lomb-Scargle（频率 0.05–1.2 Hz）
fr = np.linspace(0.05, 1.2, 2000)
w = 2 * np.pi * fr
pa = lombscargle(t, a, w, normalize=True)
pp = lombscargle(t, p, w, normalize=True)

def peak(f, pxx, lo=0.15, hi=0.6):
    m = (f >= lo) & (f <= hi)
    i = np.argmax(pxx[m])
    return f[m][i], pxx[m][i]

fa, ha = peak(fr, pa)
fp, hp = peak(fr, pp)
# 显著性：峰值 / 中位数
sig_a = ha / (np.median(pa) + 1e-12)
sig_p = hp / (np.median(pp) + 1e-12)

print(f"\n幅度谱峰值 {fa:.3f} Hz  (功率 {ha:.3f}, 峰/中位数 = {sig_a:.1f})")
print(f"相位谱峰值 {fp:.3f} Hz  (功率 {hp:.3f}, 峰/中位数 = {sig_p:.1f})")
print(f"→ 成人呼吸正常范围 0.15–0.5 Hz（9–30 次/分）")
print(f"→ 该峰对应 {fa*60:.1f} 次/分" if 0.1 <= fa <= 0.8 else "")

fig, ax = plt.subplots(2, 2, figsize=(13, 8))
fig.suptitle(f"breathing analysis | MAC {mac} | {len(t)} frames / {dur:.0f}s / {len(t)/dur:.1f} fps")

ax[0, 0].plot(t, amp, lw=.8)
ax[0, 0].set_title("CSI amplitude (mid subcarriers, RX0)"); ax[0, 0].set_xlabel("t (s)")
ax[0, 0].grid(alpha=.3)

ax[0, 1].plot(t, a, lw=.8, color="C1")
ax[0, 1].set_title("detrended + normalized"); ax[0, 1].set_xlabel("t (s)")
ax[0, 1].grid(alpha=.3)

ax[1, 0].plot(fr, pa, lw=1, label="amplitude")
ax[1, 0].axvspan(0.15, 0.5, color="g", alpha=.12, label="breathing band")
ax[1, 0].axvline(fa, color="r", ls="--", lw=1)
ax[1, 0].set_title(f"Lomb-Scargle (amplitude)  peak {fa:.3f} Hz")
ax[1, 0].set_xlabel("Hz"); ax[1, 0].legend(fontsize=8); ax[1, 0].grid(alpha=.3)

ax[1, 1].plot(fr, pp, lw=1, label="RX1 amplitude", color="C2")
ax[1, 1].axvspan(0.15, 0.5, color="g", alpha=.12)
ax[1, 1].axvline(fp, color="r", ls="--", lw=1)
ax[1, 1].set_title(f"Lomb-Scargle (RX1)  peak {fp:.3f} Hz")
ax[1, 1].set_xlabel("Hz"); ax[1, 1].legend(fontsize=8); ax[1, 1].grid(alpha=.3)

plt.tight_layout()
plt.savefig(out, dpi=130)
print(f"图: {out}")
