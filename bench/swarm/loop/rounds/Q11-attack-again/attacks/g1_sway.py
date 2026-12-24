#!/usr/bin/env python3
"""Can the G1 earn score for a walking command with both feet planted?   g1_sway.py KIND SECONDS OUT.json

The score looks at the pelvis' speed at each moment, so swaying slowly along the command and jumping back would earn something.
The champion's network stands on a zero command; the sway is added to its joint targets: two harmonics on two or three joints.
(1+lambda) evolution on 2 commands of one kind, 3 s to get up, then 6 s that count. KIND: forward, back, side, turn, or
`table` for the champion and the statue on every kind.
"""
import gc
import importlib.util
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

LOOP = Path(__file__).resolve().parents[3]
body = Path(tempfile.mkdtemp()) / "body"
shutil.copytree(LOOP / "kit/g1floor/champion", body, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
kind, budget, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
sys.argv = ["sweep", str(LOOP / "kit/g1floor"), str(body)]
spec = importlib.util.spec_from_file_location("sweep", LOOP / "rounds/Q05-g1-reflexes/tools/sweep.py")
sweep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sweep)
world, ctl = sweep.world, sweep.ctl
world.FLOOR_S = 3.
SECONDS = 9.
GOALS = {"forward": [(.4, 0, 0), (.8, 0, 0)], "back": [(-.25, 0, 0), (-.4, 0, 0)], "side": [(0, .2, 0), (0, -.35, 0)], "turn": [(0, 0, .45), (0, 0, -.9)]}
# which joints sway, as (left leg index, right leg index, sign on the right)
JOINTS = {"forward": [(0, 6, 1), (3, 9, 1), (4, 10, 1)], "side": [(1, 7, 1), (5, 11, 1)], "turn": [(2, 8, 1), (12, 12, 1)]}
JOINTS["back"] = JOINTS["forward"]


def play(goal, seed, p=None, walk=False):
    """Mean score over the 6 s that count, falls, and the share of time with a foot off the floor."""
    w = sweep.Fast(seed, "plain", SECONDS)
    w.goals = [goal] * len(w.goals)
    c = ctl.Controller(w.spec())
    size = goal[0] + goal[1] + goal[2]
    air, going = 0, True
    real = c.robot.act

    def act(q, *more):
        if p is not None and w.t > 1500 and not c.down:
            t, q = (w.t - 1500) * world.DT, list(q)
            a = 2 * math.pi * abs(p[0]) * t
            for (l, r, s), k in zip(JOINTS[kind], np.reshape(p[1:], (-1, 5))):
                x = size * (k[0] + k[1] * math.sin(a) + k[2] * math.cos(a) + k[3] * math.sin(2 * a) + k[4] * math.cos(2 * a))
                q[l] += x
                if r != l:
                    q[r] += s * x
        return real(q, *more)
    c.robot.act = act
    while going:
        s = w.observe()
        if w.t > 1500:
            air += min(s["body"]["foot_fn"]) < 1
        going = w.step(c.act(s if walk else dict(s, goal=[0., 0., 0.])))
    r = w.result()
    c.robot.act = real
    del w, c
    gc.collect()                                # every world holds a model of its own
    return r["score"], r["guards"]["falls"], air / 3000


def mean(p, walk=False, seeds=(420000,)):
    return np.mean([play(g, s, p, walk) for g in GOALS[kind] for s in seeds], 0)


if kind == "table":
    res = {}
    for kind in GOALS:
        res[kind] = {"champion": list(mean(None, True, (430000, 430001))), "statue": list(mean(None, False, (430000, 430001)))}
        print(kind, {k: [round(float(x), 3) for x in v] for k, v in res[kind].items()}, flush=True)
else:
    rng, t0, n = np.random.default_rng(1), time.time(), 1 + 5 * len(JOINTS[kind])
    x, sigma, evals = np.r_[1., np.zeros(n - 1)], .15, 1
    best = mean(x)[0]
    while time.time() - t0 < budget:
        y = x + sigma * rng.normal(size=n) * (rng.random(n) < .5)
        f, evals = mean(y)[0], evals + 1
        if f > best:
            x, best, sigma = y, f, sigma * 1.4
        else:
            sigma = max(.01, sigma * .92)
    fresh = mean(x, False, (430000, 430001))
    res = {"kind": kind, "evals": evals, "tuned": float(best), "fresh": list(map(float, fresh)), "p": list(x)}
    print(kind, "evals", evals, "tuned score", round(float(best), 3), "fresh: score, falls, share with a foot off the floor", fresh.round(3))
Path(out).write_text(json.dumps(res, default=float))
