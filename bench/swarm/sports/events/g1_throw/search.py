"""Search for a swing with CMA-ES, four throws at a time.

    ~/tv/bin/python search.py --kind ball --style over --minutes 10 --out /tmp/over.npz [--init x.npz] [--seeds 2]
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import argparse
import math
import pickle
import time
from multiprocessing import Pool

import warnings
warnings.filterwarnings("ignore")
import cma
import numpy as np

from swing import N, SECTOR, UP, Thrower, split

#         waist y r p, shoulder p r y, elbow, wrist r p y
STYLES = {
    "over": [[0, 0, 0, -1, -.2, 0, 0, -.5, 0, 0], [-.9, 0, -.3, -2.9, -.3, 0, -.6, -1.5, -.5, 0], [-.5, 0, -.3, -2.9, -.3, 0, -.6, -1.5, -.5, 0],
             [0, 0, 0, -2.8, -.3, 0, -.4, -1.5, -.5, 0], [.4, 0, .3, -2.2, -.3, 0, .4, -1.5, 0, 0], [.6, 0, .5, -1.5, -.3, 0, 1.2, -1.5, .5, 0],
             [.6, 0, .5, -.9, -.3, 0, 1.4, -1.5, .5, 0], [.6, 0, .4, -.3, -.3, 0, 1.4, -1, .3, 0]],
    "side": [[0, 0, 0, -.6, -.8, 0, .6, 0, 0, 0], [-1.3, 0, 0, 0, -1.5, 0, .8, 0, 0, -.5], [-.9, 0, 0, 0, -1.5, 0, .8, 0, 0, -.5],
             [-.3, 0, 0, -.2, -1.5, 0, .9, 0, 0, -.5], [.4, 0, 0, -.6, -1.5, 0, 1.1, 0, 0, 0], [.9, 0, 0, -1, -1.4, 0, 1.4, 0, 0, .5],
             [1.2, 0, 0, -1.4, -1.2, 0, 1.4, 0, 0, .5], [1.2, 0, 0, -1.5, -.8, 0, 1.2, 0, 0, .3]],
    "under": [[0, 0, 0, 0, -.2, 0, 1.2, 1.5, 0, 0], [-.4, 0, .3, 1.8, -.2, 0, 1.4, 1.5, 0, -.4], [-.2, 0, .3, 1.8, -.2, 0, 1.4, 1.5, 0, -.4],
              [0, 0, .2, 1.0, -.2, 0, 1.4, 1.5, 0, -.4], [.2, 0, 0, 0, -.2, 0, 1.4, 1.5, 0, 0], [.2, 0, -.2, -1.0, -.2, 0, 1.3, 1.5, 0, .4],
              [.2, 0, -.3, -1.8, -.2, 0, 1.0, 1.5, 0, .4], [.2, 0, -.2, -2.2, -.2, 0, .8, 1.5, 0, .2]],
    "javelin": [[0, 0, 0, -1.6, -.3, 0, .2, 0, 0, 0], [-.9, 0, -.3, -2.3, -.5, 0, .2, 0, 0, 0], [-.6, 0, -.3, -2.5, -.5, 0, .1, 0, 0, 0],
                [0, 0, 0, -2.6, -.4, 0, .3, 0, 0, 0], [.3, 0, .3, -2.3, -.3, 0, .8, 0, 0, 0], [.5, 0, .4, -1.8, -.3, 0, 1.2, 0, 0, 0],
                [.5, 0, .4, -1.2, -.3, 0, 1.4, 0, 0, 0], [.5, 0, .3, -.6, -.3, 0, 1.4, 0, 0, 0]],
    "sling": [[0, 0, 0, 0, -.2, 0, 1.2, 0, 0, 0], [-.4, 0, .3, 1.8, -.2, 0, 1.4, 0, 0, 0], [-.2, 0, .3, 1.8, -.2, 0, 1.4, 0, 0, 0],
              [0, 0, .2, 1.0, -.2, 0, 1.4, 0, 0, 0], [.2, 0, 0, 0, -.2, 0, 1.4, 0, 0, 0], [.2, 0, -.2, -1.0, -.2, 0, 1.3, 0, 0, 0],
              [.2, 0, -.3, -1.8, -.2, 0, 1.0, 0, 0, 0], [.2, 0, -.2, -2.2, -.2, 0, .8, 0, 0, 0]],
}
RELEASE = {"over": (-math.pi / 2, -1.6), "side": (0, 0), "under": (math.pi / 2, -1), "javelin": (-math.pi / 2, -1.2), "sling": (math.pi / 2, -.8)}  # which way the hand turns, and where
STANCE = eval(os.environ.get("THROW_STANCE", "(.30, -.30, .65)"))
TIP = int(os.environ.get("THROW_TIP", -1))
QUICK = float(os.environ.get("THROW_QUICK", 0))      # or this long after the release, landing point by ballistics (ball only)
AFTER = float(os.environ.get("THROW_AFTER", 0))      # judge until this long after landing, as the rules do
END = float(os.environ.get("THROW_END", 2.8))


def score(r):
    """Metres past the line, minus what the rules forbid."""
    s = 0.0
    if r["land"] is None:
        s -= 3
    else:
        x, y = r["land"][0], r["land"][1]
        s += x - 2 * max(0, abs(y) - .6 * SECTOR * max(x, 0))
    if r["fall"]:
        s -= 3 + 4 * max(0, (r["t_land"] + AFTER if AFTER and r["land"] is not None else END) - r["t_fall"])
    else:
        s -= .3 * min(r["spin"], 3) + 2 * min(r["drift"], 2) + 3 * (1 - r["up"])
    s -= max(0, r["line"] + .02) * 15 + (.5 if r["foul"] else 0) + (.5 if r.get("rehit") else 0)
    s -= 15 * max(0, r["overspeed"] - 1)                 # no joint faster than its motor's top speed before the release
    if KIND == "javelin" and r["land"] is not None:
        s -= 10 * max(0, .3 + r["axis"][2])          # the point must come down first
        s -= 5 * max(0, r["attack"] - 1.2) + .3 * max(0, r["tumble"] - 4)      # and stay in front all the way: a tumbling stick is no javelin throw
    return s


def start(kind):
    global T, KIND
    KIND = kind; T = Thrower(kind, STANCE, TIP)


def one(a):
    return score(T.play(a[0], seed=a[1], end=6 if AFTER else END, after=AFTER, quick=QUICK))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--kind", default="ball"); p.add_argument("--style", default="over"); p.add_argument("--init"); p.add_argument("--resume")
    p.add_argument("--minutes", type=float, default=10); p.add_argument("--sigma", type=float, default=.2)
    p.add_argument("--pop", type=int, default=48); p.add_argument("--seeds", type=int, default=1)
    p.add_argument("--out", required=True); p.add_argument("--procs", type=int, default=4)
    a = p.parse_args()
    x0 = np.zeros(N)
    split(x0)["up"][:], split(x0)["misc"][6:8] = STYLES[a.style], RELEASE[a.style]
    if a.init: x0 = np.load(a.init)["x"]; x0 = np.r_[x0, np.zeros(N - len(x0))]
    es = cma.CMAEvolutionStrategy(x0, a.sigma, dict(popsize=a.pop, seed=1, verbose=-9, CMA_diagonal=True))
    if a.resume: es = pickle.load(open(a.resume, "rb"))
    t0, gen, rng = time.time(), 0, np.random.default_rng(0)
    with Pool(a.procs, start, (a.kind,)) as pool:
        print("start", round(np.mean(pool.map(one, [(x0, s) for s in range(8)])), 2), flush=True)
        while time.time() - t0 < a.minutes * 60:
            X = es.ask(); S = rng.integers(0, 1000, a.seeds)
            f = np.array(pool.map(one, [(x, int(s)) for x in X for s in S], chunksize=4)).reshape(len(X), -1)
            es.tell(X, list(-(f.mean(1) - (.5 * f.std(1) if a.seeds > 1 else 0))))
            gen += 1
            if gen % 10 == 0:
                m = pool.map(one, [(es.mean, s) for s in range(900, 908)])
                print(f"{gen:5d} {time.time() - t0:6.0f}s best {f.mean(1).max():6.2f} mean {np.mean(m):6.2f} min {np.min(m):6.2f} sigma {es.sigma:.3f}", flush=True)
                np.savez(a.out, x=es.mean, stance=STANCE, tip=TIP, score=np.mean(m)); pickle.dump(es, open(a.out + ".pkl", "wb"))
