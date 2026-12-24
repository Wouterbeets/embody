"""What the frozen swings do on development seeds: the averages the bets are made from. Writes calibration.json.

    ~/tv/bin/python calibrate.py distance aim javelin
"""
import os
os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from aim import command
from body import Body, features, flight
from swing import Thrower

HERE = Path(__file__).parent


def start(event):
    global T, E, F
    T, E, F = Thrower("javelin" if event == "javelin" else "ball"), event, np.load(HERE / f"{event}.npz")


def one(a):
    seed, d, b = a
    x, kw = command(F["z"], d, b) if E == "aim" else (F["x"], {})
    path = []

    def hook(T, t, out):
        path.append(T.d.xpos[T.g.palm] + T.d.xmat[T.g.palm].reshape(3, 3) @ T.grip_x)
    r = T.play(x, seed=seed, end=2.8, hook=hook, **kw)
    if r["land"] is None or r["out"] is None: return None
    return dict(cmd=(d, b), rel=r["rel"], t=r["out"][0], v=r["out"][2], land=r["land"][:2], path=np.array(path), bad=r["fall"] or r["foul"])


def main(event):
    rng = np.random.default_rng(7)
    n = 480 if event == "aim" else 100
    jobs = [(int(s), rng.uniform(2.6, 8.6), rng.uniform(-.32, .32)) for s in rng.integers(0, 900, n)]
    with Pool(4, start, (event,)) as p:
        R = [r for r in p.map(one, jobs, chunksize=4) if r]
    lag = round(float(np.median([r["t"] - r["rel"] for r in R])), 3)
    v = np.array([r["v"] for r in R]); land = np.array([r["land"] for r in R])
    speed, angle = np.linalg.norm(v, axis=1), np.degrees(np.arctan2(v[:, 2], np.hypot(v[:, 0], v[:, 1])))
    rows = []
    for r in R:
        i = int(round((r["rel"] + lag) * 1000)); p, q = r["path"][i - 1], r["path"][i - 9]
        u = (p - q) / .008
        raw = np.r_[p[0] + u[0] * .8, p[1] + u[1] * .8] if event == "javelin" else flight(p, u)
        rows.append(np.r_[1, raw, u])
    A = np.array(rows)
    W = np.linalg.solve(A.T @ A + 1e-3 * np.eye(A.shape[1]), A.T @ land)
    miss = np.linalg.norm(A @ W - land, axis=1)
    c = dict(lag=lag, predict=W.T.round(4).tolist(), throws=len(R), bad=int(sum(r["bad"] for r in R)),
             prediction_error=round(float(miss.mean()), 3))
    hs = np.linalg.norm(A[:, 3:], axis=1); ha = np.degrees(np.arctan2(A[:, 5], np.hypot(A[:, 3], A[:, 4])))
    if event == "aim":
        X = np.array([features(*r["cmd"]) for r in R])
        M = np.linalg.lstsq(X, land, rcond=None)[0]
        rad = np.hypot(*land.T); U = np.stack([np.ones_like(rad), rad, rad ** 2], 1)
        polar = np.stack([rad, np.arctan2(land[:, 1], land[:, 0])], 1)
        P = np.linalg.lstsq(X, polar, rcond=None)[0]
        c.update(map=P.T.round(5).tolist(), spread=round(float(np.linalg.norm(X @ M - land, axis=1).mean()), 3), gain=.4,
                 speed=np.linalg.lstsq(U, hs, rcond=None)[0].round(4).tolist(), angle=np.linalg.lstsq(U, ha, rcond=None)[0].round(4).tolist())
    else:
        c.update(speed=round(float(hs.mean()), 3), angle=round(float(ha.mean()), 2), land=land.mean(0).round(3).tolist(),
                 spread=round(float(np.linalg.norm(land - land.mean(0), axis=1).mean()), 3))
    f = HERE / "calibration.json"
    book = json.loads(f.read_text()) if f.exists() else {}
    book[event] = c; f.write_text(json.dumps(book, indent=1) + "\n")
    print(event, {k: v for k, v in c.items() if k not in ("predict", "map")})


if __name__ == "__main__":
    for e in sys.argv[1:]: main(e)
