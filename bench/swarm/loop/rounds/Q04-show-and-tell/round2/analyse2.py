#!/usr/bin/env python3
"""Tables and tests for round 2. The rule for calling it is in PLAN.md."""
import json
from itertools import combinations
from pathlib import Path

from run2 import BUDGETS, HERE, REPS

ARMS = ("alone", "own", "own_look", "told")
R = {(a, r): json.loads(p.read_text()) for a in ARMS for r in range(REPS) if (p := Path(HERE) / "runs" / f"{a}-{r}.json").exists()}


def get(a, b, key="success"):
    return [R[a, r]["fresh"][str(b)][key] for r in range(REPS) if (a, r) in R]


def perm(x, y):
    z, n = x + y, len(x)
    d = abs(sum(x) / n - sum(y) / len(y))
    hits = [abs(sum(z[i] for i in c) / n - (sum(z) - sum(z[i] for i in c)) / len(y)) >= d - 1e-9 for c in combinations(range(len(z)), n)]
    return sum(hits) / len(hits)


if __name__ == "__main__":
    print("Successes in 100 fresh trials: mean (each search)\n\n| Arm | " + " | ".join(map(str, BUDGETS)) + " |\n|---|" + "---|" * len(BUDGETS))
    for a in ARMS:
        print(f"| {a} | " + " | ".join(f"{sum(v) / max(1, len(v)):.0f} ({', '.join(map(str, v))})" for v in (get(a, b) for b in BUDGETS)) + " |")
    print("\nAt 1920 episodes: score, falls in 100, trials in which a knee gave way\n")
    for a in ARMS:
        print(a, *(get(a, 1920, k) for k in ("score", "falls", "gave_way")))
    print()
    for a, b in (("told", "own"), ("told", "own_look"), ("told", "alone"), ("own", "alone"), ("own_look", "own")):
        for n in (480, 1920):
            x, y = get(a, n), get(b, n)
            if x and y:
                print(f"{a} - {b} at {n}: {sum(x) / len(x) - sum(y) / len(y):+.1f}, p = {perm(x, y):.4f}")
