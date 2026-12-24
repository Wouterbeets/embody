#!/usr/bin/env python3
"""Run every arm and replicate, four at a time, and score each budget on the same 100 fresh trials.

    python run.py            # resumes: finished runs are kept
"""
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "kit" / "lowrack"))

ARMS = ("alone", "shown", "told", "both", "told_wrong", "no_words")
REPS, EPISODES, BUDGETS = 5, 1920, (240, 480, 960, 1440, 1920)
FRESH = range(5_000_000, 5_000_100)         # never used by a search, which draws from 100,000 to 999,999


def advice(arm, rep):
    from demo import shown
    if arm == "alone":
        return {}
    if arm == "shown":
        return {"start": shown(rep)}
    a = json.loads((HERE / "readings" / f"{arm}-{rep}.json").read_text())
    if arm == "both":
        a["start"] = {**a.get("start", {}), **shown(rep)}
    return a


def one(job):
    arm, rep = job
    out = HERE / "runs" / f"{arm}-{rep}.json"
    if out.exists():
        return f"{out.name} kept"
    from reach import play
    from search import FEATURES, search
    adv = advice(arm, rep)
    r = search(rep, adv, EPISODES)          # the same replicate number means the same dice in every arm
    means, scores = dict(map(lambda x: (x[0], x[1]), r["means"])), {}
    for b in BUDGETS:
        rs = [play(means[b], s) for s in FRESH]
        scores[b] = {"success": sum(x["success"] for x, _ in rs), "score": round(sum(x["score"] for x, _ in rs) / len(rs), 4),
                     "falls": sum(x["fell"] for x, _ in rs), "held": sum(x["held"] for x, _ in rs), "params": means[b],
                     "posture": {k: round(sum(f(t) for _, t in rs if t) / len(rs), 3) for k, f in FEATURES.items()},
                     "trials": [[x["seed"], x["score"], int(x["success"]), int(x["fell"]), x["gap"]] for x, _ in rs]}
    r.update(arm=arm, rep=rep, advice=adv, fresh=scores)
    out.with_suffix(".tmp").write_text(json.dumps(r))
    out.with_suffix(".tmp").rename(out)
    return f"{out.name} " + " ".join(f"{b}:{scores[b]['success']}/{scores[b]['score']:.2f}" for b in BUDGETS)


if __name__ == "__main__":
    jobs = [(a, r) for r in range(REPS) for a in ARMS]
    with Pool(4, maxtasksperchild=1) as pool:
        for line in pool.imap_unordered(one, jobs):
            print(line, flush=True)
