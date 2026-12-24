"""Evolution strategies on a few numbers around the walking network.

    es.py SPACE OUT --minutes M [--start FOLDER]     SPACE: motors, inputs, lowrank

Each generation draws mirrored pairs of perturbations. Both halves of a pair play the same episodes, one per family,
so luck of the draw cancels inside the pair; different pairs play different episodes. OUT gets curve.jsonl and
theta.npz (search centre after every generation).
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

import fast
from fast import FAMILIES, KIT, NB, Net, Pool, rc

TICKS = 3500                                    # 7 s
PAIRS_LEFT = list(range(6)) + list(range(15, 22))       # leg and arm joints, left side
MID = [12, 13, 14]
SIGN, SWAP = np.array(rc._SIGN[:NB]), np.array(rc._SWAP[:NB])
EFFORT_PRICE, FALL_S, LEVEL = 3., 2.5, .88


def symmetric(x_left, x_mid, signed):
    """29 joint values from left-side and middle values. Signed quantities (angles) flip where the mirror flips them."""
    v = np.zeros(NB)
    v[PAIRS_LEFT] = x_left
    v[SWAP[PAIRS_LEFT]] = x_left * (SIGN[PAIRS_LEFT] if signed else 1)
    v[MID] = x_mid
    return v


class Motors:
    """Output bias (14), and log changes of action scale, kp and kd (16 each)."""
    sigma = np.r_[np.full(14, .10), np.full(16, .08), np.full(32, .10)]

    def __init__(self, base, pool):
        self.base = base

    def net(self, th):
        n = self.base.copy()
        W, b = n.layers()[-1]
        bias = symmetric(th[:13], [0, 0, th[13]], True)          # a sideways waist offset has no good sign
        scale, kp, kd = (np.exp(symmetric(t[:13], t[13:], False)) for t in (th[14:30], th[30:46], th[46:62]))
        W *= scale[:, None].astype(np.float32)
        b[:] = b * scale + bias
        for key, f in (("kp", kp), ("kd", kd)):
            n.meta[key][:NB] = [round(float(a * f_), 4) for a, f_ in zip(n.meta[key], f)]
        return n


class Inputs:
    """How loudly the network hears each input (log gain), and offsets of the inputs that have no left or right."""
    JOINT = PAIRS_LEFT + MID
    GROUPS = [[0], [1], [2], [3], [4], [5], [6], [7], [8], [9], [10], [11], [12], [14, 15], [16, 17]]
    OFFSET = [(0, .02), (6, .03), (9, .01), (10, .03)]          # lean forward, speed forward, height, commanded speed

    def __init__(self, base, pool):
        self.base = base
        self.groups = self.GROUPS + [sorted({18 + k * NB + j, 18 + k * NB + int(SWAP[j])}) for k in range(3) for j in self.JOINT]
        self.sigma = np.r_[np.full(len(self.groups), .10), np.ones(len(self.OFFSET))]

    def net(self, th):
        n = self.base.copy()
        mu, inv = n.w[:fast.NOBS], n.w[fast.NOBS:2 * fast.NOBS]
        for g, t in zip(self.groups, th):
            inv[g] *= np.exp(t)
        for (i, unit), t in zip(self.OFFSET, th[len(self.groups):]):
            mu[i] -= unit * t
        return n


class LowRank:
    """W += D V: V holds the 8 strongest directions of the last hidden layer on the champion's own walks."""
    RANK = 8

    def __init__(self, base, pool):
        self.base = base
        W = base.layers()[-1][0]
        _, s, vt = np.linalg.svd(W, full_matrices=False)
        self.V, self.s = vt[:self.RANK], s[:self.RANK]
        self.sigma = np.full(NB * self.RANK, .04)

    def net(self, th):
        n = self.base.copy()
        W, _ = n.layers()[-1]
        W += ((th.reshape(NB, self.RANK) * self.s) @ self.V).astype(np.float32)
        return n


SPACES = {"motors": Motors, "inputs": Inputs, "lowrank": LowRank}


