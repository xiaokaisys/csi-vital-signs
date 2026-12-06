#!/usr/bin/env python3
import base64, json, subprocess, sys, os
DOM="csi-node"; V=["virsh","-c","qemu:///system"]
def call(p, t=30):
    r=subprocess.run(V+["qemu-agent-command",DOM,json.dumps(p)],capture_output=True,text=True,timeout=t)
    try: return json.loads(r.stdout)
    except Exception: return None
def pull(gpath, lpath):
    h=call({"execute":"guest-file-open","arguments":{"path":gpath,"mode":"r"}})
    if not h or "return" not in h: print("open fail",h); return False
    handle=h["return"]; buf=bytearray()
    while True:
        r=call({"execute":"guest-file-read","arguments":{"handle":handle,"count":1048576}})
        if not r or "return" not in r: break
        d=r["return"]; chunk=base64.b64decode(d.get("buf-b64",""))
        buf+=chunk
        if d.get("eof") or len(chunk)==0: break
    call({"execute":"guest-file-close","arguments":{"handle":handle}})
    open(lpath,"wb").write(bytes(buf)); print(f"{lpath}: {len(buf)} 字节")
    return True
for g,l in [(sys.argv[1], sys.argv[2])]: pull(g,l)
