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
from multiprocessing import Pool
from pathlib import Path

BENCH = next(p for p in Path(__file__).resolve().parents if (p / "kitchen60").is_dir())
sys.path.insert(0, str(BENCH / "swarm/sensors"))


def play(job):
    """In a fresh process, because the two bodies share their module names."""
    name, body, seed, seconds = job
    import plain_kitchen as pk
    pk.CAM_POS = (*pk.CAM_POS[:2], pk.CAM_POS[2] + 0.010)       # where the body believes its camera to be: Menagerie's torso frame lies 10 mm lower
    w = pk.PlainKitchen(seed)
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
    return {"body": name, "seed": seed, **out, "aim": aim, "missed": [e[2]["id"] for e in p.log if e[1] == "task.miss"]}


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
    with Pool(a.jobs, maxtasksperchild=1) as pool, open(a.out, "w") as f:
        for r in pool.imap(play, jobs, chunksize=1):
            print(json.dumps(r), file=f, flush=True)


if __name__ == "__main__":
    main()
