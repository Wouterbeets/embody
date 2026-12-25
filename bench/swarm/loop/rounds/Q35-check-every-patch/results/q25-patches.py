#!/usr/bin/env python3
"""Table: what the command said about five Q25 patches (q25-patches.jsonl), beside the loss Q25 measured on other trials."""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "Q25-how-patchable/results"
plan = json.loads((OLD / "main.json").read_text())
got = {(t["name"], t["case"], t["seed"]): t["score"] for t in map(json.loads, (OLD / "main-trials.jsonl").read_text().splitlines())}
print("| Patch | Case | Loss in Q25, trials | Loss here, trials | Verdict |\n|---|---|---:|---:|---|")
for line in map(json.loads, (HERE / "q25-patches.jsonl").read_text().splitlines()):
    name = line["name"]
    who, stage = name.rsplit("-", 1)
    parent = plan["bodies"][name]["body"] if stage == "0" else f"{who}-{int(stage) - 1}"
    for case, r in line["got"].items():
        case = {"clean": "plain"}.get(case, case)
        old = [got[parent, case, s] - got[name, case, s] for s in plan["seeds"][case]]
        print(f"| {name} | {case} | {statistics.fmean(old):+.3f}, {len(old)} | {r['loss']:+.3f}, {r['trials']} | {r['verdict']} |")
