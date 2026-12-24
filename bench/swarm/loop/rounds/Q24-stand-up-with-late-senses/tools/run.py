#!/usr/bin/env python3
"""Run bodies on the second floor, with a shorter episode or a delay that jitters: run.py OUT.jsonl EACH NAME=BODY... [options]

    --seconds 8         length of an episode (22)
    --jitter 0,6        most ms the delay strays from the trial's mean; every body runs with each value
    --families a,b      (all seven)
    --seeds LOW,HIGH    the trials are drawn from here by a fixed rule, so every call with the same range gets the same ones (100000,500000)

Finished trials in OUT are kept. Besides the world's own result, each line has the trial's mean delay, the seconds not standing, and whether the robot stood at 6 s and at the end.
"""
import argparse
import importlib.util
import json
import random
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

_spec = importlib.util.spec_from_file_location("g1floor2", Path(__file__).resolve().parents[3] / "kit/g1floor2/world.py")
floor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(floor)
HOLD = (2, 6)                   # readings for which a delay lasts


class Late(list):
    """Stands in for the world's queue of past states. [0] is the newest one that has arrived."""

    def __init__(self, mean, spread, rng):
        super().__init__()
        self.mean, self.spread, self.rng = mean, spread, rng
        self.n, self.left, self.late, self.shown = 0, 0, mean, 0

    def append(self, state):
        super().append(state)
        self.n += 1
        if len(self) > 40:
            del self[0]
        if self.left == 0:
            self.left = self.rng.randint(*HOLD)
            self.late = max(0, round(self.mean + self.rng.uniform(-self.spread, self.spread)))
        self.left -= 1
        self.shown = max(self.shown, self.n - 1 - self.late, 0)      # never back in time

    def __getitem__(self, i):
        return super().__getitem__(len(self) - self.n + self.shown if i == 0 else i)


def play(job):
    name, folder, family, seed, seconds, jitter = job
    w = floor.G1Floor2(seed, family, seconds)
    if jitter:
        w.past = Late(w.late, jitter / 1000 / floor.DT, random.Random(f"jitter:{family}:{seed}"))
    down, stood = 0, {}
    out = {"name": name, "family": family, "seed": seed, "seconds": seconds, "jitter": jitter, "late_ms": round(w.late * floor.DT * 1000)}
    try:
        with floor.Body(folder, w.spec()) as body:
            going = True
            while going:
                going = w.step(body.act(w.observe()))
                stands = w.d.qpos[2] > .6 and 1 - 2 * float(w.d.qpos[4] ** 2 + w.d.qpos[5] ** 2) > .85
                down += not stands
                stood[w.t] = bool(stands) if w.t in (int(6 / floor.DT), w.ticks) else None
        out.update(w.result(), down_s=round(down * floor.DT, 3), at_6=stood.get(int(6 / floor.DT)), at_end=stood[w.t])
    except floor.BodyError as err:
        out.update(error=str(err)[-300:], score=0.)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("each", type=int)
    p.add_argument("bodies", nargs="+")
    p.add_argument("--seconds", type=float, default=22.)
    p.add_argument("--jitter", default="0")
    p.add_argument("--families", default=",".join(floor.FAMILIES))
    p.add_argument("--seeds", default="100000,500000")
    a = p.parse_args()
    keys = ("name", "family", "seed", "seconds", "jitter")
    done = {tuple(json.loads(x)[k] for k in keys) for x in a.out.read_text().splitlines()} if a.out.exists() else set()
    tmp, low_high, jobs = Path(tempfile.mkdtemp(prefix="run-")), tuple(map(int, a.seeds.split(","))), []
    names = [b.partition("=")[::2] for b in a.bodies]
    for name, src in names:
        shutil.copytree(src, tmp / name, ignore=shutil.ignore_patterns("__pycache__", "*.so"))
    for f in a.families.split(","):
        for i, seed in enumerate(random.Random(f"trials:{f}").sample(range(*low_high), 1000)[:a.each]):
            jobs += [(i, (n, str(tmp / n), f, seed, a.seconds, j)) for j in map(float, a.jitter.split(",")) for n, _ in names if (n, f, seed, a.seconds, j) not in done]
    jobs = [j for _, j in sorted(jobs, key=lambda x: x[0])]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as ex, a.out.open("a") as fh:
        for r in ex.map(play, jobs):
            fh.write(json.dumps(r) + "\n")
            fh.flush()
    print(f"{len(jobs)} trials added")


if __name__ == "__main__":
    main()
