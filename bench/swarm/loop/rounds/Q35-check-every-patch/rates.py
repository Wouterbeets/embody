#!/usr/bin/env python3
"""Error rates of a sequential check, by simulation on spreads of real patches (Q25's 336 cells of body, patch and case).

    rates.py [REPEATS]      a table of stopping rules: how often each misses, cries wolf, stays unsure, and how many trials it plays

A loss is parent minus patched score on one trial. Three ways to lose 0.1 on average:
    steady   every trial loses about 0.1, spread as in the patch that cost a weak knee 0.08
    rare     most trials are untouched and a few lose what real broken trials lost (0.05 to 0.95, mean about 0.3)
    mixed    a real harmed cell, drawn at random and scaled to a mean of 0.1
And two ways to lose nothing: `same` (every trial identical, 58% of all real cells) and `noisy` (a real cell that isn't identical, with random signs).
"""
import json
import random
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
OLD = HERE.parent / "Q25-how-patchable/results"


def cells():
    """(patch, case) -> losses against the body the patch was made on."""
    plan = json.loads((OLD / "main.json").read_text())
    got = {(t["name"], t["case"], t["seed"]): t["score"] for t in map(json.loads, (OLD / "main-trials.jsonl").read_text().splitlines())}
    out = {}
    for name, e in plan["bodies"].items():
        if e["fault"]:
            who, stage = name.rsplit("-", 1)
            parent = e["body"] if stage == "0" else f"{who}-{int(stage) - 1}"
            for case, seeds in plan["seeds"].items():
                if case != e["fault"] and all((n, case, s) in got for n in (name, parent) for s in seeds):
                    out[name, case] = [got[parent, case, s] - got[name, case, s] for s in seeds]
    return out


def worlds(target=0.1):
    real = list(cells().values())
    harmed = [c for c in real if statistics.fmean(c) >= 0.04]
    drops = [x for c in harmed for x in c if x > 0.05]
    noisy = [c for c in real if any(c) and abs(statistics.fmean(c)) < 0.04]
    small = statistics.fmean(drops)

    def steady(r):
        return lambda: r.gauss(target, 0.06)

    def rare(r):
        return lambda: r.choice(drops) if r.random() < target / small else 0.0

    def mixed(r):
        c = r.choice(harmed)
        k = target / statistics.fmean(c)
        return lambda: min(1, k * r.choice(c))

    def noise(r):
        c = r.choice(noisy)
        return lambda: r.choice((-1, 1)) * r.choice(c)

    return {"steady": steady, "rare": rare, "mixed": mixed, "same": lambda r: lambda: 0.0, "noisy": noise}


def rule(stages, extra, t, limit=0.1):
    """The candidate rules, all of one kind. `extra`: held only if the mean would stay below the limit after one more trial that loses this much."""
    def verdict(losses):
        n, mean = len(losses), statistics.fmean(losses)
        err = statistics.stdev(losses) / n ** 0.5
        if mean >= limit / 2 and mean >= t * err:
            return "broken"
        if (sum(losses) + extra) / (n + 1) + err < limit:
            return "held"
        return "not sure"
    return stages, verdict


def play(rule, one):
    stages, verdict = rule
    losses = []
    for n in stages:
        losses += [one() for _ in range(n - len(losses))]
        v = verdict(losses)
        if v != "not sure":
            break
    return v, len(losses)


if __name__ == "__main__":
    repeats = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    print("| Stages | One more loss | t | " + " | ".join(f"{w}: broken / held / unsure, trials" for w in worlds()) + " |")
    print("|---|---:|---:|" + "---|" * 5)
    for stages in ((3, 5, 8, 12, 20), (3, 6, 12, 24), (5, 8, 12, 20), (4, 8, 16, 24)):
        for extra in (0.2, 0.3, 0.5, 0.7):
            for t in (1.5, 2.0, 2.5):
                cols = []
                for name, world in worlds().items():
                    r = random.Random(f"{name}")
                    got = [play(rule(stages, extra, t), world(r)) for _ in range(repeats)]
                    share = lambda v: sum(x[0] == v for x in got) / repeats
                    cols.append(f"{share('broken'):.2f} / {share('held'):.2f} / {share('not sure'):.2f}, {statistics.fmean(x[1] for x in got):.1f}")
                print(f"| {', '.join(map(str, stages))} | {extra} | {t} | " + " | ".join(cols) + " |", flush=True)
