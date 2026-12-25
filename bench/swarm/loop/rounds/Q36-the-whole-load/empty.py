#!/usr/bin/env python3
"""The whole load: six things from the rack to the counter, one after the other.

    python empty.py [--first 100000] [--loads 12] [--doubt 2] [--senses on|off] [--skill skill.json] [--procs 4]

The left hand pulls the rack and empties its side, outer thing first, then the right hand does its own. After a take the hand feels whether it holds something;
if not, and the thing is still seen in the rack, it tries once more.
"""
import argparse
import json
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import body
import load
import moves
import senses

HERE = Path(__file__).resolve().parent
PULL_SHUT = (0, 60, 100, -20, 0, -20, 0)


def skill(file=HERE / "skill.json"):
    """Hand-made numbers, replaced by the searched ones where there are any."""
    H = {k: dict(v) for k, v in moves.HAND.items()}
    if Path(file).exists():
        for k, v in json.loads(Path(file).read_text())["motions"].items():
            H[k].update(v["numbers"])
    return H


def run(seed, doubt=0., H=None, sense=True, look=None, tries=2):
    H = H or skill()
    w = load.Load(seed, doubt)
    log, end, sent = [], None, None
    for side in (0, 1):
        if side == 0:
            s, p = w.observe(0), H["pull"]
            end, sent = body.play(w, body.Path(moves.pull(p, s), s, p["knee"], None, shut=PULL_SHUT, reflexes=senses.for_pull(sense)), look)
            log.append({"what": "pull", "out": round(w.out(), 3), "t": round(w.t * load.DT, 1)})
        else:
            end = body.switch(end, sent, side)
        for i in range(3 * side, 3 * side + 3):
            t = {k: w.trial["things"][i][k] for k in ("kind", "side", "r")}          # what the eyes know of it: not its weight
            o, c = moves.hand(t["kind"], H[f"take_{t['kind']}"])
            for n in range(tries):
                s, p = w.observe(side), H[f"take_{t['kind']}"]
                if w.fell or s["things"][i][2] < s["bar"][2] - .15:                 # it lies on the floor
                    break
                path = body.Path(moves.take(t, p, s["things"][i], s), s, p["knee"], end, o, c, senses.for_take(sense, t))
                end, sent = body.play(w, path, look)
                s = w.observe(side)
                got = s["touch"].sum() > 1.
                log.append({"what": f"take {t['kind']}", "i": i, "try": n, "felt": bool(got), "is": w.where(i), "t": round(w.t * load.DT, 1), **path.notes})
                if not got:
                    continue
                q = H[f"put_{t['kind']}"]
                path = body.Path(moves.put(t, q, p, moves.PLACE[i % 3], s), s, q["knee"], end, o, c, senses.for_put(sense, t))
                end, sent = body.play(w, path, look)
                log.append({"what": f"put {t['kind']}", "i": i, "is": w.where(i), "t": round(w.t * load.DT, 1), **path.notes})
                break
            if w.fell or w.broke:
                break
        if w.fell or w.broke:
            break
    ends = [w.where(i) for i in range(6)]
    return {"seed": seed, "arrived": 0 if w.broke else ends.count("counter"), "ends": ends, "kinds": [t["kind"] for t in w.trial["things"]], "mass": [round(t["mass"], 2) for t in w.trial["things"]],
            "fell": w.fell, "broke": w.broke, "seconds": round(w.t * load.DT, 1), "log": log}


def _run(job):
    return run(*job)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--first", type=int, default=100_000)
    a.add_argument("--loads", type=int, default=12)
    a.add_argument("--doubt", type=float, default=2.)
    a.add_argument("--senses", default="on")
    a.add_argument("--skill", default=str(HERE / "skill.json"))
    a.add_argument("--procs", type=int, default=4)
    a.add_argument("--out", type=Path)
    o = a.parse_args()
    H = skill(o.skill)
    with Pool(o.procs) as pool:
        got = list(pool.imap(_run, [(s, o.doubt, H, o.senses == "on") for s in range(o.first, o.first + o.loads)]))
    for r in got:
        print(r["seed"], r["arrived"], " ".join(f"{k}:{e}" for k, e in zip(r["kinds"], r["ends"])), "FELL" if r["fell"] else "", "BROKE" if r["broke"] else "", f"{r['seconds']:.0f} s")
    good = sum(r["arrived"] >= 5 and not r["fell"] for r in got)
    arrived = Counter(k for r in got for k, e in zip(r["kinds"], r["ends"]) if e == "counter")
    print(f"good loads {good} of {len(got)}; things {sum(r['arrived'] for r in got)} of {6 * len(got)}", {k: f"{arrived[k]} of {sum(r['kinds'].count(k) for r in got)}" for k in ("plate", "bowl", "cup")},
          f"lost {sum(r['ends'].count('lost') for r in got)}; falls {sum(r['fell'] for r in got)}; {np.mean([r['seconds'] for r in got]) / 6:.1f} s per thing")
    if o.out:
        o.out.write_text(json.dumps(got))
