#!/usr/bin/env python3
"""Round 2: every arm and replicate, four at a time. Resumes. `own_look` waits for its second reading.

    python run2.py             # alone, own, told
    python run2.py own_look    # after readings/look-*.json exist
"""
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "kit" / "lowrack")]

REPS, EPISODES, LOOK_AT, BUDGETS = 8, 1920, 480, (240, 480, 960, 1440, 1920)
FRESH = range(6_000_000, 6_000_100)


def reading(name):
    return json.loads((HERE / "readings" / f"{name}.json").read_text())


def one(job):
    arm, rep = job
    out = HERE / "runs" / f"{arm}-{rep}.json"
    if out.exists():
        return f"{out.name} kept"
    import numpy as np

    from badknee import play
    from search2 import stage
    rng, seed = np.random.default_rng(100 + rep), 100 + rep
    if arm == "own_look":           # the first 480 episodes are own's, to the digit; then a second reading, and a fresh start
        first = json.loads((HERE / "runs" / f"own-{rep}.json").read_text())
        rng.integers(100_000, 1_000_000, (LOOK_AT // 48, 4))
        adv, rest = reading(f"look-{rep}"), EPISODES - LOOK_AT
        means, attempts = stage(adv, seed + 1000, rest, rest / 2, rng, spent=LOOK_AT)
        means = {**{int(b): p for b, p in first["means"].items() if int(b) <= LOOK_AT}, **means}
        attempts = first["attempts"][:LOOK_AT // 4] + attempts
    else:
        adv = {} if arm == "alone" else reading(f"{arm}-{rep}")
        means, attempts = stage(adv, seed, EPISODES, EPISODES / 2, rng)
    fresh = {}
    for b in BUDGETS:
        rs = [play(means[b], s)[0] for s in FRESH]
        fresh[b] = {"success": sum(r["success"] for r in rs), "score": round(sum(r["score"] for r in rs) / len(rs), 4),
                    "falls": sum(r["fell"] for r in rs), "gave_way": sum(r["gave_way"] for r in rs), "params": means[b],
                    "trials": [[r["seed"], r["score"], int(r["success"]), int(r["fell"]), r["gap"]] for r in rs]}
    out.with_suffix(".tmp").write_text(json.dumps({"arm": arm, "rep": rep, "advice": adv, "means": means, "attempts": attempts, "fresh": fresh}))
    out.with_suffix(".tmp").rename(out)
    return f"{out.name} " + " ".join(f"{b}:{f['success']}/{f['score']:.2f}" for b, f in fresh.items())


if __name__ == "__main__":
    arms = sys.argv[1:] or ["own", "told", "alone"]
    with Pool(4, maxtasksperchild=1) as pool:
        for line in pool.imap_unordered(one, [(a, r) for r in range(REPS) for a in arms]):
            print(line, flush=True)
