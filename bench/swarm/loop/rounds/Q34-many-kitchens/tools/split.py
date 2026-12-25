#!/usr/bin/env python3
"""Which layouts and styles are for tuning and which stay closed until the end. Both are split, so a closed door is new in its place and in its handle.

    split.py            prints the lists
    pairs(which, n)     n different (layout, style) pairs from "tune" or "closed", every layout and style used about equally often
"""
import random

HELD_OUT = set(range(6, 61, 6))
EXAM = {k for k in range(12, 61) if k % 6 in (3, 5)}
FREE = [k for k in range(1, 61) if k not in HELD_OUT | EXAM]        # 34: the practice pool of the kitchen track


def third(what):
    """11 of the 34. Drawn by name, so nobody chose them."""
    return sorted(random.Random(f"Q34 {what}").sample(FREE, 11))


CLOSED = {"layouts": third("layouts"), "styles": third("styles")}
TUNE = {k: [x for x in FREE if x not in v] for k, v in CLOSED.items()}


def pairs(which, n, salt=""):
    pool = {"tune": TUNE, "closed": CLOSED}[which]
    rng, out = random.Random(f"Q34 pairs {which} {salt}"), []
    while len(out) < n:
        layouts, styles = rng.sample(pool["layouts"], len(pool["layouts"])), rng.sample(pool["styles"], len(pool["styles"]))
        out += [p for p in zip(layouts, styles) if p not in out and p[0] != p[1]]
    return out[:n]


if __name__ == "__main__":
    for name, x in (("tuning", TUNE), ("closed", CLOSED)):
        for k, v in x.items():
            print(name, k, len(v), *v)
