#!/usr/bin/env python3
"""在 libvirt guest 里执行命令并等待完成，打印 stdout/stderr/退出码。
用法: gexec.py '<shell command>' [超时秒数]
"""
import base64
import json
import subprocess
import sys
import time

DOM = "csi-node"
V = ["virsh", "-c", "qemu:///system"]


def call(payload, timeout=20):
    p = subprocess.run(V + ["qemu-agent-command", DOM, json.dumps(payload)],
                       capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        return None
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return None


def main():
    cmd = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 900
    r = call({"execute": "guest-exec", "arguments": {
        "path": "/bin/sh", "arg": ["-c", cmd], "capture-output": True}})
    if not r or "return" not in r:
        print("[!] guest-exec 失败:", r)
        return 1
    pid = r["return"]["pid"]
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(2)
        s = call({"execute": "guest-exec-status", "arguments": {"pid": pid}})
        if not s or "return" not in s:
            continue
        d = s["return"]
        if not d.get("exited"):
            continue
        out = base64.b64decode(d.get("out-data", "")).decode(errors="replace")
        err = base64.b64decode(d.get("err-data", "")).decode(errors="replace")
        if out:
            print(out, end="" if out.endswith("\n") else "\n")
        if err.strip():
            print("[stderr]", err[:2000])
        print(f"[exit={d.get('exitcode')} t={time.time()-t0:.0f}s]")
        return d.get("exitcode", 0)
    print(f"[!] 超时 {limit}s")
    return 1


if __name__ == "__main__":
    sys.exit(main())
