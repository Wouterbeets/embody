"""Search for one swing that lands on any point 3 to 8 m away. The swing bends smoothly with the target.

    ~/tv/bin/python aim.py --minutes 15 --out aim.npz
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import argparse
import json
import math
import pickle
import time
import warnings
from multiprocessing import Pool
warnings.filterwarnings("ignore")

import cma
import numpy as np

from search import STYLES
from swing import N, Thrower, split

QUICK = float(os.environ.get("THROW_QUICK", 0))      # or this long after the release, landing point by ballistics (ball only)
AFTER = float(os.environ.get("THROW_AFTER", 0))
END = float(os.environ.get("THROW_END", 2.8))
STANCE = eval(os.environ.get("THROW_STANCE", "(.30, -.30, .65)"))
M = 2 * N + 8


def command(z, dist, bearing):
    """Search vector and target to the arguments of Thrower.play."""
    u, x, e = (dist - 5.5) / 2.5, z[:N] + .3 * (dist - 5.5) / 2.5 * z[N:2 * N], z[2 * N:]
    x = x.copy()
    split(x)["misc"][7] += .2 * (e[6] * u + e[7] * u * u)
    stretch = 1.5 + .2 * e[0] - (.3 + .1 * e[1]) * u + .1 * e[2] * u * u
    return x, dict(stretch=max(.8, stretch), yaw=-.5 + .2 * e[3] + .1 * e[4] * u + bearing * (1 + .5 * e[5]), step_in=.08, home=-.55)


def features(d, b):
    u, w = (d - 5.5) / 2.5, b / .3
    return np.array([1, u, u * u, u ** 3, w, w * u, w * w, w * u * u, w * w * u, w ** 3])


def invert(M, d, b):
    """Commanded distance and bearing whose average landing is (d, b)."""
    M, c = np.array(M), np.array([d, b])
    for _ in range(20):
        c = c + .8 * (np.array([d, b]) - M @ features(*c))
        c = np.clip(c, [-1, -.6], [10, .6])
    return c


def targets(rng):
    lo = [3, 4, 5, 6, 7, 3]
    return [(rng.uniform(a, a + (1 if i < 5 else 5)), rng.uniform(-math.radians(15), math.radians(15))) for i, a in enumerate(lo)]


def error(r, dist, bearing):
    if r["land"] is None:
        return dist
    return math.hypot(r["land"][0] - dist * math.cos(bearing), r["land"][1] - dist * math.sin(bearing))


def score(r, dist, bearing):
    s = -2 * min(error(r, dist, bearing), 6)
    if r["fall"]: s -= 1.5 + 2 * max(0, (r["t_land"] + AFTER if AFTER and r["land"] is not None else END) - r["t_fall"])
    else: s -= .1 * min(r["spin"], 3) + .2 * min(r["drift"], 2) + 1.0 * (1 - r["up"])
    return s - 15 * max(0, r["overspeed"] - 1) - max(0, r["line"] + .02) * 15 - (.5 if r["foul"] else 0) - (.3 if r.get("rehit") else 0)


def start(landing_map=None):
    global T, MAP
    MAP = landing_map
    T = Thrower("ball", STANCE)


def one(a):
    z, dist, bearing, seed = a
    x, kw = command(z, *(invert(MAP, dist, bearing) if MAP else (dist, bearing)))
    r = T.play(x, seed=seed, end=6 if AFTER else END, after=AFTER, quick=QUICK, **kw)
    return score(r, dist, bearing), error(r, dist, bearing), r["fall"] or r["foul"]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--init"); p.add_argument("--resume"); p.add_argument("--map"); p.add_argument("--rounds", type=int, default=1); p.add_argument("--minutes", type=float, default=15)
    p.add_argument("--sigma", type=float, default=.1); p.add_argument("--pop", type=int, default=28)
    p.add_argument("--procs", type=int, default=4); p.add_argument("--out", required=True)
    a = p.parse_args()
    z0 = np.zeros(M)
    split(z0[:N])["up"][:], split(z0[:N])["misc"][6] = STYLES["under"], math.pi / 2       # an arm-only underarm lob
    if a.init: z0 = np.load(a.init)["z"]
    es = cma.CMAEvolutionStrategy(z0, a.sigma, dict(popsize=a.pop, seed=1, verbose=-9, CMA_diagonal=True))
    if a.resume: es = pickle.load(open(a.resume, "rb"))
    rng, t0, gen = np.random.default_rng(0), time.time(), 0
    check = [(*t, 900 + s) for s in range(12) for t in targets(np.random.default_rng(900 + s))]
    with Pool(a.procs, start, (json.load(open(a.map))["aim"]["map"] if a.map else None,)) as pool:
        def report(z):
            r = np.array(pool.map(one, [(z, *c) for c in check]))
            return r[:, 0].mean(), f"score {r[:, 0].mean():6.2f} error {r[:, 1].mean():.3f} median {np.median(r[:, 1]):.3f} fouls {int(r[:, 2].sum())}/{len(r)}"
        print("start", report(z0)[1], flush=True)
        while time.time() - t0 < a.minutes * 60:
            Z, k = es.ask(), [(*t, int(rng.integers(0, 900))) for _ in range(a.rounds) for t in targets(rng)]
            s = np.array(pool.map(one, [(z, *c) for z in Z for c in k], chunksize=3))[:, 0].reshape(len(Z), -1)
            es.tell(Z, list(-s.mean(1))); gen += 1
            if gen % 10 == 0:
                v, line = report(es.mean)
                print(f"{gen:5d} {time.time() - t0:6.0f}s {line} sigma {es.sigma:.3f}", flush=True)
                np.savez(a.out, z=es.mean, stance=STANCE, tip=-1, score=v); pickle.dump(es, open(a.out + ".pkl", "wb"))
