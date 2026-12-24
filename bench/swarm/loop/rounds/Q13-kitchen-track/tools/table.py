#!/usr/bin/env python3
"""Tables from the saved trials:  table.py RESULTS_DIR"""
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

rows = [json.loads(p.read_text()) for p in sorted(Path(sys.argv[1]).glob("*.json"))]
TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet", "PickPlaceCounterToSink")
kind = defaultdict(list)
for r in rows:
    kind[r["id"].split("-")[0]].append(r)


def cell(r):
    if r is None:
        return ""
    if "guards" not in r:
        return "error"
    note = "".join(f", {n} {k}" for k, n in r["guards"].items() if n)
    return (f"{r['held_s']:.0f} s" if r["held_s"] else f"**no** ({r['sim_s']:.0f})") + note


def grid(rs):
    ks = sorted({r["kitchen"] for r in rs})
    print("| Task | " + " | ".join(f"K{k}" for k in ks) + " | held |\n|---|" + "---|" * (len(ks) + 1))
    for t in TASKS:
        mine = {r["kitchen"]: r for r in rs if r["task"] == t}
        if mine:
            print(f"| {t} | " + " | ".join(cell(mine.get(k)) for k in ks) + f" | {sum(bool(r.get('held_s')) for r in mine.values())}/{len(mine)} |")
    print()


for k, rs in kind.items():
    print(f"## {k}: {sum(bool(r.get('held_s')) for r in rs)} of {len(rs)} held\n")
    grid([r for r in rs if r["task"]])

print("## the same trial again\n\n| Trial | runs |\n|---|---|")
same = defaultdict(list)
for k in ("map", "rep2", "rep3"):
    for r in kind[k]:
        if "score" in r:
            same[(r["kitchen"], r["task"])].append(r)
flips = pairs = 0
moved = []
for (k, t), rs in sorted(same.items()):
    if len(rs) > 1:
        print(f"| K{k} {t} | " + ", ".join(f"{r['held_s']:.1f}" if r["held_s"] else "no" for r in rs) + " |")
        for i, a in enumerate(rs):
            for b in rs[i + 1:]:
                pairs += 1
                flips += bool(a["held_s"]) != bool(b["held_s"])
                if a["held_s"] and b["held_s"]:
                    moved.append(abs(a["held_s"] - b["held_s"]))
if pairs:
    print(f"\n{flips} of {pairs} pairs flipped; seconds between two holds: median {st.median(moved):.1f}, worst {max(moved):.1f}")

new = [r for r in kind["map"] if r.get("receipt") and r["cap_s"] == 150]
for name, rs in (("held", [r for r in new if r["held_s"]]), ("missed", [r for r in new if not r["held_s"]])):
    if rs:
        print(f"cost, {name}: {len(rs)} trials, mean {st.mean(r['total_s'] for r in rs):.0f} s of wall time, {st.mean(r['receipt']['sim_hz'] for r in rs):.0f} ticks/s")
