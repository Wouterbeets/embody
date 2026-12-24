#!/usr/bin/env python3
"""Tables and tests for Q16. The rule for calling it is in PLAN.md; written before the runs it calls had finished.

python analyse.py [RUNS_DIR]"""
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "runs"
ARMS = ("alone", "own", "logs", "told", "shown", "both", "false", "far")
WORLDS = {"knee": (240, 480, 960, 1440, 1920), "rack": (144, 240, 480, 720, 960), "handle": (144, 240, 480, 720, 960)}
R = {}
for p in RUNS.glob("*.json"):
    world, arm, rep = p.stem.split("-")
    R[world, arm, int(rep)] = json.loads(p.read_text())


def reps(world, arm):
    return 8 if world == "knee" and arm in ("alone", "own", "told", "logs") else 5


def get(world, arm, budget, key="success"):
    return [R[world, arm, r]["fresh"][str(budget)].get(key) for r in range(reps(world, arm)) if (world, arm, r) in R]


def mean(v):
    return sum(v) / len(v)


def compare(a, b, worlds):
    """Mean over worlds of (a - b) at the last budget, and the exact two-sided p when labels are shuffled only within a world.
    Whole numbers over a common scale, so nothing is lost to rounding."""
    scale, seen, every = 40, 0, Counter({0: 1})
    for w in worlds:
        x, y = get(w, a, WORLDS[w][-1]), get(w, b, WORLDS[w][-1])
        assert len(x) == len(y) == reps(w, a) == reps(w, b), (w, a, b, len(x), len(y))
        n, z, unit = len(x), x + y, scale // len(x)
        seen += unit * (sum(x) - sum(y))
        here = Counter(unit * (2 * sum(z[i] for i in c) - sum(z)) for c in combinations(range(2 * n), n))
        mixed = Counter()
        for s, k in every.items():
            for t, m in here.items():
                mixed[s + t] += k * m
        every = mixed
    return seen / scale / len(worlds), sum(k for s, k in every.items() if abs(s) >= abs(seen)) / sum(every.values())


def verdict(d, p):
    return "YES" if p < .025 and d >= 10 else "HURTS" if p < .025 and d <= -10 else "NOT SHOWN"


def worth(world, rival):
    """Episodes the rival used at its end, less those told needed to reach the rival's final mean."""
    budgets = WORLDS[world]
    goal = mean(get(world, rival, budgets[-1]))
    first = next((b for b in budgets if mean(get(world, "told", b)) >= goal), None)
    return goal, first, None if first is None else budgets[-1] - first


if __name__ == "__main__":
    print(f"{len(R)} of 132 searches\n")
    for w, budgets in WORLDS.items():
        print(f"## {w}\nSuccesses in 100 fresh trials: mean (each search)\n\n| Arm | " + " | ".join(map(str, budgets)) + " |\n|---|" + "---|" * len(budgets))
        for a in ARMS:
            print(f"| {a} | " + " | ".join(f"{mean(v):.0f} ({', '.join(map(str, v))})" if v else "" for v in (get(w, a, b) for b in budgets)) + " |")
        print(f"\nAt {budgets[-1]} episodes, in 100 trials: falls" + ("; a knee gave way" if w == "knee" else "; the hidden fact was met"))
        for a in ARMS:
            print(f"  {a:6}", get(w, a, budgets[-1], "falls" if w == "knee" else "fell"), get(w, a, budgets[-1], "gave_way" if w == "knee" else "fact"))
        print()
    if len(R) < 132:
        sys.exit("Not finished: no tests.")
    print("## The two calls")
    for n, (rival, worlds) in enumerate((("own", ("rack", "handle")), ("logs", tuple(WORLDS))), 1):
        d, p = compare("told", rival, worlds)
        print(f"{n}. told - {rival}, {' + '.join(worlds)}: {d:+.1f}, p = {p:.4f}: {verdict(d, p)}")
    d, p = compare("told", "own", ("knee",))
    print(f"Knee by its own rule: told - own {d:+.1f}, p = {p:.4f}: {'YES' if p < .05 and d >= 10 else 'HURTS' if p < .05 and d <= -10 else 'NOT SHOWN'}")
    print("\n## What a sentence is worth")
    for w in WORLDS:
        for rival in ("alone", "own", "logs"):
            goal, first, saved = worth(w, rival)
            print(f"{w}: {rival} ends at {goal:.0f}; " + (f"told is there by {first} episodes: {saved} saved" if first else "told never gets there"))
    print("\n## Without a verdict (difference at the last budget, p for that pair alone)")
    for w in WORLDS:
        pairs = [("told", "alone"), ("told", "own"), ("told", "logs"), ("logs", "own"), ("own", "alone")] + [(a, b) for a in ("shown", "both", "false", "far") for b in ("alone", "own", "told")]
        for a, b in pairs:
            if reps(w, a) == reps(w, b):
                d, p = compare(a, b, (w,))
                print(f"{w}: {a} - {b} {d:+.1f}, p = {p:.3f}")
            else:
                n = WORLDS[w][-1]
                print(f"{w}: {a} - {b} {mean(get(w, a, n)) - mean(get(w, b, n)):+.1f} (5 against 8)")
