"""Paired tables from the runs: python analyse.py runs/main.jsonl runs/slow_camera.jsonl runs/small_errors.jsonl [--kitchen runs/kitchen.jsonl]"""
import argparse
import json
from pathlib import Path

import numpy as np

PAIRS = (("late_stamped", "early"), ("late_fixed", "early"), ("late_estimated", "early"), ("late_no_hand", "early"), ("late_no_hand", "early_no_hand"), ("early_no_hand", "early"), ("late_stamped", "late_blank"),
         ("late_estimated", "late_fixed"), ("late_measured", "late_fixed"), ("late_estimated", "late_measured"), ("rival_estimated", "rival_fixed"), ("rival_estimated", "rival_measured"), ("rival_stamped", "rival_fixed"),
         ("rival_stamped", "early"), ("rival_fixed", "early"), ("rival_stamped", "late_stamped"), ("rival_fixed", "late_fixed"), ("rival_estimated", "late_estimated"))


def paired(a, b, seed=0):
    d = np.asarray(a, float) - np.asarray(b, float)
    pick = np.random.default_rng(seed).integers(len(d), size=(10000, len(d)))
    lo, hi = np.percentile(d[pick].mean(1), (2.5, 97.5))
    return f"{d.mean():+.2f} [{lo:+.2f}, {hi:+.2f}]", int((d > 0).sum()), int((d < 0).sum())


def table(path):
    by = {}
    for r in map(json.loads, open(path)):
        by.setdefault(r["arm"], {})[r["seed"]] = r
    bad = [(a, s) for a, L in by.items() for s, r in L.items() if "hit" not in r]
    seeds = sorted(set.intersection(*(set(L) for L in by.values())) - {s for _, s in bad})
    print(f"\n## {Path(path).stem}: {len(seeds)} paired trials, {len(bad)} rows without a result {bad[:3]}\n")
    print("| Arm | Hits | Touch within 15 mm | Never touched | Objects upset | Falls | Median miss (mm) | Time to touch (s) | Clock error (ms) |\n|---|---|---|---|---|---|---|---|---|")
    col = lambda a, k, S=seeds: [by[a][s][k] for s in S]
    for a in by:
        miss = [m for m in col(a, "miss_mm") if m is not None]
        t = [r["time"] for r in (by[a][s] for s in seeds) if r["miss_mm"] is not None]
        print(f"| {a} | {sum(col(a, 'hit'))} ({np.mean(col(a, 'hit')):.2f}) | {sum(col(a, 'touch'))} | {len(seeds) - len(miss)} | {sum(col(a, 'upset'))} | {sum(col(a, 'fell'))} "
              f"| {np.median(miss):.1f} | {np.mean(t):.2f} | {np.mean(col(a, 'clock_ms')):.0f} |")
    print("\n| Comparison | Hits | Won, lost |\n|---|---|---|")
    for a, b in PAIRS:
        if a in by and b in by:
            d, w, l = paired(col(a, "hit"), col(b, "hit"))
            print(f"| {a} - {b} | {d} | {w}, {l} |")
    if "late_stamped" not in by:
        return
    print("\n| Part of the set | n | " + " | ".join(by) + " |\n|---|---|" + "---|" * len(by))
    cut = lambda k, lo, hi: [s for s in seeds if lo <= by["early"][s][k] < hi]
    parts = {"error factor under 1": cut("factor", 0, 1), "error factor 1 to 1.5": cut("factor", 1, 1.5), "error factor over 1.5": cut("factor", 1.5, 9),
             "delay under 120 ms": cut("delay", 0, .12), "delay 120 to 210 ms": cut("delay", .12, .21), "delay over 210 ms": cut("delay", .21, 9),
             "on the counter": cut("riser", 0, .05), "7 cm up": cut("riser", .05, .1), "14 cm up": cut("riser", .1, 1)}
    for n, S in parts.items():
        if S:
            print(f"| {n} | {len(S)} | " + " | ".join(f"{np.mean(col(a, 'hit', S)):.2f}" for a in by) + " |")


def kitchen(path):
    by = {}
    for r in map(json.loads, open(path)):
        by.setdefault(r["body"], {})[r["seed"]] = r
    a, b = by
    seeds = sorted(set(by[a]) & set(by[b]))
    print(f"\n## Kitchen task: {len(seeds)} paired trials\n\n| Body | Done and held | First stroke did it | Falls | Aim error at the start, median (mm) | when the hand goes down (mm) | Errors |\n|---|---|---|---|---|---|---|")
    first = lambda r: bool(r["held"] and not r["missed"])
    for n in by:
        L = [by[n][s] for s in seeds]
        e = {k: [1000 * float(np.hypot(*x[2:])) for r in L for x in r["aim"][:2] if x[1] == k] for k in ("start", "down")}
        print(f"| {n} | {sum(r['held'] for r in L)} | {sum(map(first, L))} | {sum(r['falls'] for r in L)} | {np.median(e['start']):.0f} | {np.median(e['down']):.0f} | {sum(bool(r['errors']) for r in L)} |")
    for what, f in (("held", lambda r: r["held"]), ("first stroke", first), ("falls", lambda r: r["falls"]), ("seconds, 90 if never", lambda r: r["held_s"] or 90)):
        d, w, l = paired([f(by[b][s]) for s in seeds], [f(by[a][s]) for s in seeds])
        print(f"- {b} - {a}, {what}: {d}, higher in {w}, lower in {l}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*")
    ap.add_argument("--kitchen")
    a = ap.parse_args()
    for p in a.runs:
        table(p)
    if a.kitchen:
        kitchen(a.kitchen)
