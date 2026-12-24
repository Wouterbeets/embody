"""Blind against sighted, seed by seed:  python tally.py runs/confirm-blind.jsonl runs/confirm-sighted.jsonl"""
import json
import math
import sys
from statistics import median


def load(path):
    rows = [json.loads(x) for x in open(path)]
    return {r["seed"]: r for r in rows if r.get("crashed") is None}


def sign_test(a, b):
    """Two-sided exact McNemar: chance of a split at least this uneven among the seeds that came out differently."""
    n, k = a + b, min(a, b)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def spread(v):
    v = sorted(v)
    return f"median {100 * median(v):.1f} cm, worst tenth from {100 * v[int(0.9 * (len(v) - 1))]:.1f} cm, worst {100 * v[-1]:.1f} cm (n={len(v)})" if v else "none"


def main(blind, sighted):
    A, B = load(blind), load(sighted)
    both = sorted(set(A) & set(B))
    print(f"{len(both)} seeds; left out (world did not build, or missing in one file): {sorted(set(A) ^ set(B))}")
    for name, R in (("blind", A), ("sighted", B)):
        first = [R[s]["attempts"][0] for s in both if R[s]["attempts"]]
        print(f"\n{name}: held {sum(R[s]['held'] for s in both)}/{len(both)}, on the first try {sum(R[s]['held'] and R[s]['tries'] == 1 for s in both)}, "
              f"falls {sum(R[s]['falls'] for s in both)}, rung errors {sum(len(R[s]['errors']) for s in both)}, "
              f"median time {median([R[s]['held_s'] or 90 for s in both]):.1f} s")
        for key, what in (("aim_start", "aim error when the reach begins"), ("aim_down", "aim error when the hand goes down")):
            print(f"  first try, {what}: {spread([math.hypot(*a[key]) for a in first if key in a and a['on_target']])}")
        print(f"  first try, aim error at first contact: {spread([math.hypot(*a['contact']['aim']) for a in first if a['contact'] and a['on_target']])}")
    won, lost = [s for s in both if B[s]["held"] > A[s]["held"]], [s for s in both if A[s]["held"] > B[s]["held"]]
    print(f"\ngained with cameras: {won}\nlost with cameras: {lost}\nexact McNemar p = {sign_test(len(won), len(lost)):.4g}")


main(*sys.argv[1:3])
