"""Judge L12's confirmation (arm E) against its preregistered pass mark. Written before the freeze.
usage: judge.py RECEIPT_JSON   (reads JSON only; does not import the study)
Interval: percentile bootstrap, 20,000 draws over the 12 seed blocks within each regime, regimes weighted equally. The mark
does not require an interval, so it is information only. Guards are whole counts over 2,400 episodes per regime."""
import json, random, statistics as st, sys
doc = json.load(open(sys.argv[1])); arm = "E"; rng = random.Random(20261223); B = 20000; G = {}
for r in doc["rows"]:
    a, reg, _ = r["id"].split("/")
    if a == arm: G.setdefault(reg, []).append(r)
assert len(G) == 3 and all(len(v) == 12 for v in G.values()), "need 12 blocks in each of 3 regimes"
assert all(r[w]["metrics"]["episodes"] == 200 and r[w]["metrics"]["train_episodes"] == 1200 for v in G.values() for r in v for w in ("base", "candidate"))
diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in G.items()}
def ci(x): x = sorted(x); return x[int(.025 * B)], x[int(.975 * B) - 1]
def wlt(d): return f"{sum(x > 0 for x in d)}/{sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}"
boot = {g: [st.fmean(rng.choices(d, k=12)) for _ in range(B)] for g, d in diff.items()}
low, high = ci([sum(t) / 3 for t in zip(*boot.values())]); mean = st.fmean(st.fmean(d) for d in diff.values())
alld = [x for d in diff.values() for x in d]; wins = sum(x > 0 for x in alld)
print(f"L12 {doc['header']['phase']} arm {arm}: mean {mean:+.4f} [{low:+.4f}, {high:+.4f}]  W/L/T {wlt(alld)}")
checks = [(f"mean {mean:+.4f} >= 0.02", mean >= .02), (f"block wins {wins}/36 >= 24", wins >= 24)]
for g, d in diff.items():
    m = st.fmean(d); lo, hi = ci(boot[g]); base, cand = (st.fmean(r[w]["score"] for r in G[g]) for w in ("base", "candidate"))
    print(f"  {g}: base {base:.4f} cand {cand:.4f} diff {m:+.4f} [{lo:+.4f}, {hi:+.4f}]  W/L/T {wlt(d)}")
    checks.append((f"{g}: gain {m:+.4f} >= -0.02", m >= -.02))
    for k, most, lim in (("falls", 48, .02), ("stumbles", 600, .25)):
        b, c = (sum(r[w]["metrics"][k] for r in G[g]) for w in ("base", "candidate"))
        checks.append((f"{g}: {k} per episode base {b / 2400:.4f} cand {c / 2400:.4f} change {(c - b) / 2400:+.4f} <= {lim}", c - b <= most))
for text, ok in checks: print("  " + ("MET   " if ok else "MISSED"), text)
print("VERDICT", "ALL MARKS MET" if all(ok for _, ok in checks) else "NOT CONFIRMED")
