"""Judge L03 (arm G) or L04 (arm F) against its preregistered pass mark. Written before either freeze.
usage: judge.py RECEIPT_JSON   (reads JSON only; does not import the study)
Interval: percentile bootstrap, 20,000 draws over the 12 seed blocks within each regime, regimes weighted equally. Neither
mark requires an interval, so it is information only. Guards pool the 12 blocks of a regime, as the lab and reviewer did."""
import json, random, statistics as st, sys
doc = json.load(open(sys.argv[1])); lab = doc["header"]["lab"]; arm = {"L03": "G", "L04": "F"}[lab]
rng = random.Random(20261223); B = 20000; G = {}
for r in doc["rows"]:
    a, reg, _ = r["id"].split("/")
    if a == arm: G.setdefault(reg, []).append(r)
assert len(G) == 3 and all(len(v) == 12 for v in G.values()), "need 12 blocks in each of 3 regimes"
diff = {g: [r["candidate"]["score"] - r["base"]["score"] for r in v] for g, v in G.items()}
def ci(x): x = sorted(x); return x[int(.025 * B)], x[int(.975 * B) - 1]
def wlt(d): return f"{sum(x > 0 for x in d)}/{sum(x < 0 for x in d)}/{sum(x == 0 for x in d)}"
def ms(g, w): return [r[w]["metrics"] for r in G[g]]
def share(top, under): return lambda m: sum(x[top] for x in m) / sum(x[under] for x in m)
def burst(m): return sum(x["swap_error_mm"] * x["swap_episodes"] for x in m) / sum(x["swap_episodes"] for x in m)
GUARDS = {
    "L03": [("wrong closes / targets", share("wrong_close", "targets"), .01), ("non-attempts / targets", share("no_close", "targets"), .02)],
    "L04": [("lost / episodes", share("lost", "episodes"), .02), ("inverted / moves", share("inverted", "moves"), .02),
            ("no motion / episodes", share("still", "episodes"), .01), ("wrong-hand burst error mm", burst, 2.0)]}[lab]
boot = {g: [st.fmean(rng.choices(d, k=12)) for _ in range(B)] for g, d in diff.items()}
low, high = ci([sum(t) / 3 for t in zip(*boot.values())]); mean = st.fmean(st.fmean(d) for d in diff.values())
print(f"{lab} {doc['header']['phase']} arm {arm}: mean {mean:+.4f} [{low:+.4f}, {high:+.4f}]  W/L/T {wlt([x for d in diff.values() for x in d])}")
checks = [(f"mean {mean:+.4f} >= 0.03", mean >= .03)]
if lab == "L03":
    j = st.fmean(diff["jitter and dropouts"]); checks.append((f"jitter and dropouts: gain {j:+.4f} >= 0.02", j >= .02))
for g, d in diff.items():
    m = st.fmean(d); lo, hi = ci(boot[g]); base, cand = (st.fmean(r[w]["score"] for r in G[g]) for w in ("base", "candidate"))
    print(f"  {g}: base {base:.4f} cand {cand:.4f} diff {m:+.4f} [{lo:+.4f}, {hi:+.4f}]  W/L/T {wlt(d)}")
    checks.append((f"{g}: gain {m:+.4f} >= -0.02", m >= -.02))
    for name, f, lim in GUARDS:
        b, c = f(ms(g, "base")), f(ms(g, "candidate"))
        checks.append((f"{g}: {name} base {b:.4f} cand {c:.4f} change {c - b:+.4f} <= {lim}", c - b <= lim + 1e-12))
for text, ok in checks: print("  " + ("MET   " if ok else "MISSED"), text)
print("VERDICT", "ALL MARKS MET" if all(ok for _, ok in checks) else "NOT CONFIRMED")
