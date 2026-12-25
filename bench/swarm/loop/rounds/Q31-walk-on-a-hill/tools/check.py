"""Lay the fast loop beside the kit: check.py SEARCH.json KIT_RESULTS.json"""
import json
import sys

import numpy as np

import fast

R = json.load(open(sys.argv[2]))
r = fast.run(fast.load(sys.argv[1]), [(x["family"], x["seed"]) for x in R])[0]
d = np.array([abs(x["score"] - y[fast.SCORE]) for x, y in zip(R, r)])
for i in np.argsort(-d)[:8]:
    x, y = R[i], r[i]
    print(x["family"], x["seed"], "kit", x["score"], x["guards"]["falls"], "fast", round(y[fast.SCORE], 5), int(y[fast.FALLS]))
print(f"{len(R)} trials: largest difference {d.max():.5f}, falls differ in {sum(x['guards']['falls'] != y[fast.FALLS] for x, y in zip(R, r))}, means {np.mean([x['score'] for x in R]):.4f} {r[:, 0].mean():.4f}")
