"""Evolution strategies on the get-up network's 62 motor numbers (last-layer bias and scale, kp, kd).

    es_getup.py OUT --minutes M [--start FOLDER] [--walk FOLDER] [--wait S] [--fall COST] [--resume] [--mirror FOLDER]

Both halves of a mirrored pair play the same get-ups: one per family, plus one more on ice and one more under load. OUT gets curve.jsonl and
theta.npz after every generation; --mirror copies both to a second place now and then, --resume goes on from OUT.
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import numpy as np

import fast
from fast import CHAMPION, FAMILIES, Net, Pool, Rules

sys.path.append(str(fast.HERE.parents[1] / "Q06-g1-tune-the-net" / "tools"))
from es import Motors  # noqa: E402

DRAW = (*FAMILIES, "slippery", "payload")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--start", default=str(CHAMPION))
    p.add_argument("--minutes", type=float, default=40)
    p.add_argument("--pairs", type=int, default=48)
    p.add_argument("--lr", type=float, default=.12)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--walk", default=str(fast.WALK_FOLDER))
    p.add_argument("--wait", type=float, help="hand over this long after it first stood (s); without it, only a calm stand will do")
    p.add_argument("--fall", type=float, default=1., help="seconds charged for a fall")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--mirror", type=Path)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    start, pool = time.time(), Pool()
    rules = Rules(early=4, wait=int(500 * a.wait), up_z=.5, up_cos=.75, catch_ticks=500) if a.wait else fast.CHAMPION_RULES
    walk = Net(a.walk).struct()
    space = Motors(Net(a.start, "getup_policy"), pool)
    dim, lo = len(space.sigma), 100_000 * a.seed
    search, held = fast.bank(FAMILIES, range(lo, lo + 400)), fast.bank(FAMILIES, range(lo + 5000, lo + 5040))
    by = {f: [fast.getup(s) for s in search if s.family == f] for f in FAMILIES}
    held_eps, fam = [fast.getup(s) for s in held], np.array([s.family for s in held])

    def play(jobs):
        return list(pool.ex.map(lambda j: pool.one(walk, j[1], up=j[0], rules=rules), jobs))

    th, m, v, gen, path = np.zeros(dim), np.zeros(dim), 0., 0, []
    if a.resume:
        z = np.load(a.out / "theta.npz")
        th, m, v, gen, path = z["th"], z["m"], float(z["v"]), int(z["gen"]), list(z["path"])
    ref = np.array([fast.getup_cost(r, a.fall) for r in play([(Net(a.start, "getup_policy").struct(), e) for e in held_eps])])
    curve = open(a.out / "curve.jsonl", "a")
    while True:
        if gen % 8 == 0:
            net = space.net(th * space.sigma).struct()
            rs = play([(net, e) for e in held_eps])
            gain = ref - np.array([fast.getup_cost(r, a.fall) for r in rs])
            row = {"gen": gen, "minutes": round((time.time() - start) / 60, 1), "gain_s": round(gain.mean(), 3), "se": round(gain.std() / len(gain) ** .5, 3),
                   "by_family": {f: round(gain[fam == f].mean(), 2) for f in FAMILIES}, "falls": {f: sum(r.falls for r, k in zip(rs, fam) if k == f) for f in FAMILIES},
                   "down_s": round(np.mean([(r.t - r.up_ticks) * .002 for r in rs]), 3), "effort": round(np.mean([r.effort_sum * .002 for r in rs]), 4),
                   "size": round(float(np.sqrt((th ** 2).mean())), 2)}
            print(json.dumps(row), flush=True)
            curve.write(json.dumps(row) + "\n")
            curve.flush()
            if a.mirror:
                a.mirror.mkdir(parents=True, exist_ok=True)
                for f in ("curve.jsonl", "theta.npz"):
                    if (a.out / f).exists():
                        shutil.copy(a.out / f, a.mirror / f)
        if time.time() - start > 60 * a.minutes:
            break
        rng = np.random.default_rng([a.seed, gen])
        eps = rng.standard_normal((a.pairs, dim))
        jobs, who = [], []
        for i in range(a.pairs):
            draw = [by[f][rng.integers(len(by[f]))] for f in DRAW]
            for side in (1, -1):
                net = space.net((th + side * eps[i]) * space.sigma).struct()
                jobs += [(net, e) for e in draw]
                who += [(i, side)] * len(draw)
        d = np.zeros(a.pairs)
        for (i, side), r in zip(who, play(jobs)):
            d[i] -= side * fast.getup_cost(r, a.fall) / (2 * len(DRAW))
        d = np.clip(d, -4 * np.median(np.abs(d)), 4 * np.median(np.abs(d)))
        g = (d[:, None] * eps).mean(0)
        gen += 1
        m, v = .9 * m + .1 * g, .98 * v + .02 * (g ** 2).mean()
        path.append(th.copy())
        th = th + a.lr * (m / (1 - .9 ** gen)) / max(np.sqrt(v / (1 - .98 ** gen)), 1e-9)
        np.savez(a.out / "theta.npz", th=th, m=m, v=v, gen=gen, path=np.array(path + [th]), sigma=space.sigma)


if __name__ == "__main__":
    main()
