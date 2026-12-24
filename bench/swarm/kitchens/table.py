#!/usr/bin/env python3
"""Prints one table row per receipt. Usage: table.py [FILES]   (default: receipts/*.json)"""
import json, sys
from pathlib import Path

VISITED = {6: "yes, overnight", 54: "yes, twice"}   # kitchens this body was already fixed in
files = [Path(p) for p in sys.argv[1:]] or sorted((Path(__file__).parent / "receipts").glob("*.json"))
rows = sorted((json.loads(f.read_text()) for f in files), key=lambda r: r["layout"])
print("| Kitchen | Visited before | Held | Falls | Invalid ticks | Simulated time | Ended because | Slowest task held | Stopped at |")
print("|---:|---|---:|---:|---:|---:|---|---|---|")
for r in rows:
    prev, took = 0.0, {}
    for name, h in sorted(r["holds"].items(), key=lambda kv: kv[1]["tick"]):
        took[name] = h["tick"] * 0.002 - prev
        prev = h["tick"] * 0.002
    slow = max(took, key=took.get) if took else None
    print(f"| {r['layout']} | {VISITED.get(r['layout'], 'no')} | {r['held']}/{len(r['tasks'])} | {r['falls']} | {r['invalid']} | {r['sim_s']:.0f} s "
          f"| {r['reason']} | {f'{slow}, {took[slow]:.0f} s' if slow else ''} | {r['stuck_on'] or ''} |")
