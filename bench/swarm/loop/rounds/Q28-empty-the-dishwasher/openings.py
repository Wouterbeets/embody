#!/usr/bin/env python3
"""Plays the hand-made motion up to the end of `pull` and of `lift` for every practice and fresh trial, and keeps those moments."""
import pickle
from multiprocessing import Pool

import stages
from practice import FRESH, OPENINGS, PRACTICE, freeze
from washer import Washer


def one(seed):
    w, begin, out = Washer(seed), None, {}
    for st, after in (("pull", "lift"), ("lift", "put")):
        r, begin = stages.play(w, st, stages.HAND[st], begin)
        if not r["success"]:
            return seed, None
        out[after, seed] = (*freeze(w), begin)
    return seed, out


if __name__ == "__main__":
    kept, bad = {}, []
    with Pool() as pool:
        for seed, out in pool.imap(one, [*PRACTICE, *FRESH]):
            kept.update(out or {})
            bad += [] if out else [seed]
    OPENINGS.write_bytes(pickle.dumps(kept))
    print(len(kept), "openings; hand-made motion failed on", bad)
