"""Reviewer test for L02. usage: python3 -I -B adv_L02.py KIT. Scratch seeds; gain over base by condition."""
import sys, math, statistics as st, random
K = sys.argv[1]; sys.path[:0] = [K + "/studies", K + "/public"]
import L02 as L
from multiprocessing import Pool
SEEDS = [31337001 + i for i in range(4)]
W0, B0, lat0, G0, S0 = L.World, L.Belief, L.lateral, L.GATE, L.STALE
class Corr(W0):  # half the frame-noise variance is common to a 20-tick window
    def __init__(self, *a):
        super().__init__(*a); n = self.noise; q = math.sqrt(.5)
        self.noise = [[q * x + q * y for x, y in zip(n[t], n[(t // 20) * 20 - 1 if t >= 20 else 0])] for t in range(len(n))]
class TipBias(W0):  # detector marks a point 6 mm off the real fingertip, constant per reach, unknown to the filter
    def __init__(self, regime, seed, index, knobs):
        super().__init__(regime, seed, index, knobs); r = random.Random(f"{seed}/{index}/tip")
        v = L.unit([r.gauss(0, 1) for _ in range(3)]); self.bias = [.006 * x for x in v]
    def photograph(self, tick, q):
        out = super().photograph(tick, q); tq = [x + d for x, d in zip(q, self.joint)]; tip = self.arm.fk(tq)[0]
        if out[1]:
            a, b = (self.arm.project(p, self.rot, self.shift) for p in (tip, tuple(x + y for x, y in zip(tip, self.bias))))
            out[1] = tuple(o + y - x for o, x, y in zip(out[1], a, b))
        return out
def scaled(f):
    def mk(arm, k): return B0(arm, dict(k, **{x: k[x] * f for x in ("cam_rot", "cam_pos", "joint", "drift", "sway", "px", "depth")}) if f == 0 else dict(k, cam_rot=k["cam_rot"] * f, cam_pos=k["cam_pos"] * f, joint=k["joint"] * f, drift=k["drift"] * f, sway=k["sway"] * f))
    return mk
h = {k: L.KNOBS[k] / 2 for k in ("drift", "sway", "cam_rot", "cam_pos", "joint")}
CO = {"nominal": {}, "estimate 0.12 s old (was 0.4)": dict(stale=6), "estimate fresh, 0 s": dict(stale=0),
  "endpoint only": dict(gate=None), "drift and body error halved": dict(k=h), "same, estimate 0.12 s old": dict(k=h, stale=6),
  "frame noise half shared": dict(world=Corr), "6 mm fingertip bias": dict(world=TipBias),
  "filter believes errors x0.5": dict(bel=scaled(.5)), "filter believes errors x2": dict(bel=scaled(2))}
def f(a):
    c, r, m, s = a; o = CO[c]
    L.STALE = o.get("stale", S0); L.World = o.get("world", W0); L.Belief = o.get("bel", B0)
    e = "gate" in o; L.GATE = 1.0 if e else G0; L.lateral = (lambda *_: 0.0) if e else lat0
    if e and m == "G": return a, 0.0, 0
    x = L.evaluate(m, r, s, 48, o.get("k")); return a, x["score"], x["metrics"]["successes"]
if __name__ == "__main__":
    A = ("base", "B", "C", "G"); J = [(c, r, m, s) for c in CO for r in L.REGIMES for m in A for s in SEEDS]
    with Pool(3) as p: D = {x[0]: x[1] for x in p.imap_unordered(f, J, 1)}
    for c in CO:
        print(f"{c:32} base {st.mean(D[c, r, 'base', s] for r in L.REGIMES for s in SEEDS):.3f}", *(f"{m} {st.mean(D[c,r,m,s]-D[c,r,'base',s] for r in L.REGIMES for s in SEEDS):+.3f} {[round(st.mean(D[c,r,m,s]-D[c,r,'base',s] for s in SEEDS),2) for r in L.REGIMES]}" for m in A[1:] if not (c == "endpoint only" and m == "G")), flush=True)
