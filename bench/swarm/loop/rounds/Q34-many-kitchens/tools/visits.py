"""Collect whole-visit results into one table: visits.py RESULTS_DIR OUT.csv"""
import csv
import glob
import json
import os
import re
import sys

rows = []
for path in glob.glob(os.path.join(sys.argv[1], "*.json")):
    name = re.match(r"(.+)-(\w+)-k(\d+)-y(\d+)-s(\d+)-r(\d+)$", os.path.basename(path)[:-5])
    if name:
        body, task, *where = name.groups()
        r = json.load(open(path))
        guards = r.get("guards") or {}
        rows.append([body, task, *map(int, where), r.get("held_s"), guards.get("falls", 0), guards.get("invalid", 0)])
with open(sys.argv[2], "w", newline="") as f:
    out = csv.writer(f)
    out.writerow(["body", "task", "layout", "style", "scene", "play", "held_s", "falls", "invalid"])
    out.writerows(sorted(rows, key=lambda r: (r[1], r[0], *r[2:6])))
