#!/usr/bin/env python3
"""How much harder the floor could get before a body breaks: limits.py EACH FIRST_SEED FOLDER [LEGS]. Pushes, hand loads and speeds beyond the track's, in the fast loop."""
import statistics as st
import sys

import late
from choose import bank

each, first, folder = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
legs = sys.argv[4] if len(sys.argv) > 4 else "walk"
up, walk = late.Net(folder, "getup").struct(), late.Net(folder, legs).struct()
trials = bank(first, each)


def show(what, family, pool, change=lambda s: None):
    sc = [s for s in trials if s.family == family]
    for s in sc:
        change(s)
    rs = pool.map([(up, walk, {}, s, 22.) for s in sc])
    print(f"{what:28s} score {st.fmean(r.score for r in rs):.3f}  trials with a fall {sum(r.falls > 0 for r in rs):2d} of {len(rs)}", flush=True)


pool = late.Pool()
last = 1.
for k in (1., 1.5, 2., 3.):
    def harder(s, f=k / last):
        s.arrays["push"] = [x * f for x in s.arrays["push"]]
    show(f"push x {k}", "push", pool, harder)
    last = k
last = 1.
for k in (1., 1.5, 2.):
    def faster(s, f=k / last):
        s.plan = [(t, tuple(x * f for x in g)) for t, g in s.plan]
    show(f"commanded speed x {k}", "plain", pool, faster)
    last = k
for kg in (1., 2., 3., 4.):
    late.floor.HAND_KG = kg
    late.LOADED = late._loaded()
    show(f"{kg} kg in each hand", "hands", late.Pool())
