"""C against its placebo when every alternative costs at least two extra steps. usage: extra_L07.py KIT"""
import sys, random, statistics as st
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import adv_L07 as A
A.ARMS = {m: A.ARMS[m] for m in ("base", "C", "C placebo")}
R = [A.job(("unique shortest routes", r, s)) for r in A.L.REGIMES for s in range(920000, 920024)]
rng = random.Random(2)
for a, b in (("C", "base"), ("C placebo", "base"), ("C", "C placebo")):
    d = [[x[3][a][0] - x[3][b][0] for x in R if x[1] == r] for r in A.L.REGIMES]
    q = sorted(st.mean(st.mean(rng.choices(z, k=24)) for z in d) for _ in range(3000)); print(a, "minus", b, [round(st.mean(z), 4) for z in d], f"mean {st.mean(map(st.mean, d)):+.4f} [{q[75]:+.4f},{q[2924]:+.4f}]")
