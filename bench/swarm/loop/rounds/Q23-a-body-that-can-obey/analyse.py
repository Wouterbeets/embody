#!/usr/bin/env python3
"""Tables and the three calls of PLAN.md.   python analyse.py [RUNS_DIR]"""
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

from run import ARMS, BUDGETS, HERE, REPS

RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "runs"
R = {tuple(p.stem.split("-")): json.loads(p.read_text())["fresh"] for p in RUNS.glob("*.json")}
TOTAL = sum(len(a) for a in ARMS.values()) * REPS


def get(group, arm, budget, key="success"):
    return [R[group, arm, str(r)][str(budget)][key] for r in range(REPS) if (group, arm, str(r)) in R]


def whole(group, arm):
    """Sum over the three checks; divided by three it is the average over the search."""
    return [sum(v) for v in zip(*(get(group, arm, b) for b in BUDGETS))]


def mean(v):
    return sum(v) / len(v)


def compare(pairs, scale):
    """Mean difference over worlds and exact two-sided p, labels shuffled only within a world. Whole numbers throughout."""
    seen, every = 0, Counter({0: 1})
    for x, y in pairs:
        assert len(x) == len(y) == REPS
        z = x + y
        seen += sum(x) - sum(y)
        here = Counter(2 * sum(c) - sum(z) for c in combinations(z, REPS))
        mixed = Counter()
        for s, k in every.items():
            for t, n in here.items():
                mixed[s + t] += k * n
        every = mixed
    return seen / REPS / len(pairs) / scale, sum(k for s, k in every.items() if abs(s) >= abs(seen)) / sum(every.values())


def verdict(d, p):
    return "YES" if p < .05 / 3 and d >= 10 else "HURTS" if p < .05 / 3 and d <= -10 else "NOT SHOWN"


if __name__ == "__main__":
    print(f"{len(R)} of {TOTAL} searches\n")
    for g, arms in ARMS.items():
        print(f"## {g}\nSuccesses in 100 fresh trials: mean (each search)\n\n| Group | " + " | ".join(map(str, BUDGETS)) + " | average |\n|---|" + "---|" * 4)
        for a in arms:
            cells = [get(g, a, b) for b in BUDGETS]
            if cells[0]:
                print(f"| {a} | " + " | ".join(f"{mean(v):.0f} ({', '.join(map(str, v))})" for v in cells) + f" | {mean(whole(g, a)) / 3:.0f} |")
        print("\nAt 960 episodes, in 100 trials: falls; the hidden fact was met")
        for a in arms:
            print(f"  {a:6}", get(g, a, 960, "fell"), get(g, a, 960, "fact"))
        print()
    if len(R) < TOTAL:
        sys.exit("Not finished: no tests.")
    print("## The three calls")
    for name, pairs, scale in (
            ("1. strict rack, told - own, whole search", [(whole("hardrack", "told"), whole("hardrack", "own"))], 3),
            ("2. turns - told at 960, strict rack + handle", [(get(g, "turns", 960), get(g, "told", 960)) for g in ("hardrack", "handle")], 1),
            ("3. moved rack, card - told, whole search", [(whole("moved", "card"), whole("moved", "told"))], 3)):
        d, p = compare(pairs, scale)
        print(f"{name}: {d:+.1f}, p = {p:.4f}: {verdict(d, p)}")
    print("\n## Episodes a sentence saved")
    for g in ("rack", "hardrack", "handle", "moved"):
        goal = mean(get(g, "own", 960))
        first = next((b for b in BUDGETS if mean(get(g, "told", b)) >= goal), None)
        print(f"{g}: own ends at {goal:.0f}; " + (f"told is there by {first}: {960 - first} saved" if first else "told never gets there"))
    print("\n## Without a verdict")
    for g, arms in ARMS.items():
        for a, b in combinations(arms, 2):
            print(f"{g}: {b} - {a}: " + ", ".join(f"{n} {d:+.0f} (p = {p:.3f})" for n, (d, p) in
                                                 [("whole", compare([(whole(g, b), whole(g, a))], 3))] + [(n, compare([(get(g, b, n), get(g, a, n))], 1)) for n in BUDGETS]))
