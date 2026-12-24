"""Compare points of a get-up search on get-ups it never played.

    select_getup.py RUN_DIR|- FIRST COUNT [--at GEN ...] [--tail N] [--full] [--save FOLDER --pick NAME] [--also NAME=FOLDER]

Prints cost, falls and time down per family against the untouched get-up. --full plays whole 22 s episodes and prints the track's score.
"""
import argparse
import shutil
import sys
from pathlib import Path

import numpy as np

import fast
from fast import CHAMPION, FAMILIES, Net, Pool

sys.path.append(str(fast.HERE.parents[1] / "Q06-g1-tune-the-net" / "tools"))
from es import Motors  # noqa: E402


def table(pool, bank, bodies, full=False):
    """bodies: {name: (get-up struct, walk struct, rules)}; the first is the reference."""
    fam = np.array([s.family for s in bank])
    eps = [s.episode() if full else fast.getup(s) for s in bank]
    jobs = [(up, walk, rules, e) for up, walk, rules in bodies.values() for e in eps]
    rs = list(pool.ex.map(lambda j: pool.one(j[1], j[3], up=j[0], rules=j[2]), jobs))
    out = {}
    for i, name in enumerate(bodies):
        got = rs[i * len(eps):(i + 1) * len(eps)]
        if full:
            f = [fast.full_result(r) for r in got]
            val = np.array([x["score"] for x in f])
            extra = {"falls": np.array([x["falls"] for x in f]), "early falls": np.array([r.falls_floor for r in got]),
                     "stand_s": np.array([x["stand_s"] for x in f]), "effort": np.array([x["effort"] for x in f])}
        else:
            val = -np.array([fast.getup_cost(r) for r in got])
            extra = {"falls": np.array([r.falls for r in got]), "down_s": np.array([(r.t - r.up_ticks) * .002 for r in got]),
                     "not up": np.array([not r.stand_end for r in got]), "effort": np.array([r.effort_sum * .002 for r in got])}
        out[name] = val, extra
        d = val - next(iter(out.values()))[0]
        print(f"{name:14s} {'score' if full else 'cost'} {abs(val.mean()):.4f} gain {d.mean():+.4f} (se {d.std() / len(d) ** .5:.4f}) "
              + " ".join(f"{f} {d[fam == f].mean():+.3f}" for f in FAMILIES))
        for k, v in extra.items():
            how = np.sum if k in ("falls", "early falls", "not up") else np.mean
            print(f"      {k:11s} {how(v):8.4g} | " + " ".join(f"{f} {how(v[fam == f]):.3g}" for f in FAMILIES))
        sys.stdout.flush()
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("run")
    p.add_argument("first", type=int)
    p.add_argument("count", type=int)
    p.add_argument("--at", type=int, nargs="*", default=[])
    p.add_argument("--tail", type=int, default=0)
    p.add_argument("--start", default=str(CHAMPION))
    p.add_argument("--full", action="store_true")
    p.add_argument("--save", type=Path)
    p.add_argument("--pick")
    p.add_argument("--also", nargs="*", default=[])
    a = p.parse_args()
    pool, nets = Pool(), {"untouched": Net(name="getup_policy")}
    if a.run != "-":
        z = np.load(Path(a.run) / "theta.npz")
        space, path, sigma = Motors(Net(a.start, "getup_policy"), pool), z["path"], z["sigma"]
        for g in a.at:
            nets[f"gen {g}"] = space.net(path[g] * sigma)
        if a.tail:
            nets[f"tail {a.tail}"] = space.net(path[-a.tail:].mean(0) * sigma)
    for x in a.also:
        k, f = x.split("=", 1)
        nets[k] = Net(f, "getup_policy")
    table(pool, fast.bank(FAMILIES, range(a.first, a.first + a.count)), {k: (n.struct(), fast.WALK, fast.CHAMPION_RULES) for k, n in nets.items()}, a.full)
    if a.save:
        a.save.mkdir(parents=True, exist_ok=True)
        nets[a.pick].save(a.save, "getup_policy")
