#!/usr/bin/env python3
"""Tables from runs/*.json: every replicate, arm means, permutation tests, and who was stuck."""
import json
from itertools import combinations
from pathlib import Path

from run import ARMS, BUDGETS, REPS

R = {(a, r): json.loads(p.read_text()) for a in ARMS for r in range(REPS)
     if (p := Path(__file__).parent / "runs" / f"{a}-{r}.json").exists()}


def get(a, b, key="success"):
    return [R[a, r]["fresh"][str(b)][key] for r in range(REPS) if (a, r) in R]


def perm(x, y):
    """Exact two-sided permutation test on the difference of means."""
    z, n = x + y, len(x)
    d = abs(sum(x) / n - sum(y) / len(y))
    hits = [abs(sum(z[i] for i in c) / n - (sum(z) - sum(z[i] for i in c)) / len(y)) >= d - 1e-9
            for c in combinations(range(len(z)), n)]
    return sum(hits) / len(hits)


if __name__ == "__main__":
    print("Successes in 100 fresh trials, mean over replicates (each replicate)\n")
    print("| Arm | " + " | ".join(f"{b} episodes" for b in BUDGETS) + " |\n|---|" + "---|" * len(BUDGETS))
    for a in ARMS:
        print(f"| {a} | " + " | ".join(f"{sum(v) / max(1, len(v)):.0f} ({', '.join(map(str, v))})" for v in (get(a, b) for b in BUDGETS)) + " |")
    e = BUDGETS[-1]
    print(f"\nAt {e} episodes\n\n| Arm | Score | Falls | Knee bend at the lowest second | Trunk lean | Stuck |\n|---|---|---|---|---|---|")
    for a in ARMS:
        s, f, p = get(a, e, "score"), get(a, e, "falls"), get(a, e, "posture")
        k = [x["knee_bend_while_low"] for x in p]
        lean = [x["trunk_lean_while_low"] for x in p]
        stuck = sum(n < 25 and kk < 45 for n, kk in zip(get(a, e), k))
        print(f"| {a} | {sum(s) / len(s):.2f} | {sum(f) / len(f):.1f} | {', '.join(f'{x:.0f}' for x in k)} | {', '.join(f'{x:.0f}' for x in lean)} | {stuck} of {len(s)} |")
    print()
    for a, b in (("told", "alone"), ("both", "alone"), ("shown", "alone"), ("told_wrong", "alone"), ("no_words", "alone"),
                 ("told", "no_words"), ("both", "told"), ("both", "no_words")):
        for n in (480, e):
            x, y = get(a, n), get(b, n)
            print(f"{a} - {b} at {n}: {sum(x) / len(x) - sum(y) / len(y):+.0f}, p = {perm(x, y):.3f}")
