"""Judge one lab's confirmation against its preregistered pass mark. Written before any freeze.
usage: judge.py KIT_DIR LAB PHASE_JSON [ARM]   (reads JSON only; does not import the study)
Interval: percentile bootstrap, 20,000 draws, resampling the 12 seed blocks within each regime, regimes weighted equally."""
import json, random, statistics as st, sys
kit, lab, path = sys.argv[1:4]
arm = sys.argv[4] if len(sys.argv) > 4 else "C"
doc = json.load(open(path)); rng = random.Random(20261223); B = 20000
G = {}
for r in doc["rows"]:
    a, reg, _ = r["id"].split("/")
    if a == arm: G.setdefault(reg, []).append(r)
assert len(G) == 3 and all(len(v) == 12 for v in G.values()), "need 12 blocks in each of 3 regimes"
diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in G.items()}
def ci(x): x = sorted(x); return x[int(.025 * B)], x[int(.975 * B) - 1]
def wlt(d): return f"{sum(x > 0 for x in d)}/{sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}"
boot = {g: [st.fmean(rng.choices(d, k=12)) for _ in range(B)] for g, d in diff.items()}
mean = st.fmean(st.fmean(d) for d in diff.values())
low, high = ci([sum(t) / 3 for t in zip(*boot.values())])
alld = [x for d in diff.values() for x in d]
print(f"{lab} {doc['header']['phase']} arm {arm}: mean {mean:+.4f} [{low:+.4f}, {high:+.4f}]  W/L/T {wlt(alld)}")
def met(g, k, who, n): return st.fmean(r[who]["metrics"][k] / n for r in G[g])
RULES = {  # guard: (per-block divisor, highest allowed candidate minus base)
    "L02": (0.05, False, {"approach_s": (1, .25), "path_ratio": (1, .03), "rejected": (48, .02), "gate_p90_mm": (1, 0)}),
    "L07": (0.010, True, {"failures": (360, 0), "repeat_hits": (360, 0), "paralysed": (360, .005), "false_detour": (360, .25)})}
need, zero_ok, guards = RULES[lab]
checks = [(f"mean {mean:+.4f} >= {need}", mean >= need), (f"interval lower end {low:+.4f} > 0", low > 0)]
for g, d in diff.items():
    m = st.fmean(d); lo, hi = ci(boot[g])
    base, cand = (st.fmean(r[w]["score"] for r in G[g]) for w in ("base", "candidate"))
    print(f"  {g}: base {base:.4f} cand {cand:.4f} diff {m:+.4f} [{lo:+.4f}, {hi:+.4f}]  W/L/T {wlt(d)}")
    checks.append((f"{g}: gain {m:+.4f} {'>=' if zero_ok else '>'} 0", m >= 0 if zero_ok else m > 0))
    for k, (n, lim) in guards.items():
        b, c = met(g, k, "base", n), met(g, k, "candidate", n)
        checks.append((f"{g}: {k} base {b:.4f} cand {c:.4f} change {c - b:+.4f} <= {lim}", c - b <= lim + 1e-12))
for text, ok in checks: print("  " + ("MET   " if ok else "MISSED"), text)
print("VERDICT", "CONFIRMED" if all(ok for _, ok in checks) else "NOT CONFIRMED")
