#!/usr/bin/env python3
"""How far can honest promotions carry a body away from what the first champion could do? Uses the real rule, no simulation."""
import json
import sys
from pathlib import Path

LOOP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(LOOP))
import loop  # noqa: E402

for kit in ("robo12/track-v2.json", "g1floor/track.json"):
    spec = json.loads((LOOP / "kit" / kit).read_text())
    fams, n = spec["families"], spec["trials_per_family"]
    level, falls = dict.fromkeys(fams, .6), 0.
    for reign in range(1, 11):          # one family pays a little less than its limit each time, the others gain
        now = {f: v + (-.95 * spec["family_loss"] if f == fams[-1] else 2.2 * spec["min_gain"]) for f, v in level.items()}
        more = falls + .95 * spec["guards"]["falls"]
        rows = lambda lv, g: [{"family": f, "seed": s, "score": lv[f] + s / 1e4, "guards": dict(dict.fromkeys(spec["guards"], 0.), falls=g)} for f in fams for s in range(n)]  # noqa: E731
        v = loop.decide(spec, rows(level, falls), rows(now, more), 1)
        if not v["promote"]:
            print("  stopped:", v["against"])
            break
        level, falls = now, more
    print(f"{kit}: after {reign} promotions {fams[-1]} went from 0.60 to {level[fams[-1]]:.2f}, and falls per trial rose by {falls:.2f}")
