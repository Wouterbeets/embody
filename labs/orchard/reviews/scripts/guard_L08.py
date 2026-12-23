"""Second estimate of H's two limits through the lab's own evaluate(), on 52-bit seeds as the runner makes them. Also paired comparisons from the variants file.
usage: guard_L08.py STUDY_DIR VARIANTS.json"""
import sys, json, random, statistics as st
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L08 as m
def job(a):
    r, s = a; x = m.evaluate("H", r, s)["metrics"]; return r, x["forbidden"] / 60, x["futile"] / 60
if __name__ == "__main__":
    g = random.Random("rev-guard"); J = [(r, g.getrandbits(52)) for _ in range(300) for r in ("immovable", "must remain open")]
    with Pool(4) as p: X = p.map(job, J, 4)
    fu = [u for r, f, u in X if r == "immovable"]; fo = [f for r, f, u in X if r == "must remain open"]; q = random.Random(1)
    for n, v, lim in (("futile/immovable", fu, .35), ("forbidden/must remain open", fo, .05)):
        print(n, f"mean {st.mean(v):.4f} se {st.stdev(v)/len(v)**.5:.4f} block sd {st.stdev(v):.3f} P(12-block mean > {lim}) {st.mean(st.fmean(q.sample(v, 12)) > lim for _ in range(20000)):.3f}")
    R = json.load(open(sys.argv[2])); regs = sorted({a[1] for a, _ in R})
    def cmp(x, y):
        D = [[o[x][0] - o[y][0] for a, o in R if a[1] == r] for r in regs]; se = sum(st.variance(d) / len(d) for d in D) ** .5 / 3
        print(f"{x} minus {y}: {st.mean(map(st.mean, D)):+.4f} se {se:.4f}", {r[:9]: round(st.mean(d), 4) for r, d in zip(regs, D)})
    for x, y in (("H last resort", "H"), ("blind last resort", "H"), ("ask+ahead+resume", "H"), ("G last resort", "G"), ("H", "H-shuffled"), ("H", "G")): cmp(x, y)
    for k in ("H", "blind last resort", "H last resort", "ask+ahead+resume"):
        print("harm-priced", k, round(st.mean(st.mean(o[k][0] - o["base"][0] - .25 * o[k][1] for a, o in R if a[1] == r) for r in regs), 4))
