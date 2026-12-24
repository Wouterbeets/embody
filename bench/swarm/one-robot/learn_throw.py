"""Search one underarm lob (CMA-ES, on the court) that drops the ball through a ring FAR metres ahead, from the balance's own standing pose.

    learn_throw.py --court court.mjb --minutes 10 --out throw.json
"""
import os
os.environ["OMP_NUM_THREADS"] = "1"
import argparse
import json
import time
import warnings
from multiprocessing import Pool
warnings.filterwarnings("ignore")

import cma
import numpy as np

from rehearse import Court

FAR = 2.3
START = np.array([[-.2, 0, .2, 1.5, -.25, 0, 1.0, 1.5, 0, -.3], [0, 0, .1, .6, -.25, 0, 1.1, 1.5, 0, -.3], [.1, 0, 0, -.5, -.25, 0, 1.0, 1.5, 0, 0],
                  [.1, 0, -.1, -1.5, -.25, 0, .8, 1.5, 0, .3], [.1, 0, -.1, -2.0, -.25, 0, .6, 1.5, 0, .3]])
N = START.size + 2


def params(x):
    K = START + .3 * x[:-2].reshape(START.shape)
    return dict(wound=K[0].round(4).tolist(), swing=K[1:].round(4).tolist(), release=round(float(np.clip(.21 + .05 * x[-2], .05, .39)), 4), stretch=round(float(1 + .3 * x[-1]), 4))


def score(r):
    if r["held"]:
        return -8.
    s = -(4 + .3 * r["short"]) if r["short"] else 0.
    return s - 2 * min(np.hypot(r["x"] - FAR, r["y"]), 3) - 2 * max(0, .95 - r["steep"]) - 6 * max(0, .985 - r["up"]) - .5 * r["drift"]


def start(court, n):
    global C, S
    C = Court(court); S = [C.ready(s) for s in range(n)]


def one(a):
    x, s = a
    C.load(S[s]); r = C.throw(params(x))
    return score(r), r["x"], r["y"], r["short"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--court", required=True); ap.add_argument("--out", required=True); ap.add_argument("--init")
    ap.add_argument("--minutes", type=float, default=10); ap.add_argument("--sigma", type=float, default=.4)
    a = ap.parse_args()
    x0 = np.array(json.load(open(a.init))["x"]) if a.init else np.zeros(N)
    es = cma.CMAEvolutionStrategy(x0, a.sigma, dict(popsize=20, seed=1, verbose=-9, CMA_diagonal=True))
    rng, t0, g = np.random.default_rng(0), time.time(), 0
    with Pool(4, start, (a.court, 12)) as pool:
        while time.time() - t0 < a.minutes * 60:
            X, k = es.ask(), rng.choice(8, 2, replace=False)
            f = np.array(pool.map(one, [(x, int(s)) for x in X for s in k], chunksize=2))[:, 0].reshape(len(X), -1)
            es.tell(X, list(-f.mean(1) + .5 * f.std(1))); g += 1
            if g % 10 == 0:
                r = np.array(pool.map(one, [(es.mean, s) for s in range(8, 12)]))
                print(f"{g:4d} {time.time() - t0:5.0f}s best {f.mean(1).max():6.2f} mean on 4 others {r[:, 0].mean():6.2f} x {r[:, 1].round(2)} y {r[:, 2].round(2)} short {r[:, 3].max():.1f} sigma {es.sigma:.2f}", flush=True)
                json.dump(dict(params(es.mean), x=es.mean.tolist(), far=FAR), open(a.out, "w"))
