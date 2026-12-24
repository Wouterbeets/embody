"""Chart a learned lob: where it lands when it is stretched and turned, and how much it scatters. Adds "chart" to throw.json.

    chart_throw.py --court court.mjb --throw throw.json --out body/throw.json
"""
import argparse
import json
from multiprocessing import Pool

import numpy as np

from rehearse import RING_Z, Court
from swing import terms

DS, TURN = (-.10, .12), .12


def start(court, n):
    global C, S
    C = Court(court); S = [C.ready(100 + s) for s in range(n)]


def one(a):
    p, ds, turn, s = a
    C.load(S[s]); r = C.throw(dict(p, stretch=p["stretch"] + ds), turn)
    return r["x"], r["y"], r["short"], r["up"], r["steep"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for k in ("court", "throw", "out"): ap.add_argument("--" + k, required=True)
    a = ap.parse_args(); p = json.load(open(a.throw)); r = np.random.default_rng(5)
    with Pool(4, start, (a.court, 16)) as pool:
        still = np.array(pool.map(one, [(p, 0., 0., s) for s in range(16)]))
        T = [(p, float(r.uniform(*DS)), float(r.uniform(-TURN, TURN)), i % 16) for i in range(160)]
        L = np.array(pool.map(one, T))
    print("the same throw 16 times: at", still[:, :2].mean(0).round(3), "scatter", still[:, :2].std(0).round(3), "steepness", np.degrees(still[:, 4].mean()).round(), "deg, up", still[:, 3].min().round(3))
    ok = L[:, 2] == 0
    U = np.array([terms(t[1], t[2]) for t in T])
    B, *_ = np.linalg.lstsq(U[ok], L[ok, :2], rcond=None)
    res = L[ok, :2] - U[ok] @ B
    print("chart from", ok.sum(), "throws, left over", res.std(0).round(3), "max", np.abs(res).max(0).round(3)); print(B.T.round(2))
    p.update(ring=RING_Z, chart=dict(x=B[:, 0].round(4).tolist(), y=B[:, 1].round(4).tolist(), ds=DS, turn=TURN))
    json.dump(p, open(a.out, "w"))
