#!/usr/bin/env python3
"""What would slower motors cost? lag.py OUT.json BODY...   Torque follows the command with a time constant of 0, 5, 10 or 20 ms.

robo12-v3's score and guards in the world's own process: two trials for each of six families per setting.
"""
import importlib.util
import json
import math
import random
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "kit/robo12"))
import play  # noqa: E402

LAGS = (0, 5, 10, 20)


def one(job):
    body, ms, family, seed = job
    sys.path.insert(0, body)
    spec = importlib.util.spec_from_file_location("controller", f"{body}/controller.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    w, c = play.LiveHumanoid(seed, play.SECONDS, reset_s=2.), mod.Controller()
    w.events = play.plan(family, random.Random(f"{family}:{seed}"))
    slide, skated, u = play.Slide(w), 0., np.zeros(12)
    share = 1 - math.exp(-2 / ms) if ms else 1.
    for t in range(play.SECONDS * play.HZ):
        u = u + share * (np.clip(c.act(w.obs()), -1, 1) - u)
        w.command(u.tolist(), t / play.HZ)
        before = w.stats["progress_m"]
        w.tick(t / play.HZ, True)
        if w.down_until >= 0:
            slide.restart()
            u[:] = 0
        elif slide.tick() > play.SKATING:
            skated += max(0., w.stats["progress_m"] - before)
    x = w.summary()
    go = lambda m: x["uptime_pct"] / 100 * min(1, max(0, m / 80))  # noqa: E731
    return {"body": Path(body).name, "ms": ms, "family": family, "seed": seed, "v2": go(x["progress_m"]), "v3": go(x["progress_m"] - skated),
            "falls": x["falls"], "slide": slide.all_sum / max(1, slide.all_load), "effort": x["mean_torque_sq"]}


if __name__ == "__main__":
    bodies = [str(Path(b).resolve()) for b in sys.argv[2:]]
    with Pool(4) as p:
        got = p.map(one, [(b, ms, f, 730000 + s) for b in bodies for ms in LAGS for f in play.FAMILIES for s in range(2)], chunksize=1)
    Path(sys.argv[1]).write_text(json.dumps(got))
    for b in bodies:
        for ms in LAGS:
            r = [x for x in got if (x["body"], x["ms"]) == (Path(b).name, ms)]
            print(Path(b).name, f"{ms} ms:", {k: round(float(np.mean([x[k] for x in r])), 3) for k in ("v2", "v3", "falls", "slide", "effort")}, flush=True)
