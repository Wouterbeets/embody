#!/usr/bin/env python3
"""The champion's trials that were played twice:  pairs.py OUT.json FIRST_DIR SECOND_DIR   (plus Q13's 37 pairs, kitchens 13 to 50)"""
import json
import sys
from pathlib import Path

EASY = ("OpenDrawer", "StartCoffeeMachine", "PickPlaceCounterToSink")
fam = lambda t: "Easy" if t in EASY else t
play = lambda j: [j["held_s"], j["guards"]["falls"], j["guards"]["invalid"]]
out, new = [], 0
old = Path(__file__).resolve().parents[2] / "Q13-kitchen-track/results"
for b in sorted(old.glob("rep2-*.json")):
    a = old / b.name.replace("rep2-", "map-", 1)
    x, y = (json.loads(p.read_text()) for p in (a, b))
    assert (x["kitchen"], x["scene"], x["task"]) == (y["kitchen"], y["scene"], y["task"])
    if x["task"] != "CloseDrawer" and x["cap_s"] == y["cap_s"]:
        out.append([fam(x["task"]), play(x), play(y)])
first, second = map(Path, sys.argv[2:4])
for a in sorted(first.glob("*.json")):
    b = second / f"champion-{a.name}"
    if b.exists():
        x, y = (json.loads(p.read_text()) for p in (a, b))
        held = None if not x["score"] else round((1 - (x["score"] - .8) / .2) * 150, 2)       # the judge keeps the score, not the seconds
        out.append([x["family"], [held, x["guards"]["falls"], x["guards"]["invalid"]], play(y)])
        new += 1
Path(sys.argv[1]).write_text(json.dumps(out))
print(f"{len(out)} pairs, {new} of them new")
