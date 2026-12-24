#!/usr/bin/env python3
"""Prints one table row per receipt. Usage: table.py [receipts/*.json]"""
import json, sys
from pathlib import Path

files = [Path(p) for p in sys.argv[1:]] or sorted((Path(__file__).parent / "receipts").glob("*.json"))
print("| Kitchen | Held | Falls | Invalid ticks | Simulated time | Ended because | Stopped at |")
print("|---:|---:|---:|---:|---:|---|---|")
for r in sorted((json.loads(f.read_text()) for f in files), key=lambda r: r["layout"]):
    print(f"| {r['layout']} | {r['held']}/{len(r['tasks'])} | {r['falls']} | {r['invalid']} | {r['sim_s']:.0f} s | {r['reason']} | {r['stuck_on'] or ''} |")
