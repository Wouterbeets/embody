#!/usr/bin/env python3
"""Q28. Every search, tip test and chain; machines share the work through one folder.

    python run.py --share DIR [--procs 4]

DIR holds openings.pkl and readings/. A job is claimed by making DIR/claims/<job> and leaves DIR/runs/<job>.json. Tip tests and chains wait
for the searches they are made from. Run it again until nothing is waiting.
"""
import argparse
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import practice                                                     # noqa: E402
import stages                                                       # noqa: E402
import teach                                                        # noqa: E402

ARMS, REPS, EPISODES, BUDGETS = ("alone", "own", "told"), 8, 480, (48, 96, 240, 480)
TIP_REPS, TIP_AT, PAIRS = 4, 96, 48
CHAIN_FRESH = range(9_500_000, 9_500_100)
KEYS = ("success", "fell", "dropped", "broke")


def jobs():
    searches = [f"{st}-{arm}-{r}" for r in range(REPS) for st in ("put", "lift", "pull") for arm in ("own", "told", "alone")]
    tips = [f"tip-{t}-{r}" for r in range(TIP_REPS) for t in teach.TIPS]
    first = [f"first-{st}_{arm}-{r}" for r in range(REPS) for st in stages.ORDER for arm in ("own", "told")]
    return searches + tips + first + [f"chain-{arm}-{r}" for r in range(REPS) for arm in ARMS]


def count(rs):
    return {**{k: sum(bool(r[k]) for r in rs) for k in KEYS}, "score": round(sum(r["score"] for r in rs) / len(rs), 4),
            "each": [[r["score"], *(int(r[k]) for k in KEYS)] for r in rs]}


def needs(name, share):
    """The files a job is made from."""
    kind, what, r = name.split("-")
    if kind == "chain":
        return [share / "runs" / f"{st}-{what}-{r}.json" for st in stages.ORDER]
    if kind == "tip":
        return [share / "runs" / f"{teach.TIPS[what][0]}-own-{r}.json", share / "readings" / f"{name}.json"]
    if kind == "first":
        return [share / "readings" / f"{what.replace('_', '-')}-{r}.json"]
    return [] if what == "alone" else [share / "readings" / f"{name}.json"]


def work(name, share):
    kind, what, r = name.split("-")
    got = [json.loads(f.read_text()) for f in needs(name, share)]
    if kind == "chain":
        out = {}
        for b in (TIP_AT, EPISODES):
            params = {st: stages.named(st, g["means"][str(b)]) for st, g in zip(stages.ORDER, got)}
            out[b] = [stages.chain(s, params) for s in CHAIN_FRESH]
        return {"params": params, "chain": out}
    if kind in ("tip", "first"):                                    # the same trials with the tip and without
        stage = teach.TIPS[what][0] if kind == "tip" else what.split("_")[0]
        names = [k[0] for k in stages.KNOBS[stage]]
        base = got[0]["means"][str(TIP_AT)] if kind == "tip" else [stages.START[stage][n] for n in names]
        new = [float(got[-1].get("start", {}).get(n, v)) for n, v in zip(names, base)]
        low, high, *_ = stages.bounds(stage)
        new = [min(h, max(lo, v)) for v, lo, h in zip(new, low, high)]
        test, truth = list(practice.PRACTICE)[:PAIRS], list(practice.FRESH)
        return {"base": base, "tip": new, **{f"{part}_{k}": count([practice.play(stage, v, s) for s in seeds])
                                             for part, seeds in (("test", test), ("truth", truth)) for k, v in (("without", base), ("with", new))}}
    means, log = practice.search(kind, got[0] if got else {}, 100 + int(r), EPISODES)
    return {"advice": got[0] if got else {}, "means": means, "log": log, "fresh": {b: count([practice.play(kind, means[b], s) for s in practice.FRESH]) for b in BUDGETS}}


def one(job):
    name, share = job[0], Path(job[1])
    practice.OPENINGS = share / "openings.pkl"
    out, claim = share / "runs" / f"{name}.json", share / "claims" / name
    if out.exists():
        return None
    if not all(f.exists() for f in needs(name, share)):
        return f"{name} waits"
    try:
        claim.mkdir()
    except FileExistsError:
        return None
    try:
        t = time.time()
        got = work(name, share)
        out.with_suffix(".tmp").write_text(json.dumps(got))
        out.with_suffix(".tmp").rename(out)
        return f"{name} done in {time.time() - t:.0f} s"
    except Exception as e:                                          # one broken job must not take the others down
        return f"{name} BROKE {type(e).__name__}: {e}"
    finally:
        try:
            claim.rmdir()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", required=True)
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    for d in ("runs", "claims", "readings"):
        (Path(a.share) / d).mkdir(parents=True, exist_ok=True)
    t = time.time()
    with Pool(a.procs, maxtasksperchild=1) as pool:
        for line in pool.imap_unordered(one, [(j, a.share) for j in jobs()]):
            if line:
                print(f"{time.time() - t:6.0f} s  {line}", flush=True)
