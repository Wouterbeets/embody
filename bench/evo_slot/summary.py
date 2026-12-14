import json
import sys
from pathlib import Path
from statistics import mean

from run import ARMS


def report(data):
    print(data["model"])
    runs = data["runs"]
    seeds = sorted({r["seed"] for r in runs})
    for seed in seeds:
        batch = [r for r in runs if r["seed"] == seed]
        if sorted(r["arm"] for r in batch) != sorted(ARMS):
            raise ValueError(f"unpaired trial {seed}")
        for i in range(4):
            if len({r["phases"][i]["offered"] for r in batch}) != 1:
                raise ValueError(f"unpaired traffic {seed}")
    print(
        "arm seed normal drift shock fault overall p95_ms misses shock80 fault80 repair wakes USD wall_s"
    )
    for arm in ARMS:
        rows = sorted((r for r in runs if r["arm"] == arm), key=lambda r: r["seed"])
        for group in [[r] for r in rows] + ([rows] if len(rows) > 1 else []):
            totals = [r["overall"] for r in group]
            wakes = [w for r in group for w in r["wakes"]]
            cost = (
                None
                if any(w["cost"] is None for w in wakes)
                else sum(w["cost"] for w in wakes)
            )
            columns = [[r["phases"][i] for r in group] for i in range(4)]
            print(
                arm,
                group[0]["seed"] if len(group) == 1 else "mean",
                *(f"{mean(p['score'] for p in col):.4f}" for col in columns + [totals]),
                mean(p["p95_ms"] for p in totals),
                sum(p["misses"] for p in totals),
                *[[p["recovery"] for p in col] for col in columns[2:]],
                [r["repair"] for r in group],
                len(wakes),
                cost,
                round(sum(w["seconds"] for w in wakes), 2),
            )
        print(
            "offered, rejects, errors:",
            *(
                sum(r["overall"][key] for r in rows)
                for key in ("offered", "rejected", "errors")
            ),
        )


if __name__ == "__main__":
    report(json.loads(Path(sys.argv[1]).read_text()))
