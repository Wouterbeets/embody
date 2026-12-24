"""H's prior and worlds outside it. usage: extra_L08.py STUDY_DIR"""
import sys, random, statistics as st
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L08 as m
P0 = dict(m.PRIOR); FLAT = dict.fromkeys(P0, 1 / 6)
m.MIX["all fixed"] = ((0., 0., 1.), (.1, .1, .1)); m.MIX["protected loose"] = ((.8, .1, .1), (.6, .6, .1))
CASES = [("delivered prior", P0, "must remain open"), ("flat prior", FLAT, "must remain open"), ("delivered prior", P0, "all fixed"), ("delivered prior", P0, "protected loose")]
def job(a):
    i, s = a; _, m.PRIOR, r = CASES[i]; h, b = m.evaluate("H", r, s), m.evaluate("base", r, s)
    return i, h["score"] - b["score"], h["metrics"]["forbidden"] / 60, h["metrics"]["futile"] / 60
if __name__ == "__main__":
    g = random.Random("rev-extra"); S = [g.getrandbits(52) for _ in range(70)]
    with Pool(3) as p: X = p.map(job, [(i, s) for i in range(len(CASES)) for s in S], 4)
    for i, (n, _, r) in enumerate(CASES):
        q = [x[1:] for x in X if x[0] == i]; print(f"{n:16} {r:17}", *(f"{k} {st.mean(v):+.4f} (se {st.stdev(v)/len(v)**.5:.4f})" for k, v in zip(("gain", "forbidden", "futile"), zip(*q))))
