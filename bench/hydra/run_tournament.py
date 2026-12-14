#!/usr/bin/env python3
import argparse
import json
import subprocess
from pathlib import Path
from statistics import fmean


CONTROLS = {"oracle", "monolithic", "periodic"}


def summarize(rows):
    times = [row["recovery_ticks"] for row in rows]
    return {
        "score": fmean(row["score"] for row in rows),
        "us_per_tick": fmean(row["us_per_tick"] for row in rows),
        "recovery_ticks": round(fmean(times)) if min(times) >= 0 else -1,
        "phases": dict(zip("ABCD", map(fmean, zip(*(row["phases"] for row in rows))))),
        "runs": rows,
    }


def report(raw, dev):
    scales = {size: {name: summarize(rows) for name, rows in runs.items()}
              for size, runs in raw.items()}
    size = max(map(int, scales))
    top = scales[str(size)]
    arms = {k: v for k, v in top.items() if k not in CONTROLS}
    best = max(sorted(arms), key=lambda k: arms[k]["score"])
    winner = arms[best]
    cut = arms["cut"]["score"]
    baseline = (not dev and size >= 1000 and cut < .45 and
                top["monolithic"]["score"] < .45 and top["oracle"]["score"] >= .85)
    return {
        "arms_count": len(arms), "max_reflexes": size, "cut_score": cut,
        "best_arm": best, "best_score": winner["score"],
        "best_recovery_ticks": winner["recovery_ticks"],
        "best_us_per_tick": winner["us_per_tick"],
        "baseline_wall": int(baseline),
        "wall_proven": int(baseline and winner["score"] >= cut + .25),
        "scales": scales, "arms": arms,
        "dev_seeds" if dev else "held_out_seeds": [r["seed"] for r in arms["cut"]["runs"]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    cmd = ["go", "run", "."]
    if args.dev:
        cmd.append("-dev")
    raw = subprocess.check_output(cmd, cwd=Path(__file__).resolve().parent)
    args.out.write_text(json.dumps(report(json.loads(raw), args.dev), indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
