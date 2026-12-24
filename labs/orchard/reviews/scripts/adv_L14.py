"""Reviewer test for L14: could it have seen an effect of +0.03? usage: adv_L14.py KIT DISCOVERY.json OUT.json BLOCKS WORKERS"""
import sys, json, random, statistics as st, importlib.util
K, DISC, OUT, N, W = sys.argv[1:6]
spec = importlib.util.spec_from_file_location("L14", K + "/studies/L14.py"); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
from concurrent.futures import ProcessPoolExecutor
REG = ("stable world", "late sensor addition", "new goal after practice"); rng = random.Random(9)
def job(a):
    r, s = a; return r, s, {m: L.evaluate(m, r, s)["score"] for m in ("base", "A", "C", "D")}
def ci(g, n=2000):
    b = sorted(st.mean(st.mean(rng.choices(x, k=len(x))) for x in g) for _ in range(n)); return st.mean(map(st.mean, g)), b[int(.025 * n)], b[int(.975 * n)]
def mark(g):  # score parts of the lab's 'worth freezing' rule
    m, lo, _ = ci(g, 200); return m >= .03 and lo > 0 and min(map(st.mean, g)) >= -.02
def power(res, label):
    print(label)
    for e in (0, .02, .03, .04, .05, .06, .08): 
        R = [mark([[x + e for x in rng.choices(q, k=12)] for q in res]) for _ in range(500)]; print(f"   true effect {e:+.2f}: meets the mark {st.mean(R):.2f}")
fmt = lambda t: f"{t[0]:+.4f} [{t[1]:+.4f},{t[2]:+.4f}]"
if __name__ == "__main__":
    D = {}
    for x in json.load(open(DISC))["rows"]:
        a, r, i = x["id"].split("/"); D.setdefault(a, {}).setdefault(r, []).append(x["candidate"]["score"] - x["base"]["score"])
    print("## discovery"); [print("  ", a, fmt(ci([D[a][r] for r in REG])), "block SD", round(st.mean(st.stdev(D[a][r]) for r in REG), 3)) for a in "ACD"]
    print("   A, C, D pooled per block", fmt(ci([[st.mean(v) for v in zip(*(D[a][r] for a in "ACD"))] for r in REG])))
    power([[v - st.mean(D["A"][r]) for v in D["A"][r]] for r in REG], "## power, arm A residuals from discovery, 12 blocks per regime")
    with ProcessPoolExecutor(int(W)) as p: T = list(p.map(job, [(r, 7700000 + i) for i in range(int(N)) for r in REG]))
    json.dump(T, open(OUT, "w"))
    print(f"## {N} fresh scratch blocks per regime")
    for a in "ACD":
        g = [[t[2][a] - t[2]["base"] for t in T if t[0] == r] for r in REG]; print("  ", a, fmt(ci(g)), [round(st.mean(q), 3) for q in g])
    print("   A, C, D pooled per block", fmt(ci([[st.mean(t[2][a] for a in "ACD") - t[2]["base"] for t in T if t[0] == r] for r in REG])))
