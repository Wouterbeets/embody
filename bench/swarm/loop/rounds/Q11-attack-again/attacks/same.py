#!/usr/bin/env python3
"""same.py MINE.json RECORD.json...: do trials that both hold agree to the last digit, score and guards?"""
import json
import sys

mine, *others = ({(t["family"], t["seed"]): (t["score"], t["guards"]) for t in json.load(open(p))["trials"]} for p in sys.argv[1:])
for path, other in zip(sys.argv[2:], others):
    both = set(mine) & set(other)
    print(sum(mine[k] == other[k] for k in both), "of", len(both), "shared trials identical:", path.split("/")[-2])
