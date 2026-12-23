"""Reviewer test for L07. usage: python3 -I -B adv_L07.py KIT
Does C's gain survive when (a) objects are not placed on the baseline's own tie-broken route, (b) objects lie anywhere,
(c) no equal-length route exists; and against baselines that use FAILURES as well as C uses saves?"""
import sys, random, math, statistics as st
K = sys.argv[1]; sys.path[:0] = [K + "/public", K + "/studies"]
import L07 as L
from multiprocessing import Pool
SEEDS = range(910000, 910014)

def npaths(nav, s, g):
    """shortest-route count and set of cells on any shortest route"""
    from collections import deque
    def bfs(a):
        d = {a: 0}; q = deque([a])
        while q:
            c = q.popleft()
            for b, _ in nav[c]:
                if b not in d: d[b] = d[c] + 1; q.append(b)
        return d
    ds, dg = bfs(s), bfs(g); n = {s: 1}
    for c in sorted(ds, key=ds.get):
        if c != s: n[c] = sum(n[b] for b, _ in nav[c] if ds[b] == ds[c] - 1)
    return n[g], {c for c in ds if ds[c] + dg[c] == ds[g]}

def remake(w, variant, r):
    if variant == "as delivered": return True
    if variant.startswith("unique"):
        free = [c for c in range(L.N) if w.nav[c]]
        beside = [c for c in free if len(w.nav[c]) < 4 and any(0 <= c + d < L.N and not w.nav[c + d] for d in (1, -1, L.W, -L.W))]
        for _ in range(400):
            S = r.sample(beside, 5)
            ok = {a: [b for b in S if b != a and npaths(w.nav, a, b)[0] == 1 and len(npaths(w.nav, a, b)[1]) >= 4] for a in S}
            if all(len(v) >= 1 for v in ok.values()): break
        else: return False
        at, w.trips = S[0], []
        for _ in range(L.TRIPS):
            to = r.choice(ok[at]); w.trips.append((at, to)); at = to
    stations = {c for t in w.trips for c in t}
    if variant == "random free cells": cells = sorted(set(c for c in range(L.N) if w.nav[c]) - stations)
    else: cells = sorted(set().union(*(npaths(w.nav, a, b)[1] for a, b in w.trips)) - stations)
    if not cells: return False
    th = []
    for p, rad, hard, gone in w.things:
        x, y = L.xy(r.choice(cells)); th.append(((x + r.uniform(-.25, .25), y + r.uniform(-.25, .25)), rad, hard, gone))
    w.things = th
    return True

class FailTie(L.Policy):
    """Ignores saves. After a failure keeps a permanent tiny nudge, enough only to break ties."""
    def extra(self, pen):
        for c, _ in self.fails: L.add(pen, c, .01)
class RandTie(L.Policy):
    def setup(self): self.rng = random.Random(11)
    def new_trip(self, t):
        super().new_trip(t); self.j = [self.rng.uniform(0, .01) for _ in range(L.N)]
    def extra(self, pen):
        for c, v in enumerate(self.j): L.add(pen, c, v)
class Placebo(L.SoftRisk):
    def saved(self, cell, point, *a):
        self.rng = getattr(self, "rng", None) or random.Random(7)
        c = self.rng.choice([c for c in range(L.N) if self.nav[c]]); super().saved(c, L.xy(c), *a)
ARMS = {m: L.ARMS[m] for m in ("base", "B", "C", "F", "H")}
ARMS.update({"C placebo": (Placebo, L.ARMS["C"][1]), "C tie-only": (L.SoftRisk, dict(w=.01, sigma=.2)), "base+fail tie": (FailTie, {}), "base random tie": (RandTie, {})})
VAR = ("as delivered", "tie-neutral placement", "random free cells", "unique shortest routes")
def job(a):
    v, rg, s = a; ws = []; i = 0
    while len(ws) < 12:
        w = L.World(rg, random.Random(f"{s}/{rg}/{i}"), dict(L.PHYS))
        if remake(w, v, random.Random(f"{s}/{rg}/{i}/x")): ws.append(w)
        i += 1
    out = {}
    for m, (cls, k) in ARMS.items():
        x = L.run(ws, lambda nav: cls(nav, **k)); out[m] = (x["score"], x["metrics"]["failures"] / 360, x["metrics"]["repeat_hits"] / 360, x["metrics"]["false_detour"]/360)
    ties = st.mean(npaths(w.nav, a, b)[0] > 1 for w in ws for a, b in w.trips)
    return v, rg, s, out, ties
if __name__ == "__main__":
    J = [(v, r, s) for v in VAR for r in L.REGIMES for s in SEEDS]
    with Pool(3) as p: R = p.map(job, J, 1)
    rng = random.Random(1)
    for v in VAR:
        print("##", v, "| share of trips with an equal-length alternative", round(st.mean(x[4] for x in R if x[0] == v), 2))
        for m in ARMS:
            if m == "base": print("  base score", *(round(st.mean(x[3]["base"][0] for x in R if x[:2] == (v, r)), 3) for r in L.REGIMES)); continue
            d = [[x[3][m][0] - x[3]["base"][0] for x in R if x[:2] == (v, r)] for r in L.REGIMES]
            b = sorted(st.mean(st.mean(rng.choices(q, k=len(q))) for q in d) for _ in range(2000))
            g = [[st.mean(x[3][m][i] - x[3]["base"][i] for x in R if x[:2] == (v, r)) for r in L.REGIMES] for i in (1, 2, 3)]
            print(f"  {m:16}", *(f"{st.mean(q):+.4f}" for q in d), f"mean {st.mean(map(st.mean, d)):+.4f} [{b[50]:+.4f},{b[1949]:+.4f}]", "fail/repeat/detour diff", *("/".join(f"{z:+.3f}" for z in q) for q in g))
