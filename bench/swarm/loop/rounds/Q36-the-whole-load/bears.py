#!/usr/bin/env python3
"""How wrong may the believed place of a thing be before a take fails? Everything else is exact.

    [SENSES_OFF="rim centre arrive"] python bears.py KIND [TRIALS]

Errors are cm: ahead, outward, up. Above 0 outward means that the thing is believed to be further out than it is.
"""
import sys
from multiprocessing import Pool

import numpy as np

import empty
import practice
import senses

ERRORS = [(0, 0, 0)] + [tuple(e if k == axis else 0 for k in range(3)) for axis in range(3) for e in (-3, -2, -1, 1, 2, 3)]


def one(job):
    kind, seed, error = job
    i = practice.pick(kind, seed)
    w, end, _ = practice.after_pull(seed, i, 0.)
    e = np.array(error) / 100 * [1, 1 if i < 3 else -1, 1]
    w.doubt = {**w.doubt, "things": [x + e for x in w.doubt["things"]]}
    return practice.take(w, i, empty.skill()[f"take_{kind}"], end, None, senses.for_take(True, w.trial["things"][i]), hurry=True)[0]["success"]


if __name__ == "__main__":
    kind, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12
    seeds = [s for s in practice.PRACTICE[:120] if practice.pick(kind, s) is not None][-n:]
    with Pool(4) as pool:
        got = pool.map(one, [(kind, s, e) for e in ERRORS for s in seeds], 2)
    for k, e in enumerate(ERRORS):
        print(kind, e, sum(map(int, got[k * n:(k + 1) * n])), "of", n)
