#!/usr/bin/env python3
"""The analysis fixed in PLAN.md: analyse.py SCORES.jsonl ARMS.json [2]. The unit is the body. Standard library only.

With 2 it uses uptime * progress / 80 instead, the second score, which was added after the start.
"""
import itertools
import json
import statistics as st
import sys
from pathlib import Path


def splits(a, b):
    """Every way to deal the pooled values into groups of these sizes, as mean differences; the real one is included."""
    pool, k = a + b, len(a)
    total = sum(pool)
    return [sum(c) / k - (total - sum(c)) / len(b) for c in itertools.combinations(pool, k)]


def exact(a, b):
    """Difference of means and its two-sided exact permutation p."""
    d = st.fmean(a) - st.fmean(b)
    every = splits(a, b)
    return d, sum(abs(x) >= abs(d) - 1e-12 for x in every) / len(every)


def exact_stratified(pairs):
    """Mean of several differences, permuting only inside each pair of arms."""
    d = st.fmean(st.fmean(a) - st.fmean(b) for a, b in pairs)
    every = [st.fmean(x) for x in itertools.product(*(splits(a, b) for a, b in pairs))]
    return d, sum(abs(x) >= abs(d) - 1e-12 for x in every) / len(every)


def load(scores, arms, scoring=1):
    """ARMS: {body: arm}. Returns one row per body."""
    rows, arms = [json.loads(x) for x in Path(scores).read_text().splitlines()], json.loads(Path(arms).read_text())
    if scoring == 2:
        for r in rows:
            r["score"] = (r["uptime"] or 0) * min(1., max(0., (r["progress_m"] or 0) / 80))
    keys = {b: sorted((r["family"], r["seed"]) for r in rows if r["body"] == b) for b in arms}
    assert len({tuple(k) for k in keys.values()}) == 1 and len(set(next(iter(keys.values())))) == 72, "every body needs the same 72 trials, once"
    out = {}
    for b, arm in arms.items():
        mine = [r for r in rows if r["body"] == b]
        fam = {f: st.fmean(r["score"] for r in mine if r["family"] == f) for f in sorted({r["family"] for r in mine})}
        out[b] = {"arm": arm, "score": st.fmean(r["score"] for r in mine), "falls": st.fmean(r["guards"]["falls"] for r in mine),
                  "uptime": st.fmean(r["uptime"] or 0 for r in mine), "progress": st.fmean(r["progress_m"] or 0 for r in mine),
                  "errors": sum("error" in r for r in mine), "fam": fam}
    return out


def main(scores, arms, scoring=1):
    got = load(scores, arms, int(scoring))
    fams = list(next(iter(got.values()))["fam"])
    print("| Arm | Body | Score | Falls | Uptime | Progress, m | Crashed | " + " | ".join(fams) + " |\n|---|---|" + "---:|" * (5 + len(fams)))
    for b, x in sorted(got.items(), key=lambda t: (t[1]["arm"], -t[1]["score"])):
        print(f"| {x['arm']} | {b} | {x['score']:.3f} | {x['falls']:.2f} | {x['uptime']:.2f} | {x['progress']:.1f} | {x['errors']} | "
              + " | ".join(f"{x['fam'][f]:.2f}" for f in fams) + " |")
    by = {}
    for x in got.values():
        by.setdefault(x["arm"], []).append(x["score"])
    print("\n| Arm | Bodies | Median | Mean | SD | Lowest | Highest |\n|---|---:|---:|---:|---:|---:|---:|")
    for a, v in sorted(by.items()):
        print(f"| {a} | {len(v)} | {st.median(v):.3f} | {st.fmean(v):.3f} | {st.stdev(v) if len(v) > 1 else 0:.3f} | {min(v):.3f} | {max(v):.3f} |")
    print("\n| Comparison | Difference of means | Exact two-sided p |\n|---|---:|---:|")
    for a, b in (("notes", "cold"), ("both", "notes"), ("code", "notes"), ("both", "code"), ("code", "cold"), ("both", "cold"),
                 ("notes2", "cold2"), ("notes2", "notes"), ("cold2", "cold")):
        if len(by.get(a, [])) > 1 and len(by.get(b, [])) > 1:
            print("| {} against {} | {:+.3f} | {:.3f} |".format(a, b, *exact(by[a], by[b])))
    if {"cold", "notes", "code", "both"} <= set(by):
        print("| cards, with or without code | {:+.3f} | {:.4f} |".format(*exact_stratified([(by["notes"], by["cold"]), (by["both"], by["code"])])))
        print("| code, with or without cards | {:+.3f} | {:.4f} |".format(*exact_stratified([(by["code"], by["cold"]), (by["both"], by["notes"])])))
    if {"cold", "notes", "cold2", "notes2"} <= set(by):
        m = {k: st.fmean(v) for k, v in by.items()}
        print(f"\nGap between notes and cold: {m['notes'] - m['cold']:+.3f} in generation 1, {m['notes2'] - m['cold2']:+.3f} in generation 2.")


if __name__ == "__main__":
    main(*sys.argv[1:])
