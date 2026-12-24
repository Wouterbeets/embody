#!/usr/bin/env python3
"""Grids on seeds 1000-1009 only; writes frozen.json. calibrate.py BASE_HH FULL_HH"""
import itertools
import json
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from run_bench import HERE, bench

CAL = range(1000, 1010)
T8 = (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)  # safe's want; its value is half of it, as it stays at the prior
T4 = (0.6, 0.7, 0.8, 0.9)
FADE, REARM = (0.5, 0.65, 0.8, 0.9), (40, 80, 120, 160)
# arm: (harness, reflex, grid)
ARMS = {
    "base/blocking-lifetime": ("base", "blocking", dict(safe=T8, within=(1, 2, 3, 4), audit=(1, 8))),
    "base/blocking-recency": ("base", "blocking", dict(safe=(0.7, 0.9), within=(2, 3), audit=(4, 8, 16, 32), epoch=(0, 60, 120, 240), rearm=(100,))),
    "base/visit-lifetime": ("base", "visit", dict(safe=T8)),
    "base/visit-epoch": ("base", "visit", dict(safe=T8, epoch=(15, 25, 40, 60, 80, 120, 160, 240))),
    "base/visit-epoch-rearm": ("base", "visit", dict(safe=T4, epoch=(40, 80, 160, 0), rearm=REARM)),
    "async/nextreceipt-epoch-rearm": ("async", "nextreceipt", dict(safe=T4, epoch=(40, 80, 160, 0), rearm=REARM)),
    "async+contains/lifetime": ("async-contains", "perjob", dict(safe=T8)),
    "async+contains/epoch": ("async-contains", "perjob", dict(safe=T8, epoch=(15, 25, 40, 60, 80, 120, 160, 240))),
    "async+contains/epoch-rearm": ("async-contains", "perjob", dict(safe=T4, epoch=(40, 80, 160, 0), rearm=REARM)),
    "async+contains+fade": ("async-contains-fade", "perjob", dict(safe=T4, fade=FADE, rearm=REARM)),
    "async+contains+fade/no-rearm": ("async-contains-fade", "perjob", dict(safe=T8, fade=FADE)),
    "async+contains+probe": ("async-contains-probe", "perjob", dict(safe=T4, epoch=(40, 80, 160, 0), rearm=REARM, probe=(True,))),
    "fade/visit": ("fade", "visit", dict(safe=T4, fade=FADE, rearm=REARM)),
    "async+fade/nextreceipt": ("async-fade", "nextreceipt", dict(safe=T4, fade=FADE, rearm=REARM)),
    "contains/perjob-blocking": ("contains", "perjob", dict(safe=T4, epoch=(40, 80, 160, 0), rearm=REARM)),
    "contains+fade+probe, one pending": ("full", "perjob_blocking", dict(safe=T4, fade=FADE, rearm=REARM)),
    "full": ("full", "perjob", dict(safe=T4, fade=FADE, rearm=REARM, probe=(True,))),
}


def main(trees, only):
    frozen = HERE / "frozen.json"
    out = json.loads(frozen.read_text()) if frozen.exists() else {"arms": {}}
    with ProcessPoolExecutor(2) as ex:
        for arm, (tree, reflex, grid) in ARMS.items():
            if only and arm not in only:
                continue
            cfgs = [dict(zip(grid, v)) for v in itertools.product(*grid.values())]
            assert len(cfgs) <= 64, arm
            t0, rows = time.time(), []
            for c in cfgs:
                us = [r["U"] for r in bench(f"{trees}/{tree}", reflex, c, CAL, True, ex)]
                rows.append({"params": c, "mean_U": statistics.mean(us), "per_seed": us})
            rows.sort(key=lambda r: -r["mean_U"])
            out["arms"][arm] = {"harness": tree, "reflex": reflex, "n_configs": len(cfgs), **rows[0], "runner_up": rows[1:4]}
            print(f"{arm:34} {rows[0]['mean_U']:8.1f} {rows[0]['params']}  2nd {rows[1]['mean_U']:.1f} median {rows[len(rows)//2]['mean_U']:.1f} ({time.time()-t0:.0f}s)", flush=True)
    frozen.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
