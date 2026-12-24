"""hh stdio adapter for bench/robo: original world.LiveHumanoid, raw obs() lines out, {"u":[12]} or null in.

LOCKSTEP=1: virtual clock, one reply per tick, world frozen while hh is busy.
LOCKSTEP=0: real 500 Hz, zero-order hold of the newest command, limp after the bench's 100 ms watchdog; obs lines
that do not fit in the pipe are dropped (the bench's socket queued up to 4 MB instead).
Env: SEED SECONDS_SIM FAULT_GAP_S FIRMWARE_AT_S ("a,b") LOCKSTEP. Summary to stderr as `RESULT {...}`.
"""
import importlib.util
import json
import os
import select
import sys
import time

ROOT = os.environ.get("BENCH_ROOT", "/home/user/embody/bench/robo")
sys.path.insert(0, ROOT)
spec = importlib.util.spec_from_file_location("bench_world", ROOT + "/world.py")  # this file is also named world.py
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
HZ = bench.HZ

E = os.environ.get
LOCK = E("LOCKSTEP", "1") == "1"
w = bench.LiveHumanoid(int(E("SEED", "1")), float(E("SECONDS_SIM", "600")), float(E("FAULT_GAP_S", "240")),
                       firmware_at_s=[float(x) for x in E("FIRMWARE_AT_S", "").split(",") if x] or None)
lat, nulls, dropped, gap = [], 0, 0, 0.0
buf = b""
if not LOCK:
    os.set_blocking(1, False)
start = last = time.perf_counter()
while w.t < w.total:
    data = (json.dumps(w.obs(), separators=(",", ":")) + "\n").encode()
    sent = time.perf_counter()
    try:
        os.write(1, data)
    except BlockingIOError:
        dropped += 1
    deadline = float("inf") if LOCK or not w.t else start + (w.t + 1) / HZ
    act = None
    while True:
        wait = None if deadline == float("inf") else deadline - time.perf_counter()
        if wait is not None and (wait < 0 or not select.select([0], [], [], wait)[0]):
            break
        chunk = os.read(0, 65536)
        if not chunk:
            raise EOFError("hh closed the pipe")
        *lines, buf = (buf + chunk).split(b"\n")
        if lines:
            now = time.perf_counter()
            gap, last = max(gap, now - last), now
            nulls += lines.count(b"null")
            real = [x for x in lines if x != b"null"]
            act = json.loads(real[-1]) if real else act
            if act:
                w.command(act["u"], w.t / HZ if LOCK else now)
            if deadline == float("inf"):
                lat.append((now - sent) * 1e6)
                if not LOCK:
                    start = now - w.t / HZ
                break
    w.tick(w.t / HZ if LOCK else time.perf_counter(), True)
lat.sort()
s = w.summary()
s["schedule"] = [{k: v for k, v in e.items()} for e in w.events]
s["adapter"] = {"lockstep": LOCK, "real_wall_s": round(time.perf_counter() - start, 1), "nulls": nulls, "dropped_obs": dropped,
                "longest_reply_gap_s": round(gap, 3),
                **{f"rt_us_p{p}": round(lat[int((len(lat) - 1) * p / 100)], 1) for p in (50, 95, 99) if lat}}
print("RESULT " + json.dumps(s), file=sys.stderr, flush=True)
