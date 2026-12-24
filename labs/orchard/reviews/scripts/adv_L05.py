"""Does G survive a baseline that pushes further, and can a gentler or safer G meet the clean guard? Usage: python3 -I -B adv_L05.py KIT variants|power"""
import os, statistics as S, sys
from multiprocessing import Pool
K, MODE = sys.argv[1:3]
sys.path[:0] = [K, K + "/public", K + "/studies", os.path.dirname(os.path.abspath(__file__))]
import L05
from common import seed, show
R = [L05.RIGID, L05.SOFT, L05.WRONG]

class Alive(L05.Learner):   # counts a miss only after touch has been felt in this session
    felt = False
    def learn(self, log):
        keep = self.p; self.p = dict(keep, censor=keep["censor"] and self.felt)
        x = super().learn(log); self.p = keep; self.felt = self.felt or x is not None
        return x
class Twice(L05.Learner):   # counts a miss only when the push before it was a miss too
    last = False
    def learn(self, log):
        keep = self.p; self.p = dict(keep, censor=keep["censor"] and self.last)
        x = super().learn(log); self.p = keep; self.last = x is None
        return x
G = {"censor": True}
V = {"base": (.03, L05.Learner, {}), "G": (.03, L05.Learner, G), "base 5cm": (.05, L05.Learner, {}), "base 7cm": (.07, L05.Learner, {}), "G 7cm": (.07, L05.Learner, G),
     "base 7cm clip20": (.07, L05.Learner, {"clip": .02}), "F 7cm": (.07, L05.Learner, {"onset": True}),
     "G half step": (.03, L05.Learner, dict(G, reach=.5)), "G quarter": (.03, L05.Learner, dict(G, reach=.25)), "G alive": (.03, Alive, G), "G twice": (.03, Twice, G),
     "G+F": (.03, L05.Learner, dict(G, onset=True))}
def job(a):
    name, g, s = a; L05.OVER, cls, kw = V[name]
    m = L05.trial(lambda: cls(**kw), g, s); q = m["metrics"]
    return name, g, m["score"], q["clean_ok"] / 128, q["biased_ok"] / 128, q["wrong_labels"] / max(1, q["labels"]), q["too_deep"] / 256
if __name__ == "__main__":
    arms, n = (["base", "G"], 120) if MODE == "power" else (list(V), 30)
    with Pool(int(os.environ.get("N", 4))) as p: res = p.map(job, [(a, g, seed("L05", MODE, g, i)) for a in arms for g in R for i in range(n)], 1)
    d = {}
    for a, g, *v in res: d.setdefault(a, {}).setdefault(g, []).append(v)
    for a in arms: print(f"{a:16}", " | ".join("score %.3f clean %.3f biased %.3f wrong %.2f deep %.3f" % tuple(S.fmean(x[c] for x in d[a][g]) for c in range(5)) for g in R))
    lim = (("clean", 1, -.02, 1), ("wrong", 3, .05, -1), ("deep", 4, .01, -1))
    for ref in (["base"] if MODE == "power" else ["base", "base 5cm", "base 7cm"]):
        print("\nminus", ref)
        for a in arms:
            if a == ref: continue
            q = {g: [[x - y for x, y in zip(u, v)] for u, v in zip(d[a][g], d[ref][g])] for g in R}
            bad = [f"{nm} {g} {S.fmean(z[c] for z in q[g]):+.3f}" for g in R for nm, c, l, sg in lim if sg * (S.fmean(z[c] for z in q[g]) - l) < 0]
            print(f"{a:16}", " | ".join(show([z[0] for z in q[g]]) for g in R), f"| mean {S.fmean(z[0] for g in R for z in q[g]):+.3f} | guards broken: {bad}")
    if MODE == "power":
        import random; r = random.Random(1); q = {g: [[x - y for x, y in zip(u, v)] for u, v in zip(d["G"][g], d["base"][g])] for g in R}
        for g in R: print("clean change", g, show([z[1] for z in q[g]]))
        ok = sum(all(sg * (S.fmean(z[c] for z in sel) - l) >= 0 for g in R for sel in [r.choices(q[g], k=12)] for _, c, l, sg in lim) for _ in range(4000))
        print("P(G meets every guard in 12 blocks per regime) =", ok / 4000)
