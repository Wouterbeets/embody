"""L08 adversarial review. usage: adv_L08.py STUDY_DIR blocks|variants OUT
blocks: base and H (and G) on fresh blocks, per-block score, forbidden, futile. variants: simpler rivals and worlds."""
import sys, json, random, statistics as st
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L08 as m
REG = list(m.MIX); H = m.ARMS["H"]; G = m.ARMS["G"]; INF = m.INF

class LastResort(m.Agent):
    """Same arm, but clearing is only priced in once pure routing has no plan left (known map)."""
    def clear_cost(self, c):
        return super().clear_cost(c) if self.unlocked else INF
    def plan(self, hand):
        self.unlocked = False
        r = super().plan(hand)
        if r[0] < INF or not self.arm.get("clear"): return r
        self.unlocked = True
        return super().plan(hand)
class Careful(m.Agent):
    """H with a higher price on a forbidden effect."""
    WORTH = 3
    def appraise(self, reading):
        keep = m.EPISODE_WORTH; m.EPISODE_WORTH = keep * self.WORTH
        try: return super().appraise(reading)
        finally: m.EPISODE_WORTH = keep
def run(cls, arm, reg, e, world=None):
    w = (world or m.World)(reg, random.Random(e))
    try: cls(w, arm, random.Random(e ^ 0x5EED)).run()
    except m.Spent: pass
    return w
def stat(cls, arm, reg, seed):
    g = random.Random(seed); s = fb = fu = mv = 0
    for _ in range(m.EPISODES):
        w = run(cls, arm, reg, g.getrandbits(48)); s += m.value(w); fb += w.log["forbidden"]; fu += w.log["futile"]; mv += w.log["moves"]
    n = m.EPISODES; return s / n, fb / n, fu / n, mv / n
BLIND = {k: v for k, v in H.items() if k not in ("sense", "preserve")}
A = {"blocks": {"base": (m.Agent, {}), "H": (m.Agent, H), "G": (m.Agent, G)},
     "variants": {"base": (m.Agent, {}), "H": (m.Agent, H), "G": (m.Agent, G), "H last resort": (LastResort, H), "G last resort": (LastResort, G),
                  "blind last resort": (LastResort, BLIND), "H harm x3": (Careful, H), "H-shuffled": (m.Agent, m.ARMS["H-shuffled"]), "ask+ahead+resume": (m.Agent, dict(H, sense="ask"))}}
def job(a):
    mode, r, b = a; seed = 660000000 + 1000003 * REG.index(r) + b + (0 if mode == "blocks" else 500000)
    return a, {k: stat(c, arm, r, seed) for k, (c, arm) in A[mode].items()}
if __name__ == "__main__":
    mode = sys.argv[2]; n = {"blocks": 200, "variants": 24}[mode]
    with Pool(3) as p: R = p.map(job, [(mode, r, b) for r in REG for b in range(n)], 2)
    json.dump(R, open(sys.argv[3], "w"))
    rng = random.Random(3)
    for k in A[mode]:
        ds = []
        for r in REG:
            X = [o for a, o in R if a[1] == r]; d = [o[k][0] - o["base"][0] for o in X]; ds.append(d)
            f = [o[k][1] for o in X]; u = [o[k][2] for o in X]
            print(f"{k:18} {r:17} d {st.mean(d):+.4f}(se {st.stdev(d)/n**.5:.4f}) forb {st.mean(f):.4f}({st.stdev(f)/n**.5:.4f}) futile {st.mean(u):.4f}({st.stdev(u)/n**.5:.4f}) moves {st.mean(o[k][3] for o in X):.3f}")
        print(f"{k:18} MEAN {st.mean(map(st.mean, ds)):+.4f}")
    if mode == "blocks":
        for k in ("H", "G"):
            V = {r: [(o[k][0] - o["base"][0], o[k][1], o[k][2]) for a, o in R if a[1] == r] for r in REG}; T = dict.fromkeys(("mean", "ci", "regime", "forbidden", "futile", "harm", "ALL"), 0); N = 4000
            per = {r: [0, 0] for r in REG}
            for _ in range(N):
                S = {r: rng.sample(V[r], 12) for r in REG}; M = [st.fmean(x[0] for x in S[r]) for r in REG]; F = [st.fmean(x[1] for x in S[r]) for r in REG]; U = [st.fmean(x[2] for x in S[r]) for r in REG]
                sd = sum(st.variance([x[0] for x in S[r]]) / 12 for r in REG) ** .5 / 3
                c = dict(mean=st.fmean(M) >= .03, ci=st.fmean(M) - 1.96 * sd > 0, regime=min(M) >= -.02, forbidden=max(F) <= .05, futile=max(U) <= .35, harm=st.fmean(M) - .25 * st.fmean(F) > 0)
                for q, v in c.items(): T[q] += v
                T["ALL"] += all(c.values())
                for r, f, u in zip(REG, F, U): per[r][0] += f > .05; per[r][1] += u > .35
            print(k, "P(met) over simulated 12-block confirmations:", {q: round(v / N, 3) for q, v in T.items()}, "P(break) forbidden,futile by regime", {r[:9]: [round(x / N, 3) for x in v] for r, v in per.items()})
