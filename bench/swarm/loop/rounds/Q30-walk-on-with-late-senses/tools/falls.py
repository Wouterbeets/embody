#!/usr/bin/env python3
"""Falls on many whole trials in the fast loop: falls.py EACH FIRST_SEED FOLDER LEGS... Falls before and after 8 s (nearly all of the get-up, then nearly all of the walk), by family."""
import statistics as st
import sys
from collections import Counter

import late

each, first, folder = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
sc, pool = late.scenarios([(f, s) for f in late.FAMILIES for s in range(first, first + each)]), late.Pool()
up, ref = late.Net(folder, "getup").struct(), None
for legs in sys.argv[4:]:
    walk = late.Net(folder, legs).struct()
    rs = pool.map([(up, walk, {}, s, 22.) for s in sc])
    ref = ref or rs
    by = Counter()
    for s, r in zip(sc, rs):
        by[s.family] += r.falls
    d = [a.score - b.score for a, b in zip(rs, ref)]
    print(f"{legs:6s} {len(sc)} trials: trials with a fall {sum(r.falls > 0 for r in rs)}, falls {sum(r.falls for r in rs)}, before 8 s {sum(r.falls_early for r in rs)} | "
          + " ".join(f"{f} {by[f]}" for f in late.FAMILIES) + f" | score {st.fmean(r.score for r in rs):.4f} ({st.fmean(d):+.4f} ± {st.stdev(d) / len(d) ** .5:.4f})", flush=True)
