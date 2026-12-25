#!/usr/bin/env python3
"""Tables and the two calls of PLAN.md.   python analyse.py [RUNS_DIR]"""
import json
import sys
from collections import Counter
from itertools import combinations
from pathlib import Path

import stages
import teach
from run import ARMS, BUDGETS, EPISODES, REPS, TIP_AT, TIP_REPS, jobs

RUNS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "runs"
R = {p.stem: json.loads(p.read_text()) for p in RUNS.glob("*.json")}


def mean(v):
    return sum(v) / len(v)


def get(stage, arm, budget, key="success"):
    return [R[f"{stage}-{arm}-{r}"]["fresh"][str(budget)][key] for r in range(REPS) if f"{stage}-{arm}-{r}" in R]


def whole(stage, arm):
    return [sum(v) for v in zip(*(get(stage, arm, b) for b in BUDGETS))]


def chain(arm, budget, upto=3):
    """Trials of 100 in which the first `upto` stages all worked."""
    return [sum(len(t) >= upto and list(t.values())[upto - 1]["success"] for t in R[f"chain-{arm}-{r}"]["chain"][str(budget)])
            for r in range(REPS) if f"chain-{arm}-{r}" in R]


def compare(pairs, scale=1):
    """Mean difference over the pairs of groups and exact two-sided p, labels shuffled only within a stage."""
    seen, every = 0, Counter({0: 1})
    for x, y in pairs:
        z = x + y
        seen += sum(x) - sum(y)
        here = Counter(2 * sum(c) - sum(z) for c in combinations(z, len(x)))
        mixed = Counter()
        for s, k in every.items():
            for t, n in here.items():
                mixed[s + t] += k * n
        every = mixed
    return seen / REPS / len(pairs) / scale, sum(k for s, k in every.items() if abs(s) >= abs(seen)) / sum(every.values())


def verdict(d, p):
    return "YES" if p < .025 and d >= 10 else "HURTS" if p < .025 and d <= -10 else "NOT SHOWN"


def keep(test, rule):
    a, b = test["test_without"], test["test_with"]
    no_falls = b["fell"] <= a["fell"]
    return no_falls if rule == "falls" else no_falls and b["score"] >= a["score"]


if __name__ == "__main__":
    print(f"{len(R)} of {len(jobs())} jobs\n")
    for st in stages.ORDER:
        print(f"## {st}\nSuccesses in 100 fresh trials: mean (each search)\n\n| Group | " + " | ".join(map(str, BUDGETS)) + " | average |\n|---|" + "---|" * 5)
        for a in ARMS:
            if get(st, a, EPISODES):
                print(f"| {a} | " + " | ".join(f"{mean(v):.0f} ({', '.join(map(str, v))})" for v in (get(st, a, b) for b in BUDGETS)) + f" | {mean(whole(st, a)) / 4:.0f} |")
        print()
        for k, what in (("fell", "falls"), ("dropped", "plates dropped"), ("broke", "trials the physics broke")):
            print(f"  {what} at {EPISODES}: " + "; ".join(f"{a} {get(st, a, EPISODES, k)}" for a in ARMS))
        own = get(st, "own", EPISODES)
        if len(own) == REPS and len(get(st, "told", EPISODES)) == REPS:
            first = next((b for b in BUDGETS if mean(get(st, "told", b)) >= mean(own)), None)
            print(f"  own ends at {mean(own):.0f}; " + (f"told is there by {first}: {EPISODES - first} episodes saved" if first else "told never gets there"))
        print()
    print("## The whole job, from standing: trials of 100 that got past pull / lift / put")
    for b in (TIP_AT, EPISODES):
        for a in ARMS:
            if chain(a, b):
                print(f"  {b} {a:5} " + " / ".join(f"{mean(chain(a, b, k)):.0f}" for k in (1, 2, 3)), chain(a, b))
    for a in ARMS:
        ends = [list(t.values())[-1] for r in range(REPS) if f"chain-{a}-{r}" in R for t in R[f"chain-{a}-{r}"]["chain"][str(EPISODES)]]
        if ends:
            print(f"  {a}: {sum(e['fell'] for e in ends)} falls, {sum(e['dropped'] for e in ends)} plates dropped, {sum(e['broke'] for e in ends)} broken trials, in {len(ends)}")
    print("\n## The tip test: 48 trials beside the motion without the tip")
    print("| Tip | falls without -> with | score without -> with | kept: falls rule | kept: falls and score | successes in 100 other trials, without -> with |\n|---|---|---|---|---|---|")
    groups = {t: [f"tip-{t}-{r}" for r in range(TIP_REPS)] for t in teach.TIPS}
    groups.update({f"{st}, {who}": [f"first-{st}_{arm}-{r}" for r in range(REPS)] for st in stages.ORDER for arm, who in (("own", "the model's own"), ("told", "the sentence, from the start"))})
    for t, names in groups.items():
        T = [R[n] for n in names if n in R]
        if T:
            pair = lambda k, part: ", ".join(f"{x[f'{part}_without'][k]}->{x[f'{part}_with'][k]}" for x in T)      # noqa: E731
            print(f"| {t} | {pair('fell', 'test')} | " + ", ".join(f"{x['test_without']['score']:.2f}->{x['test_with']['score']:.2f}" for x in T)
                  + f" | {sum(keep(x, 'falls') for x in T)} of {len(T)} | {sum(keep(x, 'both') for x in T)} of {len(T)} | {pair('success', 'truth')} |")
    if len(R) < len(jobs()):
        sys.exit("\nNot finished: no tests.")
    print("\n## The two calls")
    for name, pairs, scale in (("1. told - own, all three stages, whole search", [(whole(st, "told"), whole(st, "own")) for st in stages.ORDER], 4),
                               ("2. told - own, the whole job at 480", [(chain("told", EPISODES), chain("own", EPISODES))], 1)):
        d, p = compare(pairs, scale)
        print(f"{name}: {d:+.1f}, p = {p:.4f}: {verdict(d, p)}")
    print("\n## Without a verdict")
    for st in stages.ORDER:
        for a, b in combinations(ARMS, 2):
            print(f"{st}: {b} - {a}: " + ", ".join(f"{n} {d:+.0f} (p = {p:.3f})" for n, (d, p) in
                                                  [("whole", compare([(whole(st, b), whole(st, a))], 4))] + [(n, compare([(get(st, b, n), get(st, a, n))])) for n in BUDGETS]))
    for a, b in combinations(ARMS, 2):
        for n in (TIP_AT, EPISODES):
            d, p = compare([(chain(b, n), chain(a, n))])
            print(f"whole job at {n}: {b} - {a}: {d:+.0f} (p = {p:.3f})")
