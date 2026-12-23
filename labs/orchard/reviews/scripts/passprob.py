"""Chance that a fresh 36-block confirmation meets the lab's own mark, if discovery blocks are typical. Resamples blocks.
usage: passprob.py L02.json L07.json"""
import json, sys, random, statistics as st
rng = random.Random(5)
def load(p, arm):
    g = {}
    for r in json.load(open(p))["rows"]:
        a, reg, _ = r["id"].split("/")
        if a == arm: g.setdefault(reg, []).append(r)
    return list(g.values())
def d(rs, k=None, n=1): return st.mean((r["candidate"]["metrics"][k] - r["base"]["metrics"][k]) / n if k else r["candidate"]["score"] - r["base"]["score"] for r in rs)
def lower(groups, n=300):
    q = [[r["candidate"]["score"] - r["base"]["score"] for r in g] for g in groups]
    return sorted(st.mean(st.mean(rng.choices(x, k=len(x))) for x in q) for _ in range(n))[int(.025 * n)]
def l02(g): return dict(mean=st.mean(map(d, g)) >= .05, ci=lower(g) > 0, regime=all(d(x) > 0 for x in g), time=all(d(x, "approach_s") <= .25 for x in g), path=all(d(x, "path_ratio") <= .03 for x in g), rej=all(d(x, "rejected", 48) <= .02 for x in g), gate=all(d(x, "gate_p90_mm") <= 0 for x in g))
def l07(g): return dict(mean=st.mean(map(d, g)) >= .010, ci=lower(g) > 0, regime=all(d(x) >= 0 for x in g), failures=all(d(x, "failures", 360) <= 0 for x in g), repeat=all(d(x, "repeat_hits", 360) <= 0 for x in g), paral=all(d(x, "paralysed", 360) <= .005 for x in g), detour=all(d(x, "false_detour", 360) <= .25 for x in g))
for name, p, f, arm in (("L02", sys.argv[1], l02, "C"), ("L07", sys.argv[2], l07, "C")):
    G = load(p, arm); print(name, arm, "discovery itself:", f(G)); R = [f([rng.choices(x, k=12) for x in G]) for _ in range(1500)]
    print("   P(all met)", round(st.mean(all(r.values()) for r in R), 3), {k: round(st.mean(r[k] for r in R), 3) for k in R[0]})
