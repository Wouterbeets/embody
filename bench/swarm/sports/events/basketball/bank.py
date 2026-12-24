"""Run a stage's policy on the official physics and keep the states it ends in, for the next stage to start from.

    python bank.py catch policy.npz out.npz --n 400 --t 60 110
"""
import argparse
import multiprocessing as mp
import os
import sys
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parents[1] / "kit"), str(HERE)]
import numpy as np
from ppo import Policy


MODEL = os.environ.get("MODEL", "h1_pos_basketball")


def run(job):
    stage, path, n, seed, (t0, t1) = job
    import event, stages
    cls = {"catch": event.Train, "carry": stages.Carry}[stage]
    cls = type("T", (cls,), {"FAST": False, "MODEL": MODEL, **({"CADENCE": 0} if stage == "catch" else {"BANK": os.environ.get("BANK", "/tmp/r/bank_catch.npz")})})
    e, pi = cls(n, seed), Policy(path)
    alive, when, out = np.ones(n, bool), e.rng.integers(t0, t1, n), []
    lost = np.zeros(n, int)
    for t in range(t1):
        e.step(pi(e.obs()))
        dead = e.reward()[1]
        lost[alive & dead] = t
        alive &= ~dead
        for i in np.flatnonzero(alive & (t >= t0) & ((t - when) % 20 == 0)):
            out.append((e.d[i].qpos.copy(), e.d[i].qvel.copy(), e.last[i].copy(), e.side[i]))
    return alive.sum(), out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stage"); ap.add_argument("policy"); ap.add_argument("out")
    ap.add_argument("--n", type=int, default=400); ap.add_argument("--t", type=int, nargs=2, default=[60, 110])
    a = ap.parse_args()
    with mp.Pool(4) as p:
        res = p.map(run, [(a.stage, a.policy, a.n // 4, 77 + s, a.t) for s in range(4)])
    rows = [r for _, o in res for r in o]
    print("still up with the ball at the end", sum(r[0] for r in res) / a.n, "states", len(rows))
    np.savez_compressed(a.out, **{k: np.array([r[j] for r in rows]) for j, k in enumerate(("qpos", "qvel", "last", "side"))})
