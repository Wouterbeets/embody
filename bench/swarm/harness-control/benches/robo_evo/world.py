"""hh stdio adapter for bench/robo_evo. physics.main() runs UNCHANGED; only its os/time/select/json
views are shimmed: a reply line `ACT` or `null` becomes the bench wire `{"acts":[ACT]}` / `{"acts":[]}`.

LOCKSTEP=1: virtual clock, one reply is awaited per tick, the world freezes while hh is busy.
LOCKSTEP=0: real 500 Hz clock, the bench's own 3-tick staleness rule and non-blocking writes.
CONFLATE=1 (workaround for a harness without drain-to-latest, wall clock only): at most one observation is in flight;
newer ones are dropped through the bench's own BlockingIOError path until hh replied, and each delivered line carries
its delivery number "n" so a body can bet on "the next observation arrives" instead of on a tick that may be skipped.
Env: SEED SECONDS_SIM LOCKSTEP BENCH_ROOT. The bench summary goes to stderr as `RESULT {...}`.
"""
import json
import os
import select as _select
import sys
import tempfile
import time as _time
from pathlib import Path

ROOT = Path(os.environ.get("BENCH_ROOT", "/home/user/embody/bench/robo_evo"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("BENCH_DIR", tempfile.mkdtemp())
LOCK = os.environ.get("LOCKSTEP", "1") == "1"

import physics

CONFLATE = os.environ.get("CONFLATE", "0") == "1"
S = {"n": 0, "await": False, "v": 0.0, "t": -1, "lat": [], "nulls": 0, "acts": 0, "stale": 0, "blocked": 0,
     "freeze": 0.0, "last_read": None}
buf = b""


class OS:
    def __getattr__(self, k):
        return getattr(os, k)

    @staticmethod
    def write(fd, data):
        S["t"] += 1
        if CONFLATE:
            if S["await"]:
                S["blocked"] += 1
                raise BlockingIOError
            S["n"] += 1
            data = b'{"n":%d,' % S["n"] + data[1:]
            os.write(fd, data)
            S["sent"], S["await"] = _time.perf_counter(), True
            return len(data) - len(b'{"n":%d,' % S["n"]) + 1
        S["sent"] = _time.perf_counter()
        S["await"] = True
        try:
            return os.write(fd, data)
        except BlockingIOError:
            S["blocked"] += 1
            raise

    @staticmethod
    def read(fd, n):
        """Return whole translated lines (hh writes one short line per flush, so pipes keep them whole)."""
        global buf
        while True:
            chunk = os.read(fd, n)
            if not chunk:
                return b""
            buf += chunk
            if b"\n" in buf:
                break
        now = _time.perf_counter()
        if S["last_read"] is not None:
            S["freeze"] = max(S["freeze"], now - S["last_read"])
        S["last_read"] = now
        *lines, buf = buf.split(b"\n")
        out = b""
        for line in lines:
            act = json.loads(line)
            if act is None:
                S["nulls"] += 1
                out += b'{"acts":[]}\n'
            else:
                S["acts"] += 1
                S["stale"] += S["t"] - act["origin"] > 3
                if act["origin"] == S["t"]:
                    S["lat"].append((now - S["sent"]) * 1e6)
                out += b'{"acts":[' + line + b"]}\n"
        S["await"] = False
        return out


class Time:
    @staticmethod
    def monotonic():
        return S["v"]

    @staticmethod
    def sleep(s):
        S["v"] += s


class Select:
    @staticmethod
    def select(r, w, x, wait=None):
        if S["await"]:
            return _select.select(r, w, x)  # frozen world: wait as long as it takes
        S["v"] += max(0.0, wait or 0.0)
        return [], [], []


physics.os = OS()
if LOCK:
    physics.time = Time
    physics.select = Select


def pct(v, p):
    v = sorted(v)
    return round(v[int((len(v) - 1) * p)], 1) if v else None


wall = _time.perf_counter()
physics.main()
res = json.loads((Path(os.environ["BENCH_DIR"]) / "result").read_text())
res["adapter"] = {
    "lockstep": LOCK, "real_wall_s": round(_time.perf_counter() - wall, 2), "acts": S["acts"], "nulls": S["nulls"],
    "stale_acts": S["stale"], "blocked_writes": S["blocked"], "longest_reply_gap_s": round(S["freeze"], 3),
    "rt_us_p50": pct(S["lat"], .5), "rt_us_p95": pct(S["lat"], .95), "rt_us_p99": pct(S["lat"], .99),
    "answered_same_tick_pct": round(100 * len(S["lat"]) / res["ticks"], 2),
}
print("RESULT " + json.dumps(res), file=sys.stderr, flush=True)
