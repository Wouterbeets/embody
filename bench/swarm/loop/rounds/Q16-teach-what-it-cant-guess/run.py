#!/usr/bin/env python3
"""Q16. Every world, arm and replicate; machines share the work through one folder.

    python run.py [--share DIR] [--procs 4] [world ...]

A job is claimed by making DIR/claims/<job>; results go to DIR/runs. The `logs` arm stops at each look, leaves its log in
DIR/looks, and goes on when the reading is there. Run it again until nothing is waiting.
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ARMS = ("alone", "own", "logs", "told", "shown", "both", "false", "far")
PLAN = {"knee": dict(episodes=1920, budgets=(240, 480, 960, 1440, 1920), looks=(480, 960), sigma=2., fresh=6_000_000),
        "rack": dict(episodes=960, budgets=(144, 240, 480, 720, 960), looks=(240, 480), sigma=1., fresh=7_000_000),
        "handle": dict(episodes=960, budgets=(144, 240, 480, 720, 960), looks=(240, 480), sigma=1., fresh=8_000_000)}
REPS = {("knee", "alone"): 8, ("knee", "own"): 8, ("knee", "told"): 8, ("knee", "logs"): 8}       # five otherwise


def jobs(worlds):
    n = {(w, a): REPS.get((w, a), 5) for w in worlds for a in ARMS}
    todo = [(w, a, r) for r in range(8) for w in worlds for a in ARMS if r < n[w, a]]
    return sorted(todo, key=lambda j: j[1] != "logs")          # the arm with waiting in it goes first


def advice(world, arm, rep):
    import teach
    from teach import far, shown
    if arm == "alone":
        return {}
    if arm == "shown":
        return {"start": shown(world, rep)}
    if arm == "far":
        return far(world, rep)
    a = json.loads((teach.READINGS / f"{world}-{arm}-{rep}.json").read_text())
    if arm == "both":
        a["start"] = {**{k: v for k, v in a.get("start", {}).items() if k.startswith("t_")}, **shown(world, rep)}
    return a


def climb_logs(w, p, rep, share):
    """Own advice, then two looks at its own log. Returns None while a reading is missing."""
    import numpy as np

    from climb import stage
    ends, spent, base, means, attempts, readings = [*p["looks"], p["episodes"]], 0, None, {}, [], []
    for k, end in enumerate(ends):
        name = f"{w.name}-own-{rep}" if k == 0 else f"{w.name}-look{k}-{rep}"
        f = share / "readings" / f"{name}.json"
        if not f.exists():
            return None
        adv = json.loads(f.read_text())
        readings.append(adv)
        save = share / "looks" / f"{w.name}-{rep}-stage{k}.json"
        if save.exists():
            m, a, last = json.loads(save.read_text())
            m = {int(b): v for b, v in m.items()}
        else:
            rng = np.random.default_rng(100 + rep if k == 0 else [100 + rep, k])
            left = p["episodes"] - spent
            m, a, last = stage(w, adv, 100 + rep + 1000 * k, end - spent, left / 2, rng, p["sigma"], spent, base)
            save.with_suffix(".tmp").write_text(json.dumps([m, a, last]))
            save.with_suffix(".tmp").rename(save)
        means.update(m)
        attempts += a
        spent, base = end, m[end]
    return means, attempts, readings


def one(job):
    import numpy as np

    from climb import FEATURES, stage
    import teach
    from facts import World
    world, arm, rep, share = job
    share, name = Path(share), f"{world}-{arm}-{rep}"
    teach.READINGS = share / "readings"
    out, claim = share / "runs" / f"{name}.json", share / "claims" / name
    if out.exists():
        return None
    try:
        claim.mkdir()
    except FileExistsError:
        return None
    try:
        w, p = World(world), PLAN[world]
        if arm == "logs":
            got = climb_logs(w, p, rep, share)
            if got is None:
                return f"{name} waits for a reading"
            means, attempts, adv = got
        else:
            adv = advice(world, arm, rep)
            means, attempts, _ = stage(w, adv, 100 + rep, p["episodes"], p["episodes"] / 2, np.random.default_rng(100 + rep), p["sigma"])
        fresh = {}
        for b in p["budgets"]:
            rs = [w.play(means[b], p["fresh"] + s) for s in range(100)]
            fresh[b] = {k: sum(r[k] for r, _ in rs) for k in ("success", "fell", "held", "fact")}
            fresh[b].update(score=round(sum(r["score"] for r, _ in rs) / 100, 4), params=means[b],
                            knee=round(sum(FEATURES["knee_bend_while_low"](t) for _, t in rs if t) / 100, 1),
                            trials=[[r["seed"], r["score"], int(r["success"]), int(r["fell"]), int(r["fact"]), r["gap"]] for r, _ in rs])
        out.with_suffix(".tmp").write_text(json.dumps({"world": world, "arm": arm, "rep": rep, "advice": adv, "means": means,
                                                       "attempts": attempts, "fresh": fresh}))
        out.with_suffix(".tmp").rename(out)
        return f"{name} " + " ".join(f"{b}:{f['success']}/{f['score']:.2f}" for b, f in fresh.items())
    except Exception as e:                      # one broken job must not take the other three down
        return f"{name} BROKE {type(e).__name__}: {e}"
    finally:
        try:
            claim.rmdir()
        except FileNotFoundError:               # another machine cleared it as left over
            pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("worlds", nargs="*", default=list(PLAN))
    ap.add_argument("--share", default=str(HERE))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    for d in ("runs", "claims", "looks"):
        (Path(a.share) / d).mkdir(parents=True, exist_ok=True)
    t = time.time()
    with Pool(a.procs, maxtasksperchild=1) as pool:
        for line in pool.imap_unordered(one, [(*j, a.share) for j in jobs(a.worlds)]):
            if line:
                print(f"{time.time() - t:6.0f} s  {line}", flush=True)
