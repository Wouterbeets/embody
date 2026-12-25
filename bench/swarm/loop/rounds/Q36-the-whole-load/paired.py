#!/usr/bin/env python3
"""Is a sense worth having? The same practice trials, with every place up to 2 cm wrong, played without senses, with each one alone, and with all.

    python paired.py [--doubt 2] [--trials 24] [--procs 4] [--skill skill.json] KIND...
"""
import argparse
from multiprocessing import Pool

import numpy as np

import empty
import practice
import senses

NAMES = ("rim", "centre", "settle")


def one(job):
    kind, seed, on, doubt, numbers = job
    senses.OFF = set(NAMES) - set(on)
    return practice.play(f"move_{kind}", numbers, seed, doubt, bool(on))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--doubt", type=float, default=2.)
    a.add_argument("--trials", type=int, default=24)
    a.add_argument("--procs", type=int, default=4)
    a.add_argument("--skill", default=str(empty.HERE / "skill.json"))
    a.add_argument("--groups", default="none all " + " ".join(NAMES))
    a.add_argument("kinds", nargs="+")
    o = a.parse_args()
    H = empty.skill(o.skill)
    groups = {g: {"none": (), "all": NAMES}.get(g) if g in ("none", "all") else tuple(g.split("+")) for g in o.groups.split()}
    for kind in o.kinds:
        numbers = {**H[f"take_{kind}"], **{f"put_{k}": v for k, v in H[f"put_{kind}"].items()}}
        seeds = [s for s in practice.PRACTICE[:120] if practice.pick(kind, s) is not None][-o.trials:]
        with Pool(o.procs) as pool:
            got = pool.map(one, [(kind, s, on, o.doubt, numbers) for on in groups.values() for s in seeds], 1)
        got = [got[i * len(seeds):(i + 1) * len(seeds)] for i in range(len(groups))]
        base = [r["success"] for r in got[0]]
        for g, rs in zip(groups, got):
            ok = [r["success"] for r in rs]
            print(f"{kind:6} doubt {o.doubt:g} {g:14} success {sum(map(int, ok)):3} of {len(ok)}  score {np.mean([r['score'] for r in rs]):.2f}  gained {sum(b > a for a, b in zip(base, ok))} "
                  f"lost {sum(b < a for a, b in zip(base, ok))}  falls {sum(map(int, (r['fell'] for r in rs)))}", flush=True)


if __name__ == "__main__":
    main()
