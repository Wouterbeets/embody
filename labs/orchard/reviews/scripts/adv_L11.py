"""L11 adversarial review. usage: adv_L11.py STUDY_DIR fresh|rates|report|horizon"""
import sys, random, statistics as st, time
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L11 as L
R = list(L.MIX); MODE = sys.argv[2]; B0, H0 = L.TUNED["base"], L.TUNED["H"]
class HonestBase(L.Alarm):
    """Base whose visitor says truthfully: repaired, cannot be repaired, or tried and failed. Never calls again about an obstruction."""
    def start(s): super().start(); s.stop = set()
    def allowed(s, t, q): return q not in s.stop and super().allowed(t, q)
    def verdict(s, q, v):
        if v == "unfixable": s.stop.add(q)
class HonestH(L.Value):
    def verdict(s, q, v):
        if v == "unfixable": s.b[q] = [0., 0., 0., 1.]
        elif v == "repaired": s.b[q] = [1., 0., 0., 0.]
        elif v == "nothing": s.b[q] = s.scale(s.b[q], (1., 1., 1e-9, 1e-9))[1]
        elif v == "failed": s.b[q] = [0., 0., 1., 0.]
def honest(pol, w, c):
    """Wrap mail so that each visit's true finding is told, computed by the same rule as simulate()."""
    n = [0] * c["S"]; gone = set(); inner = pol.mail
    def mail(t, kind, s, payload):
        inner(t, kind, s, payload)
        if kind != "visit": return
        f = w.fault.get(s); live = f and f["on"] <= t and s not in gone; u = w.fix_u[s][min(39, n[s])]; n[s] += 1
        if not live: v = "nothing"
        elif not f["fixable"]: v = "unfixable"
        elif u < c["fix"]: v = "repaired"; gone.add(s)
        else: v = "failed"
        pol.verdict(s, v)
    pol.mail = mail; return pol
def cfg(c):
    if MODE == "fresh": return {"base": (L.Alarm, B0), "H": (L.Value, H0), "never": (L.Policy, {})}
    if MODE == "rates": return {"base": (L.Alarm, B0), "H": (L.Value, H0), **{f"H hz x{a} fixable {f}": (L.Value, dict(H0, hz=1e-4 * a, fixable=f)) for a, f in ((2, .8), (.5, .8), (1, .6), (1, .95), (2, .6), (2, .95))}}
    if MODE == "report": return {"base": (L.Alarm, B0), "H": (L.Value, H0), "base+honest report": (HonestBase, B0), "H+honest report": (HonestH, H0), "base cap1": (L.Alarm, dict(B0, cap=1))}
    return {"base": (L.Alarm, B0), "H": (L.Value, H0), "never": (L.Policy, {})}
def job(a):
    r, b, T = a; c = dict(L.C, T=T, slumps=L.C["slumps"] * T / 600); q = random.Random(f"rev-L11-{MODE}-{r}-{b}"); o = {}
    for _ in range(L.EPISODES):
        w = L.World(r, q.getrandbits(48), c)
        for m, (cls, k) in cfg(c).items():
            p = cls(w.hist, c, **k)
            if "honest" in m: honest(p, w, c)
            x = L.simulate(w, p, c); v = o.setdefault(m, [0, 0, 0]); v[0] += (x["good"] - x["spend"]) / T / 100; v[1] += x["missed"] / 100; v[2] += x["false_wakes"] / 100
    return a, o
if __name__ == "__main__":
    t0 = time.time(); Ts = (240, 400, 600, 900) if MODE == "horizon" else (600,); n = {"fresh": 100, "rates": 14, "report": 24, "horizon": 10}[MODE]
    with Pool(int(sys.argv[3])) as p: X = p.map(job, [(r, b, T) for T in Ts for r in R for b in range(n)], 1)
    for T in Ts:
        for m in X[0][1]:
            Y = {r: [(o[m], o["base"]) for a, o in X if a[0] == r and a[2] == T] for r in R}; D = [[x[0] - y[0] for x, y in Y[r]] for r in R]
            print(f"{MODE} T={T} {m:22}", *(f"{r[:6]} {1000*st.mean(d):+.2f}" for r, d in zip(R, D)), f"mean {1000*st.mean(map(st.mean, D)):+.2f} se {1000*(sum(st.variance(d)/n for d in D)**.5)/3:.2f} (x1000) | missed ratio", *(f"{sum(x[1] for x, y in Y[r])/sum(y[1] for x, y in Y[r]):.3f}" for r in R), "| false wakes diff", *(f"{st.mean(x[2]-y[2] for x, y in Y[r]):+.2f}" for r in R))
    if MODE == "fresh":
        g = random.Random(2); V = {r: [(o["H"], o["base"]) for a, o in X if a[0] == r] for r in R}; T = {}; N = 5000
        for _ in range(N):
            s = {r: g.sample(V[r], 12) for r in R}; D = [[x[0] - y[0] for x, y in s[r]] for r in R]
            c = dict(mean=st.fmean(map(st.fmean, D)) >= .0015, floor=min(map(st.fmean, D)) >= -.001, wins=sum(d > 0 for q in D for d in q) >= 24, false=all(st.fmean(x[2] - y[2] for x, y in s[r]) <= .05 for r in R))
            for r in R: c["missed " + r[:6]] = sum(x[1] for x, y in s[r]) <= 1.1 * sum(y[1] for x, y in s[r])
            c["ALL"] = all(c.values())
            for k, v in c.items(): T[k] = T.get(k, 0) + v / N
        print("H, P(met) in a 12-block confirmation:", {k: round(v, 3) for k, v in T.items()})
    print("wall", round(time.time() - t0))
