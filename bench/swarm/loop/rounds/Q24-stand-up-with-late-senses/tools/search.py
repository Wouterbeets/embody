#!/usr/bin/env python3
"""Evolution strategies on the get-up network's 62 motor numbers, with late and noisy senses: search.py OUT FOLDER --minutes M [--up NAME] [--legs NAME] [--params JSON]

The numbers are Q06's: last-layer bias and scale, kp and kd, left = right. Both halves of a mirrored pair play the same get-ups, one per family plus one more on ice and one
more under load. OUT gets curve.jsonl (40 held-out get-ups per family, every 8 generations) and theta.npz; --resume goes on from there.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

import late
from choose import bank
from late import FAMILIES, NB, SIGN, SWAP, Net, Pool

LEFT, MID, SIGNS, SWAPS = [*range(6), *range(15, 22)], [12, 13, 14], np.array(SIGN), np.array(SWAP)
SIGMA = np.r_[np.full(14, .10), np.full(16, .08), np.full(32, .10)]
DRAW = (*FAMILIES, "slippery", "payload")


def symmetric(left, mid, signed):
    v = np.zeros(NB)
    v[LEFT], v[SWAPS[LEFT]], v[MID] = left, left * (SIGNS[LEFT] if signed else 1), mid
    return v


def moved(base, th):
    n = base.copy()
    W, b = n.layers()[-1]
    scale, kp, kd = (np.exp(symmetric(t[:13], t[13:], False)) for t in (th[14:30], th[30:46], th[46:62]))
    W *= scale[:, None].astype(np.float32)
    b[:] = b * scale + symmetric(th[:13], [0, 0, th[13]], True)
    for key, f in (("kp", kp), ("kd", kd)):
        n.meta[key][:NB] = [round(float(a * g), 4) for a, g in zip(n.meta[key], f)]
    return n


def cost(r, fall):
    """Seconds: time not standing, `fall` for a failed get-up and for each fall, more for a slow one, 5 x summed effort."""
    return r.down_s + max(0., r.down_s - 2.) + fall * (r.falls + (not r.at_6) + (not r.at_end)) + 5 * r.effort * 8


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("folder")
    p.add_argument("--minutes", type=float, default=40)
    p.add_argument("--up", default="getup")
    p.add_argument("--legs", default="walk")
    p.add_argument("--params", default="{}")
    p.add_argument("--fall", type=float, default=3.)
    p.add_argument("--pairs", type=int, default=32)
    p.add_argument("--lr", type=float, default=.12)
    p.add_argument("--first", type=int, default=300_000)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    start, pool, params = time.time(), Pool(), json.loads(a.params)
    base, walk = Net(a.folder, a.up), Net(a.folder, a.legs).struct()
    search, held = bank(a.first, 300), bank(a.first + 5000, 40)
    by = {f: [s for s in search if s.family == f] for f in FAMILIES}
    dim = len(SIGMA)
    th, m, v, gen, path = np.zeros(dim), np.zeros(dim), 0., 0, []
    if a.resume:
        z = np.load(a.out / "theta.npz")
        th, m, v, gen, path = z["th"], z["m"], float(z["v"]), int(z["gen"]), list(z["path"])
    play = lambda jobs: pool.map([(n, walk, params, s, 8.) for n, s in jobs])       # noqa: E731
    ref = np.array([cost(r, a.fall) for r in play([(base.struct(), s) for s in held])])
    with open(a.out / "curve.jsonl", "a") as curve:
        while True:
            over = time.time() - start > 60 * a.minutes
            if gen % 8 == 0 or over:
                rs = play([(moved(base, th * SIGMA).struct(), s) for s in held])
                gain = ref - np.array([cost(r, a.fall) for r in rs])
                row = {"gen": gen, "minutes": round((time.time() - start) / 60, 1), "gain": round(gain.mean(), 3), "se": round(gain.std() / len(gain) ** .5, 3),
                       "failed": {f: sum(r.failed for r, s in zip(rs, held) if s.family == f) for f in FAMILIES}, "down_s": round(np.mean([r.down_s for r in rs]), 3),
                       "size": round(float(np.sqrt((th ** 2).mean())), 2)}
                print(json.dumps(row), flush=True)
                curve.write(json.dumps(row) + "\n")
                curve.flush()
            if over:
                break
            rng = np.random.default_rng([a.first, gen])
            eps, jobs, who = rng.standard_normal((a.pairs, dim)), [], []
            for i in range(a.pairs):
                draw = [by[f][rng.integers(len(by[f]))] for f in DRAW]
                for side in (1, -1):
                    net = moved(base, (th + side * eps[i]) * SIGMA).struct()
                    jobs += [(net, s) for s in draw]
                    who += [(i, side)] * len(draw)
            d = np.zeros(a.pairs)
            for (i, side), r in zip(who, play(jobs)):
                d[i] -= side * cost(r, a.fall) / (2 * len(DRAW))
            limit = 4 * np.median(np.abs(d))
            g = (np.clip(d, -limit, limit)[:, None] * eps).mean(0)
            gen += 1
            m, v = .9 * m + .1 * g, .98 * v + .02 * (g ** 2).mean()
            path.append(th.copy())
            th = th + a.lr * (m / (1 - .9 ** gen)) / max(np.sqrt(v / (1 - .98 ** gen)), 1e-9)
            np.savez(a.out / "theta.npz", th=th, m=m, v=v, gen=gen, path=np.array(path + [th]))


if __name__ == "__main__":
    sys.exit(main())
