"""Effects and block-bootstrap intervals. Usage: python3 -I -B analyse.py PRIMARY.json [REFERENCES.json]"""
import json
import random
import sys

DRAWS = 20000
GUARDS = ("approach_s", "path_ratio", "gate_p90_mm", "end_mean_mm", "clock_ms")


def load(path):
    with open(path) as f:
        d = json.load(f)
    h = d["head"]
    want = {f"{c}|{b}|{p}" for c in h["conditions"] for b in range(h["blocks"]) for p in h["policies"]}
    if set(d["rows"]) != want:
        sys.exit(f"incomplete receipt: {len(d['rows'])} of {len(want)}")
    return h, d["rows"]


def mean(x):
    return sum(x) / len(x)


def summary(per):
    """per: one list of block values per condition. Returns [(mean, low, high)] per condition, then the equal-weight mean."""
    r, draws = random.Random(7), []
    for x in per:
        n = len(x)
        draws.append([sum(r.choices(x, k=n)) / n for _ in range(DRAWS)])
    out = []
    for x, d, tail in [(x, d, 0.05 / 6) for x, d in zip(per, draws)] + [([mean(x) for x in per], [mean(t) for t in zip(*draws)], 0.025)]:
        s = sorted(d)
        out.append((mean(x), s[int(tail * DRAWS)], s[int((1 - tail) * DRAWS) - 1]))
    return out


def line(name, per):
    s = summary(per)
    signs = [v for x in per for v in x]
    print(f"{name:34}" + " ".join(f"{m:+.3f} [{a:+.3f},{b:+.3f}]" for m, a, b in s) +
          f"  {sum(v > 0 for v in signs)}/{sum(v < 0 for v in signs)}/{sum(v == 0 for v in signs)}")
    return s


def main():
    h, rows = load(sys.argv[1])
    conds, n = h["conditions"], h["blocks"]
    if len(sys.argv) > 2:
        h2, more = load(sys.argv[2])
        if any(h2[k] != h[k] for k in ("nonce", "source", "kit", "conditions", "reaches", "knobs")) or h2["blocks"] > n:
            sys.exit("references were not run on the same worlds and source")
    col = lambda p, c, k="score", m=n: [rows[f"{c}|{b}|{p}"][k] for b in range(m)]
    print("conditions:", " | ".join(conds), "| equal-weight mean")
    print("intervals: 95% for the mean, 98.3% per condition (three looks); last column blocks won/lost/tied\n")
    for p in h["policies"]:
        print(f"{p:10} score", " ".join(f"{mean(col(p, c)):.3f}" for c in conds), f"mean {mean([mean(col(p, c)) for c in conds]):.3f}",
              "| good", *[sum(col(p, c, "good")) for c in conds], "of", n * h["reaches"], "| rejected", *[sum(col(p, c, "rejected")) for c in conds],
              "| >20mm", *[sum(col(p, c, "far")) for c in conds], "| frames", *[sum(col(p, c, "frames")) for c in conds])
        print(" " * 10, "; ".join(k + " " + " ".join(f"{mean(col(p, c, k)):.3f}" for c in conds) for k in GUARDS))
    print()
    diff = lambda a, b: [[x - y for x, y in zip(col(a, c), col(b, c))] for c in conds]
    out = {f"{a} - {b}": line(f"{a} - {b}", diff(a, b)) for a, b in
           (("A", "control"), ("B", "control"), ("AB", "control"), ("AB", "A"), ("AB", "B"))}
    inter = [[ab - a - b + z for ab, a, b, z in zip(*(col(p, c) for p in ("AB", "A", "B", "control")))] for c in conds]
    s = line("interaction AB-A-B+control", inter)
    for title, key, scale in (("successful reaches", "good", 1 / h["reaches"]), ("end error, mm", "end_mean_mm", 1), ("90th pct gate error, mm", "gate_p90_mm", 1)):
        v = {p: [[scale * x for x in col(p, c, key)] for c in conds] for p in h["policies"]}
        print(f"\n{title}")
        for name, a in (("A - control", {"A": 1, "control": -1}), ("B - control", {"B": 1, "control": -1}), ("AB - control", {"AB": 1, "control": -1}),
                        ("interaction", {"AB": 1, "A": -1, "B": -1, "control": 1})):
            line("  " + name, [[sum(w * v[p][i][b] for p, w in a.items()) for b in range(n)] for i in range(len(conds))])
    print("\nblock sd of the interaction:", " ".join(f"{(sum((v - mean(x)) ** 2 for v in x) / (n - 1)) ** 0.5:.3f}" for x in inter), "\n")
    marks = {
        "1 interaction at least +0.01, interval above 0": s[-1][0] >= 0.01 and s[-1][1] > 0,
        "2 AB beats control, A and B, intervals above 0": all(out[f"AB - {p}"][-1][1] > 0 for p in ("control", "A", "B")),
        "3 AB at least control - 0.02 in every condition": all(m >= -0.02 for m, _, _ in out["AB - control"][:-1]),
        "4 guards in every condition": all(
            mean(col("AB", c, "approach_s")) <= mean(col("control", c, "approach_s")) + 0.25
            and mean(col("AB", c, "path_ratio")) <= mean(col("control", c, "path_ratio")) + 0.03
            and sum(col("AB", c, "rejected")) <= sum(col("control", c, "rejected")) + 0.02 * n * h["reaches"]
            and mean(col("AB", c, "gate_p90_mm")) <= mean(col("control", c, "gate_p90_mm")) for c in conds)}
    for k, v in marks.items():
        print(f"mark {k}: {'met' if v else 'NOT met'}")
    if len(sys.argv) > 2:
        m = h2["blocks"]
        get = lambda p, c: [(more if p in h2["policies"] else rows)[f"{c}|{b}|{p}"]["score"] for b in range(m)]
        print(f"\nreferences, first {m} blocks of the same worlds")
        for p in h2["policies"]:
            print(f"{p:22}", " ".join(f"{mean(get(p, c)):.3f}" for c in conds))
        print()
        for a, b in (("late perfect", "A"), ("early perfect", "control"), ("late placebo", "A"), ("late arm time only", "A"),
                     ("late pose time only", "A"), ("AB", "A"), ("late joint filter", "A"), ("AB", "late joint filter")):
            line(f"{a} - {b}", [[x - y for x, y in zip(get(a, c), get(b, c))] for c in conds])
        line("interaction with perfect clock", [[w - x - y + z for w, x, y, z in zip(
            get("late perfect", c), get("A", c), get("early perfect", c), get("control", c))] for c in conds])
        gain = {p: mean([mean([x - y for x, y in zip(get(p, c), get("A", c))]) for c in conds]) for p in ("AB", "late arm time only", "late pose time only")}
        print("share of the clock's late gain recovered:", ", ".join(f"{p} {gain[p] / gain['AB']:.2f}" for p in gain if gain["AB"]))


main()
