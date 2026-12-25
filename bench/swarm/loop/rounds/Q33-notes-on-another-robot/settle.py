#!/usr/bin/env python3
"""The analysis fixed in PLAN.md, on body means: settle.py second|third SCORES.jsonl... Standard library only.

A body's arm is its name up to the dash. Tests and intervals are Q21's.
"""
import importlib.util
import statistics as st
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location("q21", Path(__file__).resolve().parent.parent / "Q21-do-notes-compound-again/settle.py")
q21 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(q21)
PAIRS = {"second": (("notes", "cold"), ("code", "notes"), ("small", "cold"), ("small", "notes"), ("code", "cold")), "third": (("travel", "again"),)}


def main(what, *files):
    got = q21.bodies(files)
    fams = sorted({r["family"] for r in next(iter(got.values()))})
    mean = {b: st.fmean(r["score"] for r in v) for b, v in got.items()}
    by = {}
    print("| Body | Score | Falls | Slide | Effort | Refused | Uptime | Crashed | " + " | ".join(fams) + " |\n|---|" + "---:|" * (7 + len(fams)))
    for b in sorted(got, key=lambda b: (b.rsplit("-", 1)[0], -mean[b])):
        v = got[b]
        by.setdefault(b.rsplit("-", 1)[0], []).append(mean[b])
        g = {k: st.fmean(r["guards"][k] for r in v) for k in ("falls", "slide", "effort")}
        over = [k for k, c in q21.CEILINGS.items() if g[k] > c]
        print(f"| {b} | {mean[b]:.3f} | {g['falls']:.2f} | {g['slide']:.2f} | {g['effort']:.3f} | {', '.join(over) or 'no'} | {st.fmean(r['uptime'] or 0 for r in v):.2f} | {sum('error' in r for r in v)} | "
              + " | ".join(f"{st.fmean(r['score'] for r in v if r['family'] == f):.2f}" for f in fams) + " |")
    print("\n| Arm | Bodies | Median | Mean | SD | Lowest | Highest |\n|---|---:|---:|---:|---:|---:|---:|")
    for a, v in sorted(by.items()):
        print(f"| {a} | {len(v)} | {st.median(v):.3f} | {st.fmean(v):.3f} | {st.stdev(v) if len(v) > 1 else 0:.3f} | {min(v):.3f} | {max(v):.3f} |")
    print("\n| Comparison | Difference of means | 95% interval | Exact two-sided p |\n|---|---:|---:|---:|")
    for a, b in PAIRS[what]:
        (d, p), (lo, hi) = q21.q03.exact(by[a], by[b]), q21.interval(by[a], by[b])
        print(f"| {a} against {b} | {d:+.3f} | {lo:+.3f} to {hi:+.3f} | {p:.4f} |")


if __name__ == "__main__":
    main(*sys.argv[1:])
