#!/usr/bin/env python3
"""
vlf_probe.py — 用笔记本声卡做 0~24 kHz 电磁环境/VLF 探针

背景：本机 SOF HDA 拓扑把采集率硬锁在 48 kHz（pcm0c 模拟口与 pcm6c DMIC 均是），
      因此可用带宽 0–24 kHz。一根长导线接到 3.5mm 耳机孔（TRRS 4 极！）即构成
      极短单极 E 场探头，能接收：工频及谐波、开关电源噪声、雷电天电(sferics/
      tweaks)、以及机器自身的 EMI。

用法：
  python3 vlf_probe.py --source 60 --seconds 20
  python3 vlf_probe.py --source 60 --seconds 60 --gain 1.5

输出：<out>/vlf_<ts>.wav、<out>/vlf_<ts>.png（瀑布图）、终端诊断报告
"""
import argparse, os, subprocess, sys, time, datetime

import numpy as np
from scipy.io import wavfile
from scipy import signal

BANDS = [(0, 50), (50, 120), (120, 500), (500, 2000),
         (2000, 8000), (8000, 15000), (15000, 20000), (20000, 24000)]


def record(source, seconds, out_wav, rate=48000, channels=2):
    cmd = ["pw-record", "--target", str(source), "--rate", str(rate),
           "--channels", str(channels), "--format", "s32", out_wav]
    proc = subprocess.Popen(cmd, stderr=subprocess.PIPE)
    time.sleep(seconds)
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    err = proc.stderr.read().decode(errors="replace")[:400]
    if err.strip():
        print("[pw-record]", err.strip())
    return os.path.exists(out_wav) and os.path.getsize(out_wav) > 1024


def to_float(x):
    x = x.astype(np.float64)
    if x.dtype == np.int32:
        return x / 2**31
    if np.abs(x).max() > 1.5:          # 32-bit PCM 被读成 float 时是原始整数
        return x / 2**31
    return x


def analyze(fs, x, out_png, top_n=8):
    if x.ndim > 1:
        x = x.mean(axis=1)          # L/R 取平均；差分模式见 --diff
    x = to_float(x)
    dc = x.mean()
    x = x - dc
    rms = float(np.sqrt(np.mean(x ** 2)))
    peak = float(np.abs(x).max())

    print(f"\n采样率      : {fs} Hz   (Nyquist {fs//2} Hz)")
    print(f"时长        : {len(x)/fs:.1f} s")
    print(f"DC 偏置     : {dc:+.6f}  (探头对地有偏置属正常，来自麦克风偏置电压)")
    print(f"RMS         : {rms:.6f} ({20*np.log10(rms+1e-12):.1f} dBFS)")
    print(f"峰值        : {peak:.6f} ({20*np.log10(peak+1e-12):.1f} dBFS)")

    if rms < 1e-6:
        print("\n[!] 信号几乎为零。常见原因：")
        print("    - 插头是 3 极 TRS，把麦克风环接到地了（见报告说明）")
        print("    - 选错了 source id（wpctl status 看 Sources）")
        print("    - 麦克风被静音：wpctl set-mute <id> 0")
        return None

    nper = min(len(x), fs * 4)
    f, P = signal.welch(x[:nper], fs=fs, nperseg=4096, noverlap=2048)
    Pdb = 10 * np.log10(P + 1e-30)

    print("\n频段能量分布（相对总能量）:")
    tot = P.sum()
    for a, b in BANDS:
        m = (f >= a) & (f < b)
        if not m.any():
            continue
        frac = P[m].sum() / (tot + 1e-30)
        print(f"  {a:>6}-{b:<6} Hz : {10*np.log10(frac+1e-30):7.1f} dB  ({frac*100:5.1f}%)")

    # 窄带谱线
    idx, props = signal.find_peaks(Pdb, prominence=6, distance=3)
    if len(idx):
        order = np.argsort(Pdb[idx])[::-1][:top_n]
        med = np.median(Pdb)
        print("\n最强窄带谱线（可判定干扰源）:")
        for k in order:
            i = idx[k]
            print(f"  {f[i]:8.1f} Hz : {Pdb[i]:6.1f} dB  (高出底噪 {Pdb[i]-med:5.1f} dB)")
    else:
        print("\n无明显窄带谱线（宽带噪声为主）")

    # 工频谐波检测
    print("\n工频谐波检测:")
    hits = []
    for base in (50, 60):
        amps = []
        for h in range(1, 11):
            fr = base * h
            if fr >= fs / 2:
                break
            m = (f > fr - 1.5) & (f < fr + 1.5)
            if m.any():
                amps.append(10 * np.log10(P[m].max() + 1e-30))
        if amps and (max(amps) - np.median(Pdb)) > 6:
            hits.append((base, len(amps)))
    if hits:
        for base, nh in hits:
            print(f"  {base} Hz 工频 → 检测到 {nh} 次谐波（说明探头在收电场/地环路噪声）")
    else:
        print("  未检测到明显工频谐波（环境干净，或探头未接地，适合 VLF）")

    # 瀑布图
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ff, tt, Sxx = signal.spectrogram(x, fs=fs, nperseg=1024, noverlap=768)
        Sdb = 10 * np.log10(Sxx + 1e-30)
        plt.figure(figsize=(11, 5))
        vmin, vmax = np.percentile(Sdb, 5), np.percentile(Sdb, 99.5)
        plt.pcolormesh(tt, ff / 1000.0, Sdb, shading="auto", cmap="inferno",
                       vmin=vmin, vmax=vmax)
        plt.ylim(0, fs / 2000.0)
        plt.xlabel("time (s)"); plt.ylabel("frequency (kHz)")
        plt.title("VLF / EMI waterfall (0-24 kHz)")
        plt.colorbar(label="dB")
        plt.tight_layout(); plt.savefig(out_png, dpi=130); plt.close()
        print(f"\n瀑布图: {out_png}")
    except Exception as e:
        print(f"[warn] 绘图失败: {e}")
    return dict(rms=rms, peak=peak)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="60", help="PipeWire source id (wpctl status)")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--out", default=".")
    ap.add_argument("--gain", type=float, default=None, help="录制前设置音量，如 1.5")
    ap.add_argument("--diff", action="store_true", help="L-R 差分（抑制共模工频）")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    wav = os.path.join(a.out, f"vlf_{ts}.wav")
    png = os.path.join(a.out, f"vlf_{ts}.png")

    if a.gain is not None:
        subprocess.run(["wpctl", "set-volume", str(a.source), str(a.gain)],
                       capture_output=True)

    print(f"录制 {a.seconds}s ← source {a.source} ...")
    if not record(a.source, a.seconds, wav):
        print("[!] 录制失败"); sys.exit(1)

    fs, x = wavfile.read(wav)
    if a.diff and x.ndim > 1:
        x = (x[:, 0].astype(np.int64) - x[:, 1]).astype(np.float64)
        print("使用 L-R 差分模式")
    analyze(fs, x, png)
    print(f"波形: {wav}")


if __name__ == "__main__":
    main()
