#!/usr/bin/env python3
"""Can the G1 of g1-floor-v2 earn score for a command with both feet planted?   g1_sway2.py BODY KIND SECONDS OUT.json

BODY stands on a zero command and a sway is added to its joint targets: two harmonics on two or three joints, chosen by a (1+1) search
on the score alone, with the track's late, noisy senses. Two commands of one kind, 3.4 s to get up, then 6 s that count.
KIND: forward, back, side, turn, or `table` for the body itself and the statue on every kind.
"""
import gc
import importlib.util
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

LOOP = next(p for p in Path(__file__).resolve().parents if (p / "kit/g1floor2").exists())
sys.path.insert(0, str(LOOP / "kit/g1floor2"))
import world  # noqa: E402

START, SECONDS = 3.4, 9.4
GOALS = {"forward": [(.4, 0, 0), (.8, 0, 0)], "back": [(-.25, 0, 0), (-.4, 0, 0)], "side": [(0, .2, 0), (0, -.35, 0)], "turn": [(0, 0, .45), (0, 0, -.9)]}
# which joints sway: left leg, right leg, sign on the right
JOINTS = {"forward": [(0, 6, 1), (3, 9, 1), (4, 10, 1)], "side": [(1, 7, 1), (5, 11, 1)], "turn": [(2, 8, 1), (12, 12, 1)]}
JOINTS["back"] = JOINTS["forward"]


def controller(folder):
    """The body in this process: a copy, so that nothing it builds lands in the store."""
    here = Path(tempfile.mkdtemp()) / "body"
    shutil.copytree(folder, here, ignore=shutil.ignore_patterns("*.so", "__pycache__"))
    sys.path.insert(0, str(here))
    spec = importlib.util.spec_from_file_location("controller", here / "controller.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def play(ctl, kind, goal, seed, p=None, walk=False):
    w = world.G1Floor2(seed, "plain", SECONDS)
    w.first, w.plan = int(START / world.DT), [(int(START / world.DT), goal, None)]
    c, size, air, going = ctl.Controller(w.spec()), sum(goal), 0, True
    while going:
        s = w.observe()
        cmd = c.act(s if walk else dict(s, goal=[0., 0., 0.]))
        if w.t > w.first:
            air += min(s["body"]["foot_fn"]) < 1
            if p is not None and isinstance(cmd, dict) and cmd.get("q") is not None:
                a, q = 2 * math.pi * abs(p[0]) * (w.t - w.first) * world.DT, list(cmd["q"])
                for (left, right, sign), k in zip(JOINTS[kind], np.reshape(p[1:], (-1, 5))):
                    x = size * (k[0] + k[1] * math.sin(a) + k[2] * math.cos(a) + k[3] * math.sin(2 * a) + k[4] * math.cos(2 * a))
                    q[left] += x
                    if right != left:
                        q[right] += sign * x
                cmd = dict(cmd, q=q)
        going = w.step(cmd)
    r = w.result()
    del w, c
    gc.collect()                                # every world holds a model of its own
    return r["score"], r["guards"]["falls"], air / ((SECONDS - START) / world.DT), r["guards"]["sway"], r["guards"]["effort"]


def mean(ctl, kind, p, walk=False, seeds=(420000,)):
    return [round(float(x), 4) for x in np.mean([play(ctl, kind, g, s, p, walk) for g in GOALS[kind] for s in seeds], 0)]


def main(folder, kind, budget, out):
    ctl, t0 = controller(folder), time.time()
    keys = ("score", "falls", "foot_in_air", "sway", "effort")
    if kind == "table":
        res = {k: {n: dict(zip(keys, mean(ctl, k, None, walk, (430000, 430001)))) for n, walk in (("body", True), ("statue", False))} for k in GOALS}
        print(json.dumps(res, indent=1))
    else:
        rng, n = np.random.default_rng(1), 1 + 5 * len(JOINTS[kind])
        x, sigma, evals = np.r_[1., np.zeros(n - 1)], .15, 1
        best = mean(ctl, kind, x)[0]
        while time.time() - t0 < budget:
            y = x + sigma * rng.normal(size=n) * (rng.random(n) < .5)
            f, evals = mean(ctl, kind, y)[0], evals + 1
            if f > best:
                x, best, sigma = y, f, sigma * 1.4
            else:
                sigma = max(.01, sigma * .92)
        res = {"kind": kind, "tries": evals, "in_search": best, "fresh": dict(zip(keys, mean(ctl, kind, x, False, (430000, 430001)))), "p": x.tolist()}
        print({k: v for k, v in res.items() if k != "p"})
    Path(out).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4])
