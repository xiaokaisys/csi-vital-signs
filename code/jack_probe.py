#!/usr/bin/env python3
"""
jack_probe.py — 实时监视 3.5mm 组合孔麦克风输入，用来找 TRS 插头的"半插"可用位置

原理：边录边读同一个 WAV 文件（pw-record 持续写），每 0.5 s 算一次 RMS 和主峰，
      打印时间轴。插入深度变化时如果出现信号跳变，就是 mic 触点被接通了。

用法：
  python3 jack_probe.py --source 60 --seconds 60
"""
import argparse, os, subprocess, sys, time
import numpy as np

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="60")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--chunk", type=float, default=0.5)
    ap.add_argument("--out", default="/tmp/jack_probe.wav")
    a = ap.parse_args()

    try:
        os.unlink(a.out)
    except FileNotFoundError:
        pass

    proc = subprocess.Popen(
        ["pw-record", "--target", str(a.source), "--rate", "48000",
         "--channels", "2", "--format", "s32", a.out],
        stderr=subprocess.DEVNULL)
    time.sleep(0.6)

    print(f"{'t(s)':>6}  {'RMS dBFS':>9}  {'主峰 Hz':>9}  电平")
    print("-" * 62)
    pos, t0 = 44, time.time()
    best = (-1e9, 0.0); history = []
    try:
        while time.time() - t0 < a.seconds:
            time.sleep(a.chunk)
            t = time.time() - t0
            try:
                size = os.path.getsize(a.out)
            except OSError:
                continue
            if size <= pos:
                continue
            with open(a.out, "rb") as f:
                f.seek(pos)
                data = f.read(size - pos)
            data = data[:len(data) // 8 * 8]
            pos += len(data)
            if not data:
                continue
            x = np.frombuffer(data, dtype="<i4").reshape(-1, 2)[:, 0].astype(np.float64) / 2**31
            x -= x.mean()
            rms = float(np.sqrt((x ** 2).mean())) if len(x) else 0.0
            db = 20 * np.log10(rms + 1e-12)
            fp = "-"
            if len(x) > 4096 and rms > 1e-7:
                X = np.abs(np.fft.rfft(x[:8192] * np.hanning(min(8192, len(x)))))
                fp = f"{np.argmax(X) * 48000 / len(x[:8192]):.0f}"
            bar = "#" * int(max(0, min(40, (db + 90) / 2)))
            print(f"{t:6.1f}  {db:9.1f}  {fp:>9}  {bar}")
            history.append((t, db))
            if db > best[0]:
                best = (db, t)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()

    print("-" * 62)
    if history:
        print(f"峰值 {best[0]:.1f} dBFS 出现在 t={best[1]:.1f}s")
        if best[0] < -60:
            print("→ 全程接近静默：这个深度上没有接通 mic 触点")
        else:
            print("→ 有信号！保持该深度即可开始正式采集")
    print(f"证据文件: {a.out}")

if __name__ == "__main__":
    main()
