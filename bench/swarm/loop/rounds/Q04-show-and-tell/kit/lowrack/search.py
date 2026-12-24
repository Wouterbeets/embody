#!/usr/bin/env python3
"""One search: CMA-ES over reach.Body's 21 numbers, identical for every arm. Advice changes only where it starts,
what it is allowed to try, and a bonus on top of the score. All advice is gone after half the budget.

    python search.py out.json --seed 1 [--advice reading.json] [--episodes 2400]
"""
import argparse
import json

import cma
import numpy as np

from reach import HIGH, LOW, NAMES, SCALE, START, play

POP, TRIALS, SIGMA = 12, 4, 2.0
FEATURES = {        # each is one number per episode, from the 20 Hz posture log
    "deepest_knee_bend": lambda t: max(x["knee"] for x in t),                    # degrees
    "largest_trunk_lean": lambda t: max(x["trunk_lean"] for x in t),             # degrees from vertical, forward +
    "lowest_pelvis": lambda t: min(x["pelvis_z"] for x in t),                    # metres above the floor, 0.79 standing
    "hips_back": lambda t: -min(x["pelvis_x"] for x in t),                       # metres the pelvis goes behind the ankles
    "weight_forward": lambda t: max(x["com_x"] for x in t),                      # metres the mass centre goes ahead of the ankles
    "weight_forward_while_low": lambda t: _low(t, "com_x"),                      # same, averaged over the lowest second
    "trunk_lean_while_low": lambda t: _low(t, "trunk_lean"),
    "knee_bend_while_low": lambda t: _low(t, "knee"),
    "hips_back_while_low": lambda t: -_low(t, "pelvis_x"),
}


def _low(t, key):
    return float(np.mean([x[key] for x in sorted(t, key=lambda x: x["palm"][2])[:20]]))


def bonus(advice, trace):
    """Weighted mean of ramps, 0..1. Each term runs from 0 at `from` to 1 at `to`."""
    terms = advice.get("rewards", [])
    if not terms or not trace:
        return 0.
    total = sum(abs(r["weight"]) for r in terms)
    return sum(abs(r["weight"]) * min(1., max(0., (FEATURES[r["feature"]](trace) - r["from"]) / (r["to"] - r["from"])))
               for r in terms) / total


def setup(advice):
    start, lo, hi = START.copy(), LOW.copy(), HIGH.copy()
    for name, v in advice.get("start", {}).items():
        start[NAMES.index(name)] = v
    for name, (a, b) in advice.get("limits", {}).items():
        i = NAMES.index(name)
        lo[i], hi[i] = max(lo[i], a), min(hi[i], b)
        assert lo[i] <= hi[i], name
    return np.clip(start, lo, hi), lo, hi


def search(seed, advice=None, episodes=2400, sigma=SIGMA, weight=.5, log=None):
    advice = advice or {}
    start, lo, hi = setup(advice)
    es = cma.CMAEvolutionStrategy(start / SCALE, sigma, {"popsize": POP, "seed": seed + 1, "verbose": -9,
                                                         "maxiter": 10 ** 9, "tolfun": 0, "tolx": 0, "tolflatfitness": 10 ** 9})
    rng = np.random.default_rng(seed)
    spent, marks, hist = 0, [], []
    gens = episodes // (POP * TRIALS)
    for g in range(gens):
        fade = max(0., 1 - g / (.5 * gens))             # the teacher's voice: gone at half time
        low, high = (lo, hi) if fade > 0 else (LOW, HIGH)
        xs = es.ask()
        trials = [int(s) for s in rng.integers(100_000, 1_000_000, TRIALS)]
        fits, scores = [], []
        for x in xs:
            p = np.clip(x * SCALE, low, high)
            rs = [play(p, s) for s in trials]
            sc = float(np.mean([r["score"] for r, _ in rs]))
            add = weight * fade * float(np.mean([bonus(advice, t) for _, t in rs])) if fade and advice.get("rewards") else 0.
            out = float(np.mean(np.square((x * SCALE - p) / SCALE)))     # stay near the allowed box
            scores.append(sc)
            fits.append(-(sc + add) + .01 * out)
        es.tell(xs, fits)
        spent += POP * TRIALS
        mean = np.clip(es.mean * SCALE, low, high)
        hist.append([spent, round(float(np.mean(scores)), 4), round(max(scores), 4), round(float(es.sigma), 3)])
        marks.append([spent, [round(float(v), 3) for v in mean]])
    return {"seed": seed, "episodes": spent, "history": hist, "means": marks}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--advice")
    ap.add_argument("--episodes", type=int, default=2400)
    ap.add_argument("--sigma", type=float, default=SIGMA)
    a = ap.parse_args()
    adv = json.load(open(a.advice)) if a.advice else None
    r = search(a.seed, adv, a.episodes, a.sigma)
    r["advice"] = adv
    json.dump(r, open(a.out, "w"))
