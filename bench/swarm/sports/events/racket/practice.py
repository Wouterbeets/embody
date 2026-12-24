"""Batting practice: swing at development pitches, see where the bat really went, and aim off accordingly next time.

    python practice.py --rounds 3 --seeds 100:108          # writes bat_habit.json, which batter.py adds to its aim
"""
import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path

import numpy as np

from bat_referee import HERE, innings
from batter import terms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100:108"); ap.add_argument("--rounds", type=int, default=3); ap.add_argument("--cores", type=int, default=os.cpu_count())
    ap.add_argument("--opts", default="{}"); ap.add_argument("--out", default=str(HERE / "bat_habit.json"))
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":")); opts = {**json.loads(a.opts), "habit": a.out}
    drop = {**json.loads((HERE / "swing.json").read_text()).get("tune", {}), **opts.get("tune", {})}.get("drop", .012)
    W = np.zeros((2, 6))
    with mp.get_context("spawn").Pool(a.cores) as pool:
        for k in range(a.rounds):
            Path(a.out).write_text(json.dumps(W.round(5).tolist()) + "\n")
            res = pool.map(innings, [(s + k * (hi - lo), 10, None, None, opts) for s in range(lo, hi)], chunksize=1)
            rows = [x for r in res for x in r["rows"] if "stray_mm" in x]
            X = np.array([terms(*x["cross"]) for x in rows])
            Y = np.array([x["stray_mm"] for x in rows]) / 1e3 + [0, drop]                    # the bat is meant to pass `drop` under the ball
            D = np.array([x["distance"] for r in res for x in r["rows"]])
            print(f"round {k}: bat strays (ahead, up) median {np.median(np.abs(Y), 0).round(4) * 1e3} mm; fair {np.mean(D > 0):.2f}, mean {D.mean():.1f} m, falls {sum(x['fell'] for r in res for x in r['rows'])}", flush=True)
            w = np.ones(len(X))
            for _ in range(20):
                V = np.linalg.solve(X.T @ (w[:, None] * X) + .3 * np.eye(6), X.T @ (w[:, None] * Y))
                w = 1 / np.maximum(1, np.linalg.norm(Y - X @ V, axis=1) / .02) ** 2
            W = W + .8 * V.T
    Path(a.out).write_text(json.dumps(W.round(5).tolist()) + "\n")


if __name__ == "__main__":
    main()
