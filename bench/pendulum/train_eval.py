#!/usr/bin/env python3
"""Black-box training evaluator for Cart Double/Triple Inverted Pendulum (seeds 1..6)."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world

TRAIN_SEEDS = list(range(1, 13))


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--links", type=int, choices=range(2, 21), default=2)
    p.add_argument("--plant", choices=sorted(world.PLANTS), default="ladder")
    p.add_argument("--regime", choices=["nominal", "shove"], default="nominal")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--pert-scale", type=float, default=1.0)
    p.add_argument("--all", action="store_true")
    p.add_argument("--cmd", required=True)
    p.add_argument("--log", default="")
    a = p.parse_args()

    if a.all:
        seeds = TRAIN_SEEDS[:6] if a.links <= 5 else TRAIN_SEEDS
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(seeds)) as ex:
            futs = [
                ex.submit(world.run_eval, a.cmd, a.links, s, a.steps, a.regime, None, None, 1.5 if (a.links >= 6 and s > 6) else a.pert_scale, a.plant)
                for s in seeds
            ]
            res = [f.result() for f in futs]
        solved = sum(1 for r in res if r["solved"])
        oobs = sum(1 for r in res if r["oob"])
        out = {
            "links": a.links,
            "regime": a.regime,
            "solved": f"{solved}/{len(res)}",
            "oobs": oobs,
            "mean_upright_s": round(statistics.mean(r["upright_s"] for r in res), 3),
            "mean_max_streak_s": round(statistics.mean(r["max_streak_s"] for r in res), 3),
            "mean_score": round(statistics.mean(r["score"] for r in res), 2),
            "p50_us": round(statistics.median(r["ctrl_p50_us"] for r in res), 2),
            "per_seed": res,
        }
        print(json.dumps(out, indent=2))
        return 0

    if a.seed not in TRAIN_SEEDS:
        sys.stderr.write(f"error: training seed must be in {TRAIN_SEEDS}\n")
        return 2
    res = world.run_eval(a.cmd, a.links, a.seed, a.steps, a.regime, a.log or None, pert_scale=a.pert_scale, plant=a.plant)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
