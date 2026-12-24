#!/usr/bin/env python3
"""The analysis fixed in PLAN.md, on body means: settle.py main SCORES.jsonl... | settle.py third SCORES.jsonl... Standard library only.

A body's arm is its name up to the dash: notes-3 is in arm notes. Exact two-sided permutation tests, as in Q03.
"""
import importlib.util
import itertools
import json
import statistics as st
import sys
from pathlib import Path

Q03 = Path(__file__).resolve().parent.parent / "Q03-do-notes-compound"
_spec = importlib.util.spec_from_file_location("q03", Q03 / "analyse.py")
q03 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q03)
CEILINGS = {"slide": .48, "effort": .2}


def bodies(files):
    rows, out = [json.loads(x) for f in files for x in Path(f).read_text().splitlines()], {}
    for r in rows:
        out.setdefault(r["body"], []).append(r)
    trials = {tuple(sorted((r["family"], r["seed"]) for r in v)) for v in out.values()}
    assert len(trials) == 1 and len(set(next(iter(trials)))) == len(next(iter(trials))) == 72, "every body needs the same 72 trials, once"
    return out


def interval(a, b, level=.05, step=.001):
    """The shifts of arm a that the exact test would not reject. Its ends are found by bisection."""
    d = st.fmean(a) - st.fmean(b)

    def kept(shift):
        return q03.exact([x - shift for x in a], b)[1] > level

    ends = []
    for sign in (-1, 1):
        inside, outside = d, d + sign * .01
        while kept(outside):
            outside += sign * .1
        while abs(outside - inside) > step:
            mid = (inside + outside) / 2
            inside, outside = (mid, outside) if kept(mid) else (inside, mid)
        ends.append(inside)
    return ends


def main(what, *files):
    got = bodies(files)
    fams = sorted({r["family"] for r in next(iter(got.values()))})
    mean = {b: st.fmean(r["score"] for r in v) for b, v in got.items()}
    arm = {b: b.rsplit("-", 1)[0] for b in got}
    guard = {b: {g: st.fmean(r["guards"][g] for r in v) for g in ("falls", "slide", "effort")} for b, v in got.items()}
    print("| Body | Score | Falls | Slide | Effort | Refused | Uptime | Crashed | " + " | ".join(fams) + " |\n|---|" + "---:|" * (7 + len(fams)))
    for b in sorted(got, key=lambda b: (arm[b], -mean[b])):
        g, v = guard[b], got[b]
        over = [k for k, c in CEILINGS.items() if g[k] > c]
        print(f"| {b} | {mean[b]:.3f} | {g['falls']:.2f} | {g['slide']:.2f} | {g['effort']:.3f} | {', '.join(over) or 'no'} | {st.fmean(r['uptime'] or 0 for r in v):.2f} | {sum('error' in r for r in v)} | "
              + " | ".join(f"{st.fmean(r['score'] for r in v if r['family'] == f):.2f}" for f in fams) + " |")
    by = {}
    for b in got:
        by.setdefault(arm[b], []).append(mean[b])
    print("\n| Arm | Bodies | Median | Mean | SD | Lowest | Highest |\n|---|---:|---:|---:|---:|---:|---:|")
    for a, v in sorted(by.items()):
        print(f"| {a} | {len(v)} | {st.median(v):.3f} | {st.fmean(v):.3f} | {st.stdev(v) if len(v) > 1 else 0:.3f} | {min(v):.3f} | {max(v):.3f} |")
    print("\n| Comparison | Difference of means | 95% interval | Exact two-sided p |\n|---|---:|---:|---:|")
    for a, b in {"main": (("notes", "cold"), ("patch", "notes"), ("patch", "cold")), "third": (("notes3", "notes"),)}[what]:
        (d, p), (lo, hi) = q03.exact(by[a], by[b]), interval(by[a], by[b])
        print(f"| {a} against {b} | {d:+.3f} | {lo:+.3f} to {hi:+.3f} | {p:.4f} |")
    if what == "main":
        old = {}
        for x in q03.load(Q03 / "results/gen2.jsonl", Q03 / "arms-2.json", 2).values():
            old.setdefault(x["arm"], []).append(x["score"])
        strata = [(by["notes"], by["cold"]), (old["notes2"], old["cold2"])]
        sizes = [len(a) + len(b) for a, b in strata]
        d = sum(n * (st.fmean(a) - st.fmean(b)) for n, (a, b) in zip(sizes, strata)) / sum(sizes)
        new, before = (q03.splits(a, b) for a, b in strata)
        every = [(sizes[0] * x + sizes[1] * y) / sum(sizes) for x, y in itertools.product(new, before)]
        print(f"| second look: with Q03's 4 + 4, weighted by bodies | {d:+.3f} | | {sum(abs(x) >= abs(d) - 1e-12 for x in every) / len(every):.4f} |")


if __name__ == "__main__":
    main(*sys.argv[1:])
