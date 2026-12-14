#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from statistics import fmean


CONTROLS = {"oracle", "monolithic", "periodic"}


def summarize(rows):
    def latency(key):
        times = [row[key] for row in rows]
        return round(fmean(times)) if min(times) >= 0 else -1

    return {
        "score": fmean(row["score"] for row in rows),
        "us_per_tick": fmean(row["us_per_tick"] for row in rows),
        "recovery_ticks": latency("recovery_ticks"),
        "half_ticks": latency("half_ticks"),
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
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--bridge-only", action="store_true")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    with tempfile.TemporaryDirectory() as folder:
        overlay = Path(folder) / "overlay.json"
        raw = Path(folder) / "raw.json"
        overlay.write_text(json.dumps({"Replace": {
            str(root / "hydra_test.go"): str(here / "testdata/bridge_test.go")}}))
        cmd = ["go", "test", "-tags", "embody_field", "-overlay", str(overlay), "-count=1"]
        if args.bridge_only:
            subprocess.run(cmd + ["-race", "-run", "^TestHydra(Ledger|Field)$", "."], cwd=root, check=True)
            return
        subprocess.run(cmd + ["-run", "^TestHydra", "."], cwd=root, check=True,
                       env=dict(os.environ, HYDRA_RESULTS=str(raw), HYDRA_DEV=str(int(args.dev))))
        tiers = [report(rows, args.dev) for rows in json.loads(raw.read_text())]
    for i, tier in enumerate(tiers, 1):
        print(f"Tier {i}: {tier['best_arm']} {tier['best_score']:.5f} wall_proven={tier['wall_proven']}")
        print("   N arm               score      A     B     C     D  T50  T80  us/tick")
        for size, rows in sorted(tier['scales'].items(), key=lambda item: int(item[0])):
            for name, row in rows.items():
                phases = ' '.join(f'{v:.3f}' for v in row['phases'].values())
                print(f"{size:>4} {name:16} {row['score']:.4f} {phases} "
                      f"{row['half_ticks']:4} {row['recovery_ticks']:4} {row['us_per_tick']:8.2f}")
    if args.out:
        result = dict(tiers[0], tier2=tiers[1])
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
