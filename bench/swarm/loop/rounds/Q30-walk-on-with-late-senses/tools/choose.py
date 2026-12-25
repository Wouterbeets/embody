#!/usr/bin/env python3
"""Trials with late senses in the fast loop, many variants on the same ones: choose.py EACH FIRST_SEED FOLDER NAME:JSON...

EACH trials per family from FIRST_SEED on. FOLDER holds the networks (getup.bin, walk.bin and others). JSON changes late.P; "up" and "legs" name other networks.
A failure is what Q24's getups.py counts: not standing at 6 s or at the end, or a fall. --seconds 22 plays whole trials and adds the track's score.
"""
import json
import pickle
import statistics as st
import sys
import tempfile
from pathlib import Path

import late
from late import FAMILIES, Net, Pool

BANDS = ((4, 8), (9, 12), (13, 16), (17, 20))


def bank(first, each):
    """The same get-ups for every call; settling them is the slow part, so they are kept on disk."""
    f = Path(tempfile.gettempdir()) / f"q30-bank-{first}-{each}.pkl"
    if not f.exists():
        f.write_bytes(pickle.dumps(late.scenarios([(k, s) for k in FAMILIES for s in range(first, first + each)])))
    return pickle.loads(f.read_bytes())


def row(name, sc, rs, first, seconds):
    n = lambda pick: sum(r.failed for s, r in zip(sc, rs) if pick(s))       # noqa: E731
    down = [r.down_s for r in rs]
    d = [a.down_s - b.down_s for a, b in zip(rs, first)]
    text = f"{name:16s} failed {n(lambda s: True):3d} of {len(sc)} | " + " ".join(f"{n(lambda s, f=f: s.family == f):3d}" for f in FAMILIES)
    text += " | " + " ".join(f"{n(lambda s, b=b: b[0] <= s.late_ms <= b[1]):3d}" for b in BANDS)
    text += f" | down {st.fmean(down):.2f} s ({st.fmean(d):+.2f} ± {st.stdev(d) / len(d) ** .5:.2f}), over 3 s: {sum(x > 3 for x in down)}, down at 6 s: {sum(not r.at_6 for r in rs)}"
    if seconds > 8:
        g = [a.score - b.score for a, b in zip(rs, first)]
        text += f" | sway {st.fmean(r.sway for r in rs):.3f} effort {st.fmean(r.effort for r in rs):.4f}"
        text += f" | score {st.fmean(r.score for r in rs):.4f} ({st.fmean(g):+.4f} ± {st.stdev(g) / len(g) ** .5:.4f}) falls {sum(r.falls for r in rs)} | " + " ".join(
            f"{st.fmean(x for s, x in zip(sc, g) if s.family == f):+.3f}" for f in FAMILIES)
    return text


def main():
    a = sys.argv[1:]
    seconds = 8.
    if "--seconds" in a:
        i = a.index("--seconds")
        seconds, a = float(a[i + 1]), a[:i] + a[i + 2:]
    sc, pool, first = bank(int(a[1]), int(a[0])), Pool(), None
    print(f"{'':16s} failures: all | {' '.join(FAMILIES)} | by delay {BANDS} ms")
    for v in a[3:]:
        name, _, js = v.partition(":")
        p = json.loads(js or "{}")
        up, walk = (Net(a[2], p.pop(k, k0)).struct() for k, k0 in (("up", "getup"), ("legs", "walk")))
        rs = pool.map([(up, walk, p, s, seconds) for s in sc])
        first = first or rs
        print(row(name, sc, rs, first, seconds), flush=True)


if __name__ == "__main__":
    main()
