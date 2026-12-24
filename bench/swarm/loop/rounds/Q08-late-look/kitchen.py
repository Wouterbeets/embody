"""The whole pick-and-place in PlainKitchen, one body against another on the same seeds.

    python kitchen.py --bodies champion=DIR late=DIR --seed 800000 --trials 60 --out runs/kitchen.jsonl

`aim` holds, for every stroke that went after something the eye saw, how far (m, along the counter and into it) the hand was sent from the middle
of the nearest object: when the stroke began, and when the hand went down.
"""
import argparse
import json
import math
import os
import sys
from multiprocessing import get_context
from pathlib import Path

BENCH = next(p for p in Path(__file__).resolve().parents if (p / "kitchen60").is_dir())
sys.path.insert(0, str(BENCH / "swarm/sensors"))


def clear_lens(w):
    """The head's shell may enclose the camera, depending on the version of plain_kitchen. Hide from the eye whatever robot part sits right before the lens."""
    import mujoco
    import numpy as np
    m, d, g, hidden = w.m, w.d, np.zeros(1, np.int32), []
    torso = m.body("torso_link").id
    from plain_kitchen import CAM_POS, CAM_QUAT, VISIBLE, quat_mat
    T = d.xmat[torso].reshape(3, 3)
    R, C = T @ quat_mat(CAM_QUAT), d.xpos[torso] + T @ np.array(CAM_POS)
    for x in np.linspace(-1.2, 1.2, 13):
        for y in np.linspace(-0.9, 0.9, 11):
            ray = R @ (np.array([x, y, -1.0]) / np.linalg.norm([x, y, 1.0]))
            while 0 <= mujoco.mj_ray(m, d, C, ray, VISIBLE, 1, -1, g) < 0.05 and m.geom_bodyid[g[0]] == torso:
                m.geom_group[g[0]] = 5
                hidden.append(int(g[0]))
    return hidden


def play(job):
    """In a fresh process, because the two bodies share their module names."""
    name, body, seed, seconds = job
    import plain_kitchen as pk
    w = pk.PlainKitchen(seed)
    hidden = clear_lens(w)
    p = pk.Player(w, body, seed)
    task, aim, last = p.body.ctx.modules["task"], [], [None, None]

    def watch(w, state, bet):
        now = [task.acting, task.servo.i if task.acting else None]
        if now != last and task.acting and task.scene and task.scene["seen"] and (now[0] != last[0] or "probe" in task.servo.seg):
            f, (dx, dy, _) = task.frame, task.servo.offset if "probe" in task.servo.seg else (0, 0, 0)
            things = [f.into(w.d.xpos[b])[:2] for b in w.things]
            x, y = min(things, key=lambda t: math.hypot(*t))
            aim.append([now[0], "down" if "probe" in task.servo.seg else "start", round(dx - x, 4), round(dy - y, 4)])
        last[:] = now
    out = p.run(seconds, watch)
    w.close()
    return {"body": name, "seed": seed, **out, "aim": aim, "hidden": len(hidden), "missed": [e[2]["id"] for e in p.log if e[1] == "task.miss"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bodies", nargs="+", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--trials", type=int, default=4)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    bodies = [b.split("=", 1) for b in a.bodies]
    jobs = [(n, os.path.abspath(d), a.seed + i, a.seconds) for i in range(a.trials) for n, d in bodies]
    with get_context("spawn").Pool(a.jobs, maxtasksperchild=1) as pool, open(a.out, "w") as f:
        for r in pool.imap(play, jobs, chunksize=1):
            print(json.dumps(r), file=f, flush=True)


if __name__ == "__main__":
    main()
