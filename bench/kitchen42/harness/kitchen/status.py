#!/usr/bin/env python3
"""Offline audit for 500 Hz KitchenCasa Neon RSI run (text only)."""
import collections
import json
import os
import sys
import time
from pathlib import Path

CTRL_HZ = 500.0
os.chdir(Path(__file__).resolve().parent)
print(time.strftime("%F %T %Z"))

wpath = Path("world_summary.json") if Path("world_summary.json").exists() else Path("world_live.json")
if wpath.exists():
    world = json.loads(wpath.read_text())
    print("world", {k: world.get(k) for k in ("wall_s", "ticks", "cmds", "actual_hz", "valid_pct", "max_pelvis_z", "max_upright_s", "rollback_ticks", "score", "task")})
else:
    print("world: not started yet")

spath = Path("view/status.json")
if spath.exists():
    print("control", json.loads(spath.read_text()))

visits = sorted(Path("private").glob("v[0-9]*.jsonl"))
archives = sorted(Path("archive").glob("r*"))
diffs = sorted(Path("private").glob("r*.diff"))
sub_edited = {"embody.py": [], "self.py": [], "servo.py": []}
for dp in diffs:
    txt = dp.read_text(errors="replace")
    rev = dp.stem
    for fname in sub_edited:
        if f"+++ {rev}/{fname}" in txt:
            sub_edited[fname].append(rev)
print(f"visits={len(visits)} archives={len(archives)} diffs={len(diffs)} substrate_edits={ {k: len(v) for k, v in sub_edited.items()} }")
for fname, revs in sub_edited.items():
    if revs:
        print(f"  {fname}: {', '.join(revs[-10:])}")

vmeta = Path("private/visits.jsonl")
if vmeta.exists():
    rows = [json.loads(ln) for ln in vmeta.read_text().splitlines() if ln.strip()]
    for r in rows[-5:]:
        print("  visit:", r)

for f in visits[-2:]:
    stats = collections.Counter()
    for line in f.open(errors="replace"):
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        stats[r.get("type", "other")] += 1
    print(f.name, dict(stats))

print("state_files", [(p.name, round(p.stat().st_size / (1024 * 1024), 3)) for p in sorted(Path("state").iterdir()) if p.is_file()])
print("checkpoints", [(p.name, p.stat().st_size) for p in sorted(Path("work").glob("*.bin")) if not p.is_symlink()])
if "--quick" in sys.argv:
    sys.exit(0)

if not (Path("private/contacts.tsv").exists() and Path("private/metrics.tsv").exists()):
    print("contact/metrics logs missing")
    sys.exit(0)

# Strict feet-only unsupported standing proxy at 500 Hz.
revstats = {}
last = -1
streak = 0
free = 0
best = 0
span = None
unmatched = 0
covered = 0
with open("private/contacts.tsv") as stream, open("private/metrics.tsv") as obs:
    lines = iter(stream)
    c = next(lines, "").split()
    for line in obs:
        a = line.split()
        if len(a) != 12:
            continue
        tick = int(a[0])
        rev = a[2]
        z = float(a[4])
        up = float(a[5])
        valid = a[6] == "1"
        while len(c) == 7 and int(c[0]) < tick:
            c = next(lines, "").split()
        if len(c) != 7 or int(c[0]) != tick:
            unmatched += 1
            continue
        left, right, otherfoot, nonfoot = map(float, c[2:6])
        covered += 1
        ok = valid and c[1] == "1" and z >= 0.65 and up >= 0.85 and min(left, right) >= 20 and left + right >= 150 and otherfoot + nonfoot < 5
        if tick != last + 1:
            free = 0
        free = free + 1 if ok else 0
        if free > best:
            best = free
            span = (tick - best + 1, tick, rev)
        if rev not in revstats:
            streak = 0
            revstats[rev] = [tick, 0, 0, 0.0, 0.0, 0.0, 0]
        row = revstats[rev]
        row[1] += 1
        row[2] += int(not valid)
        row[3] = max(row[3], z if valid else 0.0)
        row[4] = max(row[4], int(a[9]) / CTRL_HZ)
        streak = (streak + 1 if tick == last + 1 else 1) if ok else 0
        last = tick
        row[5] = max(row[5], streak / CTRL_HZ)
        row[6] += int(ok)

print(f"contact-matched={covered} missing={unmatched} longest_strict_feet_only_s={best/CTRL_HZ:.3f} span={span}")
print("revision first_tick ticks invalid peak_z native_streak_s feet_only_best_s feet_only_ticks")
for n in list(revstats)[-10:]:
    print(n, *revstats[n])
