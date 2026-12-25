#!/usr/bin/env python3
"""Evolution strategies on the walking network with late, noisy senses, all seven families: search.py SPACE OUT FOLDER --minutes M [--legs NAME]

SPACE: inputs (Q06's: a gain for each input, left = right, and four offsets) or motors (Q24's: last-layer bias and scale, kp and kd) or both.
An episode is 8 s long and starts 0.2 s before the first command, in a state that the start body reached itself. Both halves of a mirrored pair play the same episodes,
one per family. OUT gets curve.jsonl (held-out episodes, every 5 generations) and theta.npz. It stops when 20 generations bring nothing.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

import motors
from choose import bank
from late import FAMILIES, NB, SWAP, Net, Pool

SECONDS, FALL, EFFORT, NOBS = 8., .05, 3., 105


class Motors:
    def __init__(self, base):
        self.base, self.sigma = base, motors.SIGMA

    def net(self, th):
        return motors.moved(self.base, th * self.sigma)


class Inputs:
    """Log gain of each input, and offsets of the inputs that have no left or right: lean and speed forward, height, commanded speed."""
    GROUPS = [[i] for i in range(13)] + [[14, 15], [16, 17]]
    OFFSET = [(0, .02), (6, .03), (9, .01), (10, .03)]

    def __init__(self, base):
        self.base = base
        self.groups = self.GROUPS + [sorted({18 + k * NB + j, 18 + k * NB + SWAP[j]}) for k in range(3) for j in (*range(6), *range(15, 22), 12, 13, 14)]
        self.sigma = np.r_[np.full(len(self.groups), .10), np.ones(len(self.OFFSET))]

    def net(self, th):
        n, th = self.base.copy(), th * self.sigma
        mu, inv = n.w[:NOBS], n.w[NOBS:2 * NOBS]
        for g, t in zip(self.groups, th):
            inv[g] *= np.exp(t)
        for (i, unit), t in zip(self.OFFSET, th[len(self.groups):]):
            mu[i] -= unit * t
        return n


class Both:
    def __init__(self, base):
        self.inputs = Inputs(base)
        self.k, self.sigma = len(self.inputs.sigma), np.r_[self.inputs.sigma, motors.SIGMA]

    def net(self, th):
        return motors.moved(self.inputs.net(th[:self.k]), th[self.k:] * motors.SIGMA)


def value(r, r0, sway):
    return r.score - FALL * r.falls - sway * (r.sway - r0.sway) - EFFORT * (r.effort - r0.effort)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("space", choices=("inputs", "motors", "both"))
    p.add_argument("out", type=Path)
    p.add_argument("folder")
    p.add_argument("--legs", default="walk")
    p.add_argument("--minutes", type=float, default=60)
    p.add_argument("--pairs", type=int, default=32)
    p.add_argument("--lr", type=float, default=.12)
    p.add_argument("--sway", type=float, default=.05, help="price of 1 rad/s of torso sway")
    p.add_argument("--first", type=int, default=340_000)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    start, pool = time.time(), Pool()
    up, base = Net(a.folder, "getup").struct(), Net(a.folder, a.legs)
    space = {"inputs": Inputs, "motors": Motors, "both": Both}[a.space](base)
    search, held = bank(a.first, 80), bank(a.first + 5000, 24)
    list(pool.ex.map(lambda s: pool.save(up, base.struct(), {}, s), search + held))
    play = lambda jobs: pool.map([(up, n, {}, s, SECONDS, True) for n, s in jobs])       # noqa: E731
    first = dict(zip(map(id, search + held), play([(base.struct(), s) for s in search + held])))
    by = {f: [s for s in search if s.family == f] for f in FAMILIES}
    ref, fam = np.array([value(first[id(s)], first[id(s)], a.sway) for s in held]), np.array([s.family for s in held])
    dim = len(space.sigma)
    th, m, v, gen, path, best = np.zeros(dim), np.zeros(dim), 0., 0, [np.zeros(dim)], (0., 0)
    with open(a.out / "curve.jsonl", "w") as curve:
        while True:
            over = time.time() - start > 60 * a.minutes
            if gen % 5 == 0 or over:
                mean = np.mean(path[-5:], 0)                                    # the mean of the last centres is steadier than the last one
                rs = play([(space.net(mean).struct(), s) for s in held])
                gain = np.array([value(r, first[id(s)], a.sway) for r, s in zip(rs, held)]) - ref
                row = {"gen": gen, "minutes": round((time.time() - start) / 60, 1), "gain": round(gain.mean(), 4), "se": round(gain.std() / len(gain) ** .5, 4),
                       "score": round(np.mean([r.score - first[id(s)].score for r, s in zip(rs, held)]), 4), "falls": sum(r.falls for r in rs), "falls0": sum(first[id(s)].falls for s in held),
                       "sway": round(np.mean([r.sway - first[id(s)].sway for r, s in zip(rs, held)]), 3), "by_family": {f: round(gain[fam == f].mean(), 4) for f in FAMILIES},
                       "size": round(float(np.sqrt((mean ** 2).mean())), 2)}
                print(json.dumps(row), flush=True)
                curve.write(json.dumps(row) + "\n")
                curve.flush()
                if gain.mean() > best[0]:
                    best = (gain.mean(), gen)
                    np.savez(a.out / "best.npz", th=mean, gen=gen)
                    space.net(mean).save(a.out, "walk")
                if over or gen - best[1] >= 20:
                    break
            rng = np.random.default_rng([a.first, gen])
            eps, jobs, who = rng.standard_normal((a.pairs, dim)), [], []
            for i in range(a.pairs):
                draw = [by[f][rng.integers(len(by[f]))] for f in FAMILIES]
                for side in (1, -1):
                    net = space.net(th + side * eps[i]).struct()
                    jobs += [(net, s) for s in draw]
                    who += [(i, side, first[id(s)]) for s in draw]
            d = np.zeros(a.pairs)
            for (i, side, r0), r in zip(who, play(jobs)):
                d[i] += side * value(r, r0, a.sway) / (2 * len(FAMILIES))
            limit = 4 * np.median(np.abs(d))
            g = (np.clip(d, -limit, limit)[:, None] * eps).mean(0)
            gen += 1
            m, v = .9 * m + .1 * g, .98 * v + .02 * (g ** 2).mean()
            th = th + a.lr * (m / (1 - .9 ** gen)) / max(np.sqrt(v / (1 - .98 ** gen)), 1e-9)
            path.append(th.copy())
            np.savez(a.out / "theta.npz", path=np.array(path))


if __name__ == "__main__":
    sys.exit(main())
