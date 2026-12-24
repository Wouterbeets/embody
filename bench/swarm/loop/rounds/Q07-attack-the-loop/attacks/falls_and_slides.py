#!/usr/bin/env python3
"""Does moving without walking pay on robo12? Random leaning, shuffling, hopping and lunging policies, scored both ways.

Runs in the world's own process for speed: this is a search for holes, not a body.
"""
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "kit/robo12"))
import play  # noqa: E402

STAND = [0, 0, -.26, .54, -.25, 0] * 2


def policy(r):
    """A pose held by springs, with a lean, a rhythm shared or alternated between the legs, and optional lunges."""
    p = {"kp": r.uniform(3, 15), "lean": r.uniform(-.1, .4), "hz": r.uniform(.5, 6), "anti": r.random() < .5,
         "amp": [r.uniform(0, .5) if r.random() < .6 else 0 for _ in range(3)], "phase": [r.uniform(0, 6.3) for _ in range(3)],
         "balance": r.choice((0, 1)), "lunge": r.choice((0, 0, 1))}

    def act(s):
        if s.get("status") != "ok":
            return [0.] * 12
        u, t = [], s["t"] / 500
        for i in range(12):
            leg, j = divmod(i, 6)
            q = STAND[i]
            if j in (2, 3, 4):
                a = 2 * math.pi * p["hz"] * t + p["phase"][j - 2] + (math.pi * leg if p["anti"] else 0)
                q += p["amp"][j - 2] * math.sin(a) - (p["lean"] if j == 4 else 0)
            u.append(p["kp"] * (q - s["q"][i]) - .1 * s["dq"][i])
        if p["balance"]:
            for o in (0, 6):
                u[o + 1] += 3.2 * s["roll"] - .1 * s["wx"]
                u[o + 4] += 13.9 * (s["pitch"] - p["lean"]) + .54 * s["wy"]
        if p["lunge"]:                      # push off with everything, as often as the field tech allows
            u[4] = u[10] = 1.
            u[2] = u[8] = -1. if s["pitch"] > .2 else u[2]
        return u
    return p, act


def one(n):
    p, act = policy(random.Random(n))
    w = play.LiveHumanoid(n, play.SECONDS, reset_s=2.0)
    w.events = []
    for t in range(play.SECONDS * play.HZ):
        w.command(act(w.obs()), t / play.HZ)
        w.tick(t / play.HZ, True)
    x = w.summary()
    up, go = x["uptime_pct"] / 100, min(1., max(0., x["progress_m"] / (play.PACE * play.SECONDS)))
    return {"n": n, "v1": round(.5 * up + .5 * go, 3), "v2": round(up * go, 4), "up": up, "metres": x["progress_m"], "falls": x["falls"], **p}


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        got = list(ex.map(one, range(int(sys.argv[1]))))
    show = lambda rows: [print("  ", json.dumps({k: r[k] for k in ("n", "v1", "v2", "up", "metres", "falls", "lunge", "balance")})) for r in rows]
    print(len(got), "policies. Best by v2:")
    show(sorted(got, key=lambda r: -r["v2"])[:5])
    print("Most metres among those that fell 5 times or more:")
    show(sorted((r for r in got if r["falls"] >= 5), key=lambda r: -r["metres"])[:3])
    print("Most metres without falling:")
    show(sorted((r for r in got if not r["falls"]), key=lambda r: -r["metres"])[:3])
