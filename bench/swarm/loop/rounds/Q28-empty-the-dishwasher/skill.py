#!/usr/bin/env python3
"""The finished skill "empty the dishwasher, one plate": three small motions that anyone can patch one at a time.

    python skill.py make RUNS_DIR        writes skill.json from the searches: for each stage the motion with the best score in its last 48 practice episodes
    python skill.py check [N] [FIRST]    plays it N times (100) from seed FIRST (9600000, seeds nothing else uses) and prints where it fails

skill.json holds, for each stage, the numbers of the motion and what must be true before it starts and after it ends. To patch a stage, change its numbers
and run the check. Before a stage starts its entry condition is measured; if it doesn't hold, the skill stops there and says so.
"""
import json
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

import stages
import washer

FILE = Path(__file__).resolve().parent / "skill.json"
ENTRY = {"pull": "standing, the rack in, no finger on it",
         "lift": "on its feet, the rack out by at least 19 cm, every plate in its slot, no finger on the rack",
         "put": "standing, the plate held by the fingers, its middle at least 0.87 m up, clear of the rack, the other plates in their slots"}
EXIT = {"pull": ENTRY["lift"], "lift": ENTRY["put"],
        "put": "standing, the plate flat and still on the counter, no finger on it, the other plates in their slots"}


def ready(stage, w):
    if stage == "pull":
        return bool(w.standing() and w.out() < .02 and not w.touching(w.rack, w.fingers))
    if stage == "lift":
        return not w.fell and stages.Judge("pull", w).result()["success"]
    racked = [w.d.xpos[p][2] < w.trial["floor"] + .155 for i, p in enumerate(w.plates) if i != w.lane]
    return bool(w.standing() and w.touching(w.plate, w.fingers) and w.d.xpos[w.plate][2] > .87 and not w.touching(w.rack, {w.plate}) and all(racked))


def run(seed, skill=None, look=None):
    """Plays the skill once. Returns the stage it stopped at, or "done", and the last result."""
    skill = skill or json.loads(FILE.read_text())["stages"]
    w, begin, r = washer.Washer(seed), None, {}
    for st in stages.ORDER:
        if not ready(st, w):
            return st, r
        r, begin = stages.play(w, st, skill[st]["motion"], begin, look)
        if not r["success"]:
            return st, r
    return "done", r


def make(runs):
    out = {}
    for st in stages.ORDER:
        best = max((np.mean([x[0] for x in json.loads(f.read_text())["log"][-48:]]), f.stem) for f in sorted(runs.glob(f"{st}-*.json")))
        v = json.loads((runs / f"{best[1]}.json").read_text())["means"]["480"]
        out[st] = {"entry": ENTRY[st], "exit": EXIT[st], "from": best[1], "practice_score": round(float(best[0]), 3), "motion": {k: round(x, 3) for k, x in stages.named(st, v).items()}}
    FILE.write_text(json.dumps({"name": "empty-the-dishwasher-one-plate", "robot": "G1 with three-finger hands", "stages": out}, indent=1) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(Path(sys.argv[2]))
        print(FILE.read_text())
    else:
        n, first = int((sys.argv + [100])[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 9_600_000
        with Pool(4) as pool:
            got = pool.map(run, range(first, first + n))
        print(dict(Counter(g[0] for g in got)), {k: sum(bool(g[1].get(k)) for g in got) for k in ("fell", "dropped", "broke")})
