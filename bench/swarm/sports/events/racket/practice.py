"""Batting practice, on development pitches only.

    python practice.py --rounds 3 --seeds 100:108

First it swings at nothing a few hundred times with the contact joints changed at random, and learns how that moves the real
bat (bat_map.json). Then it swings at pitches, sees where the bat really went, and aims off accordingly (bat_habit.json).
"""
import argparse
import json
import multiprocessing as mp
import os
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

from arm import ARM
from bat_referee import HERE, innings
from batter import bends, terms
from rig import Rig
from swing import Batter, Swing


def probe(job):
    """Swings with the contact joints changed at random. Rows: change (8), bat's place (3), its speed, whether the robot fell."""
    seed, n, base, sd, bank = job
    r = Rig("bat", "base"); b, g = Batter(r, base), np.random.default_rng(seed)
    sw = Swing(json.loads((HERE / "swing.json").read_text())["z"])
    lo, hi, at, out = r.lo[ARM], r.hi[ARM], sw.at.copy(), []
    back = np.clip(sw.back, lo + .05, hi - .05)
    for i in range(n):
        sw.at = np.clip((bank[g.integers(len(bank))] if bank is not None else at) + g.normal(0, sd, 8), lo + .03, hi - .03)
        t_c = .002 * g.integers(350, 600)
        b.stand(sw.turn, back)
        path, x = sw.path(t_c, lo, hi), None
        while r.t < t_c + 1.0 and not r.fallen:
            b.tick(r.see(), path, t_c, sw); r.tick()
            if x is None and r.t > t_c - 1e-6:
                x, v = r.d.site_xpos[r.sweet].copy(), np.zeros(6)
            elif x is not None and not v.any():
                v = r.d.site_xpos[r.sweet] - x
        if x is not None:
            out.append(np.r_[sw.at - at, x, np.linalg.norm(v[:3]) / .002, v[0] / .002, r.fallen])
    return np.array(out)


def swings(n=400):
    """The batter's own aims at pitches all over the zone and a little beyond."""
    from batter import PLATE, Hitter
    h, g = Hitter(Rig("bat", "base")), np.random.default_rng(0)
    return [h.aim(PLATE + [0, *g.uniform(-.15, .15, 2)] - np.r_[h.stand_at, h.tune["drop"]])[0] for _ in range(n)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100:108"); ap.add_argument("--rounds", type=int, default=3); ap.add_argument("--cores", type=int, default=os.cpu_count())
    ap.add_argument("--opts", default="{}"); ap.add_argument("--keep", action="store_true"); ap.add_argument("--swings", type=int, default=320); ap.add_argument("--sd", type=float, default=.11)
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split(":")); opts, habit = json.loads(a.opts), HERE / "bat_habit.json"
    drop = opts.get("tune", {}).get("drop", .013)
    opts["tune"] = {**opts.get("tune", {}), "drop": drop}
    W = np.array(json.loads(habit.read_text())) if a.keep else np.zeros((2, 6))
    with mp.get_context("spawn").Pool(a.cores) as pool:
        O, bank = [], None
        for stage, sd in enumerate((a.sd, .04, .04) if a.swings else ()):      # first all around, then around the aims this gives
            if stage:
                bank = np.array(swings(200))
            new = np.concatenate(pool.map(probe, [(k + 100 * stage, a.swings // 8, opts.get("base", str(HERE / "base_bat.npz")), sd, bank) for k in range(8)], chunksize=1))
            O = np.concatenate([O, new]) if stage else new
            X, test, near = bends(O[:, :8]), np.arange(len(O)) % 5 == 0, np.ones(len(O))
            near[:a.swings] = 1 if not stage else .2
            fit = lambda k: np.linalg.solve(X[k].T @ (near[k, None] * X[k]) + np.diag(np.r_[1e-6, np.full(8, 1e-3), np.full(36, 1e-2)]), X[k].T @ (near[k, None] * O[k, 8:11]))
            err = np.abs(O[test, 8:11] - X[test] @ fit(~test))[near[test] == 1]
            M = fit(np.ones(len(O), bool))
            print(f"map: {len(new)} swings, {new[:, 13].mean():.0%} falls, bat {new[:, 11].mean():.1f} m/s, held-out error (x, y, z) median {np.median(err, 0).round(4) * 1e3} mm", flush=True)
            (HERE / "bat_map.json").write_text(json.dumps({"map": M.round(5).tolist(), "speed": round(float(new[:, 12].mean()), 2)}) + "\n")
        for k in range(a.rounds):
            habit.write_text(json.dumps(W.round(5).tolist()) + "\n")
            res = pool.map(innings, [(s + k * (hi - lo), 10, None, None, opts) for s in range(lo, hi)], chunksize=1)
            rows = [x for r in res for x in r["rows"] if "stray_mm" in x]
            X = np.array([terms(*x["cross"]) for x in rows])
            Y = np.array([x["stray_mm"] for x in rows]) / 1e3 + [0, drop]                    # the bat is meant to pass `drop` under the ball
            D = np.array([x["distance"] for r in res for x in r["rows"]])
            print(f"round {k}: bat strays (ahead, up) median {np.median(np.abs(Y), 0).round(4) * 1e3} mm; fair {np.mean(D > 0):.2f}, mean {D.mean():.1f} m, falls {sum(x['fell'] for r in res for x in r['rows'])}", flush=True)
            w = np.ones(len(X))
            for _ in range(20):
                V = np.linalg.solve(X.T @ (w[:, None] * X) + 2 * np.eye(6), X.T @ (w[:, None] * Y))
                w = 1 / np.maximum(1, np.linalg.norm(Y - X @ V, axis=1) / .02) ** 2
            W = W + .7 * V.T
    habit.write_text(json.dumps(W.round(5).tolist()) + "\n")


if __name__ == "__main__":
    main()
