#!/usr/bin/env python3
"""Searches for good numbers, one motion at a time. Machines share the work through one folder.

    python search.py --share DIR --round NAME [--procs 4] JOB [JOB ...]        a job is <motion>-<seed>, for example take_cup-0

A round starts from DIR/start_NAME.json (motion -> numbers) and leaves DIR/runs/NAME-<job>.json. Every search keeps a few plain tries: a fifth of each
generation comes from far away, so that a good start can't shut out a better way (Q28's card `advice-can-cap`).
"""
import argparse
import json
import os
import time
import traceback
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import cma                                                          # noqa: E402
import numpy as np                                                  # noqa: E402

import moves                                                        # noqa: E402
import practice                                                     # noqa: E402

POP, TRIALS = 16, 3


def search(motion, start, seed, generations, note=lambda *_: None, doubt=0., sense=False):
    knobs, (what, kind) = moves.KNOBS[motion], motion.split("_")
    names = [k[0] for k in knobs]
    lo, hi, unit = np.array([k[1:] for k in knobs], float).T
    x0 = np.clip([start[n] for n in names], lo, hi)
    es = cma.CMAEvolutionStrategy(x0 / unit, .45, {"popsize": POP, "seed": seed + 1, "verbose": -9, "tolfun": 0, "tolx": 0, "tolflatfitness": 10 ** 9, "maxiter": 10 ** 9})
    rng, seeds, log = np.random.default_rng(seed), [s for s in practice.PRACTICE[:120] if practice.pick(kind, s) is not None], []
    for g in range(generations):
        xs, fits, trials = es.ask(), [], rng.choice(seeds, TRIALS, replace=False)
        for i in range(POP // 5 if g < generations * .6 else 0):
            far = es.mean + (np.asarray(xs[i]) - es.mean) * 2.5          # a wide try around the present best guess
            xs[i] = np.clip(far, (lo / unit), (hi / unit))
        for x in xs:
            v = np.clip(np.asarray(x) * unit, lo, hi)
            rs = [practice.play(motion, dict(zip(names, v)), int(s), doubt, sense) for s in trials]
            fits.append(-float(np.mean([r["score"] for r in rs])) + .01 * float(np.mean(np.square((x * unit - v) / unit))))
            log.append([round(-fits[-1], 3), int(sum(r["success"] for r in rs))])
        es.tell(xs, fits)
        note(g, np.mean([l[0] for l in log[-POP:]]), int(sum(l[1] for l in log[-POP:])), dict(zip(names, np.round(np.clip(es.mean * unit, lo, hi), 3).tolist())))
    return dict(zip(names, np.round(np.clip(es.mean * unit, lo, hi), 3).tolist())), log


def one(job):
    try:
        search_one(job)
    except Exception:                                               # a pool keeps errors to itself until every job is done
        traceback.print_exc()


def search_one(job):
    share, rnd, name, generations, doubt, sense = job
    claim, out = share / "claims" / f"{rnd}-{name}", share / "runs" / f"{rnd}-{name}.json"
    if out.exists():
        return
    try:
        claim.mkdir(parents=True)
    except FileExistsError:
        return
    motion, seed = name.rsplit("-", 1)
    start, t0 = json.loads((share / f"start_{rnd}.json").read_text())[motion], time.time()
    (share / "now").mkdir(exist_ok=True)

    def note(g, a, b, mean):
        print(f"{time.time() - t0:6.0f} s {name} gen {g}: mean score {a:.2f}, {b} of {POP * TRIALS}", flush=True)
        (share / "now" / f"{rnd}-{name}.json").write_text(json.dumps({"generation": g, "score": round(float(a), 3), "success": b, "mean": mean}))
    if isinstance(start, list):                                     # several places to begin from: each search gets its own
        start = start[int(seed) % len(start)]
    best, log = search(motion, start, int(seed), generations, note, doubt, sense)
    kind = motion.split("_")[1]
    seeds = [s for s in practice.PRACTICE[:120] if practice.pick(kind, s) is not None][:60]
    rs = [practice.play(motion, best, s, doubt, sense) for s in seeds]
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"best": best, "success": int(sum(r["success"] for r in rs)), "of": len(rs), "score": float(np.mean([r["score"] for r in rs])), "log": log}))
    claim.rmdir()
    print(f"{time.time() - t0:6.0f} s {name} done: {sum(r['success'] for r in rs)} of {len(rs)}", flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--share", type=Path, required=True)
    a.add_argument("--round", required=True)
    a.add_argument("--procs", type=int, default=4)
    a.add_argument("--generations", type=int, default=30)
    a.add_argument("--doubt", type=float, default=0.)
    a.add_argument("--senses", action="store_true")
    a.add_argument("jobs", nargs="+")
    o = a.parse_args()
    with Pool(o.procs) as pool:
        pool.map(one, [(o.share, o.round, j, o.generations, o.doubt, o.senses) for j in o.jobs], 1)
