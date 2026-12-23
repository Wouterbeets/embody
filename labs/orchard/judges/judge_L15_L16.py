"""Judge L15 (arm E) or L16 (arm D) against its preregistered pass mark. Written before either freeze.
usage: judge.py RECEIPT_JSON   (reads JSON only; does not import the study)
Interval: percentile bootstrap, 20,000 draws over the 12 seed blocks within each regime, regimes weighted equally. Neither
mark requires an interval, so it is information only. Guards average the 12 equal-sized blocks of a regime."""
import json, random, statistics as st, sys
doc = json.load(open(sys.argv[1])); lab = doc["header"]["lab"]; arm = {"L15": "E", "L16": "D"}[lab]
rng = random.Random(20261223); B = 20000; EPS = 1e-9; G = {}
for r in doc["rows"]:
    a, reg, _ = r["id"].split("/")
    if a == arm: G.setdefault(reg, []).append(r)
assert len(G) == 3 and all(len(v) == 12 for v in G.values()), "need 12 blocks in each of 3 regimes"
size, n = {"L15": ("cases", 240), "L16": ("episodes", 1200)}[lab]
assert all(r[w]["metrics"][size] == n for v in G.values() for r in v for w in ("base", "candidate"))
diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in G.items()}
def ci(x): x = sorted(x); return x[int(.025 * B)], x[int(.975 * B) - 1]
def wlt(d): return f"{sum(x > 0 for x in d)}/{sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}"
boot = {g: [st.fmean(rng.choices(d, k=12)) for _ in range(B)] for g, d in diff.items()}
low, high = ci([sum(t) / 3 for t in zip(*boot.values())]); mean = st.fmean(st.fmean(d) for d in diff.values())
alld = [x for d in diff.values() for x in d]; wins = sum(x > 0 for x in alld)
print(f"{lab} {doc['header']['phase']} arm {arm}: mean {mean:+.4f} [{low:+.4f}, {high:+.4f}]  W/L/T {wlt(alld)}")
need = {"L15": .05, "L16": .02}[lab]; checks = [(f"mean {mean:+.4f} >= {need}", mean >= need)]
if lab == "L16": checks.append((f"pairs won {wins}/36 >= 24", wins >= 24))
# guard: (metric, divisor, sign, limit) means sign * (candidate - base) / divisor <= limit
GUARDS = {"L15": [("earlier_kept", 1, -1, .03), ("wrong_approach", 1, 1, .03)],
          "L16": [("worst_specialty", 1, -1, .01), ("drops", 1200, 1, .02)]}[lab]
for g, d in diff.items():
    m = st.fmean(d); lo, hi = ci(boot[g]); base, cand = (st.fmean(r[w]["score"] for r in G[g]) for w in ("base", "candidate"))
    print(f"  {g}: base {base:.4f} cand {cand:.4f} diff {m:+.4f} [{lo:+.4f}, {hi:+.4f}]  W/L/T {wlt(d)}")
    checks.append((f"{g}: gain {m:+.4f} >= -0.03", m >= -.03) if lab == "L15" else (f"{g}: gain {m:+.4f} > 0", m > 0))
    for k, div, sign, lim in GUARDS:
        b, c = (st.fmean(r[w]["metrics"][k] / div for r in G[g]) for w in ("base", "candidate"))
        checks.append((f"{g}: {k} base {b:.4f} cand {c:.4f} change {c - b:+.4f}, limit {-lim if sign < 0 else lim:+}", sign * (c - b) <= lim + EPS))
for text, ok in checks: print("  " + ("MET   " if ok else "MISSED"), text)
print("VERDICT", "ALL MARKS MET" if all(ok for _, ok in checks) else "NOT CONFIRMED")
