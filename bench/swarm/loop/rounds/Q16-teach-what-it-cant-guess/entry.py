"""Rack: how the hand comes in. For each finished search: where the hand is, seen from the point, when it first gets within 10 cm
(cm to the front, to the side, up; medians over 30 fresh trials), and in how many of the successes the rack had rolled.

python entry.py [RUNS_DIR]"""
import json
import sys
from pathlib import Path

import numpy as np

import facts

SEEN = {}


class Watch(facts.Rack):
    def _judge(self):
        d = self.palm() - self.target
        if "d" not in SEEN and np.linalg.norm(d) < self.ZONE:
            SEEN["d"] = d.copy()
        super()._judge()


facts.Rack = Watch
if __name__ == "__main__":
    runs = Path(sys.argv[1] if len(sys.argv) > 1 else "runs")
    for f in sorted(runs.glob("rack-*.json")):
        e = json.loads(f.read_text())["fresh"]["960"]
        w, rows = facts.World("rack"), []
        for t in e["trials"][:30]:
            SEEN.clear()
            w.play(e["params"], t[0])
            if SEEN:
                rows.append(SEEN["d"] * 100)
        m = np.median(rows, axis=0).round(1).tolist() if rows else None
        won = [t for t in e["trials"] if t[2]]
        print(f"{f.stem}: {e['success']} of 100, in {sum(t[4] for t in won)} of these it had rolled; within 10 cm in {len(rows)} of 30, first at {m}", flush=True)
