#!/usr/bin/env python3
"""How wrong may the places be? Plays Q28's one-plate skill, unchanged, with wrong places. The world stays right; only what the body is told is off.

    python doubt.py OUT.json [TRIALS]

rack_x     the rack and all in it are believed this many cm further away        plate_x, plate_y   only the plate is off: further away, toward the middle
rack_z     rack and plates are believed higher                                  counter_x, _z      the counter's edge is believed further away, its top higher
all        every one of the six is off at once, each by its own random amount up to this many cm either way
"""
import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "Q28-empty-the-dishwasher"))
import hands                                                        # noqa: E402
import stages                                                       # noqa: E402
import washer                                                       # noqa: E402

SKILL = {k: v["motion"] for k, v in json.loads((HERE.parent / "Q28-empty-the-dishwasher" / "skill.json").read_text())["stages"].items()}
KINDS = {"rack_x": (1, 2, 3, 5), "plate_x": (1, 2, 3), "plate_y": (1, 2, 3), "rack_z": (1, 2, 3), "counter_x": (1, 3, 5), "counter_z": (1, 2, 3)}
CELLS = [("none", 0)] + [(k, s * c) for k, cs in KINDS.items() for c in cs for s in (1, -1)] + [("all", 1), ("all", 2), ("all", 3)]


def errors(kind, cm, seed):
    e = dict.fromkeys(KINDS, 0.)
    if kind == "all":
        r = random.Random(f"doubt:{seed}")
        return {k: r.uniform(-cm, cm) for k in e}
    if kind != "none":
        e[kind] = float(cm)
    return e


def believe(s, e, side):
    """What the body is told."""
    s = dict(s)
    rack = [e["rack_x"] / 100, 0, e["rack_z"] / 100]
    s["bar"] = s["bar"] + rack
    s["plate"] = s["plate"] + rack + [e["plate_x"] / 100, (-1, 1)[side] * e["plate_y"] / 100, 0]
    return s


def one(job):
    kind, cm, seed = job
    e = errors(kind, cm, seed)
    w, begin = washer.Washer(seed), None
    for st in stages.ORDER:
        p = dict(SKILL[st])
        if st == "put":
            p["reach"] += e["counter_x"]
            p["height"] += e["counter_z"]
        s, j = w.observe(), stages.Judge(st, w)
        f, going = hands.Follow(stages.knots(st, p, believe(s, e, w.side)), s, p["knee"], begin), True
        while going and not f.done(s):
            going = w.step(f.act(s))
            s = w.observe()
            j.watch()
        r, begin = j.result(), f.leave()
        if not r["success"]:
            return st, r["fell"], r["dropped"], r["broke"]
    return "done", False, False, False


if __name__ == "__main__":
    out, n = Path(sys.argv[1]), int((sys.argv + [24])[2])
    table = {}
    with Pool(4) as pool:
        jobs = [(k, c, 100_000 + i) for k, c in CELLS for i in range(n)]
        for (k, c, _), r in zip(jobs, pool.imap(one, jobs, 4)):
            table.setdefault(f"{k} {c:+d}", []).append(r)
            if len(table[f"{k} {c:+d}"]) == n:
                rs = table[f"{k} {c:+d}"]
                print(f"{k:10} {c:+d}", dict(Counter(x[0] for x in rs)), "falls", sum(x[1] for x in rs), "drops", sum(x[2] for x in rs), flush=True)
                out.write_text(json.dumps(table))
