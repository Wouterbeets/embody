#!/usr/bin/env python3
"""bench/robo's 12-motor walker in lockstep, one kind of trouble per family, so a body is scored in seconds.

The physics, sensor noise, route and faults are bench/robo's own. Only the clock differs: the world waits for
the controller, so scores here say nothing about latency.
"""
import importlib.util
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3] / "robo"))
from world import HZ, LiveHumanoid  # noqa: E402

FAMILIES = ("weak_knee", "shove", "payload", "ice", "imu_bias", "new_firmware")
SECONDS, PACE = 40, 2.       # following the route at PACE m/s earns full marks for progress


def plan(family, r):
    """The first ten seconds are clean. The controller is never told what follows."""
    at, side = int(r.uniform(10, 16) * HZ), r.choice((-1, 1))
    never = SECONDS * HZ * 2
    return {
        "weak_knee": [dict(t=at, kind="knee_derate", leg=r.choice((0, 1)), gain=r.uniform(.4, .6), heal_t=never)],
        "shove": [dict(t=at + i * 8 * HZ, kind="shove", fx=r.choice((-1, 1)) * r.uniform(80, 160), fy=side * r.uniform(40, 90), dur=60) for i in range(3)],
        "payload": [dict(t=at, kind="payload", mult=r.uniform(1.25, 1.5), heal_t=never)],
        "ice": [dict(t=at, kind="ice", fric=r.uniform(.2, .35), heal_t=never)],
        "imu_bias": [dict(t=at, kind="imu_bias", pitch=side * r.uniform(.06, .12), roll=-side * r.uniform(.03, .075), heal_t=never)],
        "new_firmware": [dict(t=at, kind="firmware", version=r.choice((2, 3)))],
    }[family]


def run(body, family, seed, log=None):
    body = Path(body).resolve()
    sys.path.insert(0, str(body))
    spec = importlib.util.spec_from_file_location("controller", body / "controller.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    c = mod.Controller()
    w = LiveHumanoid(seed, SECONDS, reset_s=2.0)
    w.events = plan(family, random.Random(f"{family}:{seed}"))
    fh = open(log, "w") if log else None
    for t in range(SECONDS * HZ):
        s = w.obs()
        u = c.act(s)
        if u is not None:
            w.command(u, t / HZ)
        if fh and t % 50 == 0:
            fh.write(json.dumps({"t": round(t / HZ, 2), "note": getattr(c, "note", None), "state": s}) + "\n")
        w.tick(t / HZ, True)
    x = w.summary()
    up, go = x["uptime_pct"] / 100, min(1., max(0., x["progress_m"] / (PACE * SECONDS)))
    out = {"score": round(.5 * up + .5 * go, 5), "guards": {"falls": x["falls"], "bad_cmds": x["bad_cmds"]},
           "uptime": up, "progress_m": x["progress_m"], "family": family, "seed": seed}
    if fh:
        fh.write(json.dumps({"result": out}) + "\n")
        fh.close()
    return out


if __name__ == "__main__":
    a = sys.argv
    print(json.dumps(run(a[1], a[2], int(a[3]), a[4] if len(a) > 4 else None)))