def value(r, effort0):
    """What the search climbs: the track's score, minus effort above the champion's, minus the rest of an unfinished get-up."""
    sec = (TICKS - 500) * fast.DT
    owed = max(0., FALL_S - r.down_ticks * fast.DT) * LEVEL if r.down_at_end else 0.
    return (r.score_sum * fast.DT - owed) / sec - EFFORT_PRICE * (r.effort_sum / r.t - effort0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("space", choices=SPACES)
    p.add_argument("out", type=Path)
    p.add_argument("--start", default=str(KIT / "champion"))
    p.add_argument("--minutes", type=float, default=60)
    p.add_argument("--pairs", type=int, default=64)
    p.add_argument("--lr", type=float, default=.12)
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    pool, rng = Pool(), np.random.default_rng(a.seed)
    space = SPACES[a.space](Net(a.start), pool)
    dim, champion = len(space.sigma), Net().struct()
    lo = 100_000 + 10_000 * a.seed
    bank = fast.short_bank(FAMILIES, range(lo, lo + 500), pool)
    held = fast.short_bank(FAMILIES, range(lo + 5000, lo + 5060), pool)
    by = {f: [s for s in bank if s.family == f] for f in FAMILIES}
    base_held = pool.map([(champion, s.short) for s in held])
    base_bank = pool.map([(champion, s.short) for s in bank])
    for s, r in zip(bank + held, base_bank + base_held):
        s.effort0 = r.effort_sum / r.t
    ref = np.array([value(r, s.effort0) for s, r in zip(held, base_held)])
    fam = np.array([s.family for s in held])

    th, m, v, path, start, played = np.zeros(dim), np.zeros(dim), np.zeros(dim), [], time.time(), 0
    curve, gen = open(a.out / "curve.jsonl", "w"), 0
    while True:
        if gen % 8 == 0:
            rs = pool.map([(space.net(th * space.sigma).struct(), s.short) for s in held])
            gain = np.array([value(r, s.effort0) for s, r in zip(held, rs)]) - ref
            row = {"gen": gen, "minutes": round((time.time() - start) / 60, 1), "episodes": played, "gain": round(gain.mean(), 5),
                   "se": round(gain.std() / len(gain) ** .5, 5), "by_family": {f: round(gain[fam == f].mean(), 4) for f in FAMILIES},
                   "falls": sum(r.falls for r in rs), "falls0": sum(r.falls for r in base_held),
                   "effort": round(np.mean([r.effort_sum / r.t - s.effort0 for r, s in zip(rs, held)]), 5), "size": round(float(np.sqrt((th ** 2).mean())), 2)}
            curve.write(json.dumps(row) + "\n")
            curve.flush()
            print(row, flush=True)
            np.savez(a.out / "theta.npz", path=np.array(path + [th]), sigma=space.sigma)
        if time.time() - start > 60 * a.minutes:
            break
        eps = rng.standard_normal((a.pairs, dim))
        draw = [[by[f][rng.integers(len(by[f]))] for f in FAMILIES] for _ in range(a.pairs)]
        jobs, who = [], []
        for i in range(a.pairs):
            for side in (1, -1):
                net = space.net((th + side * eps[i]) * space.sigma).struct()
                jobs += [(net, s.short) for s in draw[i]]
                who += [(i, side, s.effort0) for s in draw[i]]
        d = np.zeros(a.pairs)
        for (i, side, e0), r in zip(who, pool.map(jobs)):
            d[i] += side * value(r, e0) / (2 * len(FAMILIES))
        played += len(jobs)
        d = np.clip(d, -4 * np.median(np.abs(d)), 4 * np.median(np.abs(d)))     # one lucky fall must not steer a generation
        g = (d[:, None] * eps).mean(0)
        gen += 1
        m, v = .9 * m + .1 * g, .98 * v + .02 * (g ** 2).mean()                 # one step size for all: they share units of sigma
        path.append(th.copy())
        th = th + a.lr * (m / (1 - .9 ** gen)) / np.sqrt(v / (1 - .98 ** gen)).clip(1e-9)
    curve.close()


if __name__ == "__main__":
    main()
