"""Reviewer test for L09. usage: python3 -I -B adv_L09.py KIT DISCOVERY.json TUNE.json"""
import sys, json, random, hashlib, statistics as st
K, DISC, TUNE = sys.argv[1:4]; sys.path[:0] = [K, K + "/public", K + "/studies"]
import L09 as L
R = list(L.REGIMES); rng = random.Random(3)
rows = json.load(open(DISC))["rows"]
def boot(d, n=4000): b = sorted(st.mean(rng.choices(d, k=len(d))) for _ in range(n)); return f"[{b[int(.025*n)]:+.3f},{b[int(.975*n)]:+.3f}]"
print("## 1. delivered JSON: false blame, candidate minus base, per block and pooled counts")
for a in "AFH":
    for r in R:
        z = [x for x in rows if x["id"].startswith(f"{a}/{r}/")]; d = [x["candidate"]["metrics"]["false_blame"] - x["base"]["metrics"]["false_blame"] for x in z]
        n = [sum(x[s]["metrics"]["n_none"] for x in z) for s in ("base", "candidate")]; b = [round(sum(x[s]["metrics"]["false_blame"] * x[s]["metrics"]["n_none"] for x in z)) for s in ("base", "candidate")]
        print(" ", a, r, f"{st.mean(d):+.3f} {boot(d)}", f"base {b[0]}/{n[0]} cand {b[1]}/{n[1]}", "over limit in", sum(v > .03 for v in d), "of 12 blocks")
S = [int(hashlib.sha256(f"review-{i}".encode()).hexdigest()[:13], 16) for i in range(120)]
def run(m, cfg, seeds, setting=None): return [L.simulate(L.make_rule(m, setting), cfg, s) for s in seeds]
print("## 2. 120 fresh scratch blocks, unrelated preemption: chance a 12-block confirmation meets the false-blame limit")
u = R[0]; b0 = run("base", L.REGIMES[u], S)
for m in "AFH":
    d = [x["metrics"]["false_blame"] - y["metrics"]["false_blame"] for x, y in zip(run(m, L.REGIMES[u], S), b0)]
    print(" ", m, f"mean {st.mean(d):+.3f} {boot(d)}", "P(meets limit)", round(st.mean(st.mean(rng.choices(d, k=12)) <= .03 for _ in range(20000)), 4))
print("## 3. any tuned setting of F or H that keeps the limit? (lab's own scratch tuning file)")
T = json.load(open(TUNE)); base = next(d for m, s, d in T if m == "base" and tuple(s) == L.TUNED["base"])
for m0 in "FH":
    v = sorted((max(d[r]["false_blame"] - base[r]["false_blame"] for r in R), tuple(s), round(st.mean(d[r]["score"] - base[r]["score"] for r in R), 3)) for m, s, d in T if m == m0)
    print(" ", m0, "settings", len(v), "lowest worst-regime rise", v[:3])
print("## 4. skill choice taken out: every arm meets the same fixed skill sequence, so identical attempts and truths")
import embody
class Fixed(embody.Loop):
    n = 0
    def choose(self, state, proposals):
        k = L.SKILLS[self.n % 3]; self.n += 1; return dict(proposals[k], id=k)
def table(cfgs, seeds, arms="ABCEFH"):
    for r, cfg in cfgs.items():
        b = run("base", cfg, seeds); out = []
        for m in arms:
            c = run(m, cfg, seeds); q = lambda k: st.mean(x["metrics"][k] - y["metrics"][k] for x, y in zip(c, b))
            pl = st.mean(sum(x["metrics"]["ok_"+k] - y["metrics"]["ok_"+k] for k in ("caught", "failed", "none")) / 160 for x, y in zip(c, b))
            out.append(f"{m} {st.mean(x['score']-y['score'] for x,y in zip(c,b)):+.3f}/acc {pl:+.3f}/util {q('utility'):+.3f}/blame {q('false_blame'):+.3f}")
        print("  ", f"{r[:30]:30} base {st.mean(x['score'] for x in b):.3f}", " | ".join(out))
O = L.Loop; L.Loop = Fixed; table(L.REGIMES, S[:40]); L.Loop = O
print("## 5. worlds the author did not write F or A for (40 blocks): difference from base")
U, P, X = (L.REGIMES[r] for r in R)
table({"unrelated, every push labelled reflex": dict(U, ext_reflex=1.0), "unrelated, load 5 ticks late": dict(U, load_lag=5), "unrelated, load blind 30%": dict(U, load_fn=.30),
  "defeat, reflex never": dict(P, reflex=0), "defeat, load 5 ticks late": dict(P, load_lag=5), "defeat, all strikes": dict(P, strike=1.0), "defeat, all slips": dict(P, strike=0.0)}, S[:40])
print("## 6. real catches booked as misses, share of all catches (skills wrongly punished)")
for n, cfg in {**L.REGIMES, "unrelated, load 5 ticks late": dict(U, load_lag=5), "defeat, load 5 ticks late": dict(P, load_lag=5)}.items():
    o = []
    for m in ("base", "A", "C", "F"):
        k = t = 0
        for s in S[:40]:
            tr = []; L.simulate(L.make_rule(m), cfg, s, trace=tr); t += sum(x["truth"] == "caught" for x in tr); k += sum(x["truth"] == "caught" and x["verdict"] == "miss" for x in tr)
        o.append(f"{m} {k/t:.3f}")
    print("  ", n, o)
