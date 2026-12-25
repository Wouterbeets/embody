"""The candidate's kit trials beside the champion on the same ones: compare.py KIT_RESULTS.json CHAMPION.json OUT.json"""
import json
import sys

import numpy as np

import fast

R = json.load(open(sys.argv[1]))
T = [(x["family"], x["seed"]) for x in R]
kit = np.array([[x["score"], x["guards"]["falls"], x["guards"]["slide"], x["guards"]["effort"]] for x in R])
col = [fast.SCORE, fast.FALLS, fast.SLIDE, fast.EFFORT]
old = fast.run(fast.load(sys.argv[2]), T)[0]
d = kit[:, 0] - old[:, 0]
print("champion ", fast.table(old, T))
s = np.array([fast.floor(t[1])[0].slope for t in T])
print("score by slope, champion then candidate:", *(f"{n} deg ({k.sum()}) {old[k, 0].mean():.3f} {kit[k, 0].mean():.3f}," for n, k in (("below 1", s < 1), ("1 to 4", (s >= 1) & (s <= 4)), ("above 4", s > 4))))
print(f"kit candidate score, falls, slide, effort {kit.mean(0).round(4)}; champion {old[:, col].mean(0).round(4)}")
print(f"gain {d.mean():.3f} ± {d.std(ddof=1) / len(d) ** .5:.3f}, better in {(d > 0).sum()} of {len(d)}")
json.dump([dict(family=f, seed=s, score=round(x[0], 5), falls=x[3], slide=round(x[fast.SLIDE], 4), effort=round(x[fast.EFFORT], 4)) for (f, s), x in zip(T, old)], open(sys.argv[3], "w"))
