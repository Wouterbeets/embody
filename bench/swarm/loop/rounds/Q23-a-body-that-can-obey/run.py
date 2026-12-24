#!/usr/bin/env python3
"""Q23. Every group and replicate; machines share the work through one folder.

    python run.py [--share DIR] [--procs 4]

A job is claimed by making DIR/claims/<job>; results go to DIR/runs. `turns` stops at each quarter and leaves what the teacher saw in DIR/looks;
`card` waits for the taught run it is made from. Both go on when the reading is there. Run it again until nothing is waiting.
"""
import argparse
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
REPS, EPISODES, BUDGETS, LOOKS = 8, 960, (240, 480, 960), (240, 480, 720)
# group: (world, whose readings, fresh trials from)
GROUPS = {"rack": ("rack", "rack", 9_000_000), "hardrack": ("hardrack", "rack", 9_100_000), "handle": ("handle", "handle", 9_200_000),
          "moved": ("movedrack", "rack", 9_300_000)}
ARMS = {"hardrack": ("alone", "own", "told", "false", "turns"), "handle": ("alone", "own", "told", "false", "turns"), "rack": ("own", "told"),
        "moved": ("own", "told", "card")}


def jobs():
    todo = [(g, a, r) for r in range(REPS) for g in GROUPS for a in ARMS[g]]
    return sorted(todo, key=lambda j: (j[1] not in ("turns", "card"), j[0] != "hardrack" or j[1] != "told"))      # what others wait for goes first


def part(world, advice, seed, episodes, fade_over, spent, base):
    """One stretch of search. Also returns the latest 96 trials as [success, fell, met the fact]."""
    import numpy as np

    from climb import stage
    seen, play = [], world.play

    def watch(p, s):
        r, t = play(p, s)
        seen.append([int(r["success"]), int(r["fell"]), int(r["fact"])])
        return r, t
    world.play = watch
    try:
        means, attempts, _ = stage(world, advice, seed + 1000 * bool(spent) * (spent // 240), episodes, fade_over,
                                   np.random.default_rng([seed, spent] if spent else seed), 1., spent, base)
    finally:
        world.play = play
    return means, attempts, seen[-96:]


def turns(world, group, rep, share):
    """The taught search, stopped at each quarter. A fixed rule picks the teacher's next sentence; a fresh reader turns it into settings."""
    import teach
    whose = GROUPS[group][1]
    advice = json.loads((share / "readings" / f"{whose}-told-{rep}.json").read_text())
    means, attempts, said, words, given = {}, [], [], [teach.TOLD[whose]], [advice]
    spent, base, fade_to, fresh_words = 0, None, EPISODES / 2, True
    for k, end in enumerate((*LOOKS, EPISODES)):
        save = share / "looks" / f"{group}-{rep}-{k}.json"
        if save.exists():
            m, a, trials = json.loads(save.read_text())
            m = {int(b): v for b, v in m.items()}
        else:
            use = {} if fade_to <= spent else advice if fresh_words else {k: v for k, v in advice.items() if k != "start"}
            m, a, trials = part(world, use, 100 + rep, end - spent, max(fade_to - spent, 1.), spent, base)
            save.with_suffix(".tmp").write_text(json.dumps([m, a, trials]))
            save.with_suffix(".tmp").rename(save)
        means.update(m)
        attempts += a
        spent, base = end, m[end]
        if end == EPISODES:
            break
        new = teach.pick(whose, trials, said)
        if new is None:                                 # nothing to correct: the search goes on, what is left of the old advice still fading
            fresh_words = False
            continue
        fresh_words = True
        name = f"{group}-turn{k + 1}-{rep}.json"
        if not (share / "readings" / name).exists():
            ask = share / "asks" / name
            if not ask.exists():
                ask.write_text(json.dumps({"world": whose, "said": words, "new": teach.NEXT[whose][new], "failure": new, "share": teach.failures(trials),
                                           "settings": advice, "mean": teach.named(world.name, base), "used": end, "total": EPISODES}))
            return None
        advice = json.loads((share / "readings" / name).read_text())
        said, words, given = said + [new], words + [teach.NEXT[whose][new]], given + [advice]
        fade_to = spent + (EPISODES - spent) / 2
    return means, attempts, {"said": said, "settings": given}


def one(job):
    import steer                        # noqa: F401  first: it puts climb.py on the path
    from climb import FEATURES
    from steer import World
    group, arm, rep, share = job
    share, name = Path(share), f"{group}-{arm}-{rep}"
    kind, whose, first = GROUPS[group]
    out, claim = share / "runs" / f"{name}.json", share / "claims" / name
    if out.exists():
        return None
    need = share / "readings" / f"moved-card-{rep}.json"
    if arm == "card" and not need.exists():
        return f"{name} waits for a reading"
    try:
        claim.mkdir()
    except FileExistsError:
        return None
    try:
        w = World(kind)
        if arm == "turns":
            got = turns(w, group, rep, share)
            if got is None:
                return f"{name} waits for a reading"
            means, attempts, advice = got
        else:
            f = need if arm == "card" else share / "readings" / f"{whose}-{arm}-{rep}.json"
            advice = {} if arm == "alone" else json.loads(f.read_text())
            means, attempts, _ = part(w, advice, 100 + rep, EPISODES, EPISODES / 2, 0, None)
        fresh = {}
        for b in BUDGETS:
            rs = [w.play(means[b], first + s) for s in range(100)]
            fresh[b] = {k: sum(r[k] for r, _ in rs) for k in ("success", "fell", "held", "fact")}
            fresh[b].update(score=round(sum(r["score"] for r, _ in rs) / 100, 4), params=means[b],
                            knee=round(sum(FEATURES["knee_bend_while_low"](t) for _, t in rs if t) / 100, 1),
                            trials=[[r["seed"], r["score"], int(r["success"]), int(r["fell"]), int(r["fact"]), r["gap"]] for r, _ in rs])
        out.with_suffix(".tmp").write_text(json.dumps({"group": group, "arm": arm, "rep": rep, "advice": advice, "means": means,
                                                       "attempts": attempts, "fresh": fresh}))
        out.with_suffix(".tmp").rename(out)
        return f"{name} " + " ".join(f"{b}:{f['success']}" for b, f in fresh.items())
    except Exception as e:                              # one broken job must not take the others down
        return f"{name} BROKE {type(e).__name__}: {e}"
    finally:
        try:
            claim.rmdir()
        except FileNotFoundError:
            pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", default=str(HERE))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    for d in ("runs", "claims", "looks", "asks"):
        (Path(a.share) / d).mkdir(parents=True, exist_ok=True)
    t = time.time()
    with Pool(a.procs, maxtasksperchild=1) as pool:
        for line in pool.imap_unordered(one, [(*j, a.share) for j in jobs()]):
            if line:
                print(f"{time.time() - t:6.0f} s  {line}", flush=True)
