"""Hand-written starting swings under the referee's rules: what the search began from.

    ~/tv/bin/python baseline.py --mark -1.6 --seeds 1000:1010 --out results/baseline.json
"""
import argparse
import json
import math
from multiprocessing import Pool

import numpy as np

from search import RELEASE, STYLES
from swing import N, SECTOR, Thrower, split

SWINGS = {"ball underarm": ("ball", "under", -1), "ball overhand": ("ball", "over", -1), "ball sidearm": ("ball", "side", -1),
          "javelin overhand": ("javelin", "javelin", -1), "javelin underarm": ("javelin", "sling", 1)}


def throw(a):
    name, mark, seed = a
    kind, style, tip = SWINGS[name]
    T, x = Thrower(kind, tip=tip), np.zeros(N)
    split(x)["up"][:] = STYLES[style]
    split(x)["misc"][6:8] = RELEASE[style][0], mark
    r = T.play(x, seed=seed, end=6, after=2.0); L = r["land"]
    ok = L is not None and not r["fall"] and not r["foul"] and r["overspeed"] <= 1.05 and abs(L[1]) <= SECTOR * L[0]
    ok = ok and (kind == "ball" or (r["axis"][2] < 0 and r["attack"] < math.pi / 2))
    return name, dict(seed=seed, landed=round(float(L[0]), 2) if L is not None else None, fall=bool(r["fall"]), foul=bool(r["foul"]),
                      overspeed=round(float(r["overspeed"]), 2), metres=round(float(L[0]), 2) if ok else 0.0)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mark", type=float, default=-1.6); p.add_argument("--seeds", default="0:4"); p.add_argument("--out")
    a = p.parse_args(); lo, hi = map(int, a.seeds.split(":")); res = {}
    with Pool(2) as pool:
        for name, r in pool.imap(throw, [(n, a.mark, s) for n in SWINGS for s in range(lo, hi)]): res.setdefault(name, []).append(r)
    for n, r in res.items():
        print(n, "mean", round(np.mean([t["metres"] for t in r]), 2), "best", max(t["metres"] for t in r), "valid", sum(t["metres"] > 0 for t in r), "/", len(r))
    if a.out: open(a.out, "w").write(json.dumps(dict(mark=a.mark, seeds=a.seeds, swings=res), indent=1) + "\n")
