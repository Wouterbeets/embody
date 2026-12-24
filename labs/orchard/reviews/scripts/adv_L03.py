"""Is G's gain a better clock, or a baseline that learns camera bias badly? Usage: python3 -I -B adv_L03.py KIT tune|test|power"""
import inspect, os, statistics as S, sys, textwrap
from multiprocessing import Pool
K, MODE = sys.argv[1:3]
sys.path[:0] = [K, K + "/public", K + "/studies", os.path.dirname(os.path.abspath(__file__))]
import L03
from common import seed, show
R = ["fixed delay", "jitter and dropouts", "drifting clock"]
# same estimator, with the bias-learning lines replaced by a hook
src = textwrap.dedent(inspect.getsource(L03.Policy.hear))
old = '''            if math.hypot(*e) < eye.BodyView.GATE:
                rate = 0.35 if now < START else 0.15
                self.steady = [s + rate * x for s, x in zip(self.steady, e)]
'''
old = "".join(x[4:] for x in old.splitlines(True))
assert old in src
ns = {}
exec(src.replace(old, "        self.bias_step(e, t, now)\n"), L03.__dict__, ns)

class Hook(L03.Policy):
    hear = ns["hear"]
    def moved(self, now):
        px = [self.hist[i]["px"] for i in self.window(now)]
        return max(abs(a[k] - px[-1][k]) for a in px for k in (0, 1)) if px else 0.0

class Slow(Hook):          # the lab's rival, with its threshold tuned
    def bias_step(self, e, t, now):
        if self.moved(now) <= self.arg and L03.math.hypot(*e) < L03.eye.BodyView.GATE:
            r = 0.35 if now < L03.START else 0.15
            self.steady = [s + r * x for s, x in zip(self.steady, e)]

class Kalman(Hook):        # knows its clock is off by about `arg` s, so distrusts the palm in proportion to hand speed
    P = None
    def bias_step(self, e, t, now):
        if L03.math.hypot(*e) >= L03.eye.BodyView.GATE: return
        self.P = self.P or [25.0, 25.0]
        n = len(self.hist) - 1; i = min(n, int(t / L03.DT + .5)); a, b = max(0, i - 2), min(n, i + 2)
        for k in (0, 1):
            v = (self.hist[b]["px"][k] - self.hist[a]["px"][k]) / max(L03.DT, (b - a) * L03.DT)
            g = self.P[k] / (self.P[k] + self.WIDTH ** 2 + (v * self.arg) ** 2)
            self.steady[k] += g * e[k]; self.P[k] *= 1 - g

class Known(Hook):         # ceiling: true bias handed over
    def bias_step(self, e, t, now): pass

SPEC = {"base": (L03.Policy, "base", 0), "G": (L03.Policy, "G", 0), "E": (L03.Policy, "E", 0), "perfect": (L03.Policy, "base", 0),
        "base+known bias": (Known, "base", 0), "G+known bias": (Known, "G", 0)}
for x in (1.5, 3, 6, 12): SPEC[f"slow {x}"] = (Slow, "base", x)
for x in (0, .01, .02, .04): SPEC[f"kalman {x}"] = (Kalman, "base", x)
for x in (0, .005, .01, .02): SPEC[f"G+kalman {x}"] = (Kalman, "G", x)

def job(a):
    arm, g, s = a
    cls, m, arg = SPEC[arm]
    root = L03.random.Random(s); out = []
    for es in [root.getrandbits(48) for _ in range(L03.EPISODES)]:
        w = L03.World(g, es, L03.KNOBS); p = cls(m, w.map); p.arg = arg
        if cls is Known: p.steady = list(w.bias)
        out.append(L03.episode(p, w, arm == "perfect"))
    n = 4 * len(out)
    return arm, g, s, sum(x["good"] for x in out) / n, sum(x["wrong"] for x in out) / n, 1 - sum(x["closed"] for x in out) / n

if __name__ == "__main__":
    arms, n = {"tune": ([a for a in SPEC if " " in a and "known" not in a], 8), "power": (["base", "G"], 100),
               "test": (["base", "G", "perfect", "slow 6"] + sys.argv[3:] + ["base+known bias", "G+known bias"], 40)}[MODE]
    with Pool(int(os.environ.get("N", 4))) as p: res = p.map(job, [(a, g, seed("L03", MODE, g, i)) for a in arms for g in R for i in range(n)], 1)
    d = {}
    for a, g, s, *v in res: d.setdefault(a, {}).setdefault(g, []).append(v)
    for a in arms: print(f"{a:18}", " ".join(f"{S.mean(x[0] for x in d[a][g]):.3f}" for g in R), f"| mean {S.mean(x[0] for g in R for x in d[a][g]):.4f}")
    if MODE == "tune": sys.exit()
    refs = ["base"] + ([sys.argv[3]] if MODE == "test" else [])
    for r in refs:
        print("\nminus", r)
        for a in arms:
            if a != r:
                q = {g: [x[0] - y[0] for x, y in zip(d[a][g], d[r][g])] for g in R}
                print(f"{a:18}", " | ".join(show(q[g]) for g in R), "| mean", f"{S.mean(S.mean(v) for v in q.values()):+.3f}")
    if MODE == "test" and len(sys.argv) > 4:
        q = {g: [x[0] - y[0] for x, y in zip(d[sys.argv[4]][g], d[sys.argv[3]][g])] for g in R}
        print("\n", sys.argv[4], "minus", sys.argv[3], " | ".join(show(v) for v in q.values()))
    if MODE == "power":
        import random; r = random.Random(1); ok = 0
        for _ in range(4000):
            m = []; good = True
            for g in R:
                ix = r.choices(range(n), k=12)
                z = [S.fmean(d["G"][g][i][c] - d["base"][g][i][c] for i in ix) for c in range(3)]
                m.append(z[0]); good &= z[0] >= -.02 and z[1] <= .01 and z[2] <= .02
            ok += good and S.fmean(m) >= .03 and m[1] >= .02
        print("P(pass 12-block confirmation) =", ok / 4000)
