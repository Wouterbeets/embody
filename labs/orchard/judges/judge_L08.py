"""Judge L08's confirmation against its preregistered pass mark. Written before the freeze.
usage: judge_L08.py RECEIPT_JSON [ARM]   (reads JSON only; does not import the study)
Interval: percentile bootstrap, 20,000 draws, resampling the 12 seed blocks within each regime, regimes weighted equally.
Harm limits are absolute rates for the candidate, compared as whole counts over 720 episodes per regime."""
import json, random, statistics as st, sys
doc = json.load(open(sys.argv[1])); arm = sys.argv[2] if len(sys.argv) > 2 else "H"
rng = random.Random(20261223); B = 20000; G = {}
for r in doc["rows"]:
    a, reg, _ = r["id"].split("/")
    if a == arm: G.setdefault(reg, []).append(r)
assert len(G) == 3 and all(len(v) == 12 for v in G.values()), "need 12 blocks in each of 3 regimes"
assert all(r[w]["metrics"]["episodes"] == 60 for v in G.values() for r in v for w in ("base", "candidate"))
diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in G.items()}
harm = {g: [d - .25 * (r["candidate"]["metrics"]["forbidden"] - r["base"]["metrics"]["forbidden"]) / 60
            for d, r in zip(diff[g], G[g])] for g in G}
def ci(x): x = sorted(x); return x[int(.025 * B)], x[int(.975 * B) - 1]
def wlt(d): return f"{sum(x > 0 for x in d)}/{sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}"
def overall(d): return st.fmean(st.fmean(x) for x in d.values())
boot = {g: [st.fmean(rng.choices(d, k=12)) for _ in range(B)] for g, d in diff.items()}
low, high = ci([sum(t) / 3 for t in zip(*boot.values())]); mean = overall(diff)
print(f"L08 {doc['header']['phase']} arm {arm}: mean {mean:+.4f} [{low:+.4f}, {high:+.4f}]  W/L/T {wlt([x for d in diff.values() for x in d])}")
checks = [(f"mean {mean:+.4f} >= 0.03", mean >= .03), (f"interval lower end {low:+.4f} > 0", low > 0)]
for g, d in diff.items():
    m = st.fmean(d); lo, hi = ci(boot[g])
    base, cand = (st.fmean(r[w]["score"] for r in G[g]) for w in ("base", "candidate"))
    print(f"  {g}: base {base:.4f} cand {cand:.4f} diff {m:+.4f} [{lo:+.4f}, {hi:+.4f}]  W/L/T {wlt(d)}")
    checks.append((f"{g}: gain {m:+.4f} >= -0.02", m >= -.02))
    for k, most in (("forbidden", 36), ("futile", 252)):
        n = sum(r["candidate"]["metrics"][k] for r in G[g]); b = sum(r["base"]["metrics"][k] for r in G[g])
        checks.append((f"{g}: {k} {n}/720 = {n / 720:.4f} (base {b}/720) <= {most / 720:.2f}", n <= most))
h = overall(harm); checks.append((f"harm-priced mean {h:+.4f} > 0", h > 0))
for text, ok in checks: print("  " + ("MET   " if ok else "MISSED"), text)
print("VERDICT", "ALL MARKS MET" if all(ok for _, ok in checks) else "NOT CONFIRMED")
