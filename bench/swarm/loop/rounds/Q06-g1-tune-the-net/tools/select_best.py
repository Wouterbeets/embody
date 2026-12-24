"""Score points of a search on full 22 s episodes it never played, against the champion on the same episodes.

    select_best.py SPACE RUN_DIR [--start FOLDER] [--seeds 900100 24] [--at GEN ...] [--save FOLDER]

Without --at: the last centre, the mean of the last 16 centres, and three earlier centres. --save writes the best as a network.
"""
import argparse
from pathlib import Path

import numpy as np

from es import SPACES
from fast import FAMILIES, KIT, Net, Pool, full_result, scenarios


def table(nets, seeds, pool):
    """Paired results of several networks against the champion: {name: (gain, se, by family, guards)}."""
    bank = scenarios(FAMILIES, seeds)
    fam, eps = np.array([s.family for s in bank]), [s.episode() for s in bank]
    nets = {"champion": Net(), **nets}
    structs = {k: n.struct() for k, n in nets.items()}
    rs = pool.map([(s, e) for s in structs.values() for e in eps])
    full = {k: [full_result(r) for r in rs[i * len(eps):(i + 1) * len(eps)]] for i, k in enumerate(nets)}
    score = {k: np.array([r["score"] for r in v]) for k, v in full.items()}
    for k, v in full.items():
        d = score[k] - score["champion"]
        print(f"{k:12s} score {score[k].mean():.4f}  gain {d.mean():+.4f} (se {d.std() / len(d) ** .5:.4f})  "
              + "  ".join(f"{f} {d[fam == f].mean():+.4f}" for f in FAMILIES)
              + f"  falls {sum(r['falls'] for r in v)}  effort {np.mean([r['effort'] for r in v]):.5f}", flush=True)
    return {k: v.mean() for k, v in score.items() if k != "champion"}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("space", choices=SPACES)
    p.add_argument("run", type=Path)
    p.add_argument("--start", default=str(KIT / "champion"))
    p.add_argument("--seeds", type=int, nargs=2, default=[900_100, 24], metavar=("FIRST", "COUNT"))
    p.add_argument("--at", type=int, nargs="*")
    p.add_argument("--save", type=Path)
    a = p.parse_args()
    pool = Pool()
    space, z = SPACES[a.space](Net(a.start), pool), np.load(a.run / "theta.npz")
    path, sigma = z["path"], z["sigma"]
    last = len(path) - 1
    points = {f"gen {g}": path[g] for g in (a.at or sorted({last // 4, last // 2, 3 * last // 4, last}))}
    if not a.at:
        points["tail mean"] = path[-16:].mean(0)
    nets = {k: space.net(t * sigma) for k, t in points.items()}
    got = table(nets, range(a.seeds[0], a.seeds[0] + a.seeds[1]), pool)
    best = max(got, key=got.get)
    print("best:", best)
    if a.save:
        a.save.mkdir(parents=True, exist_ok=True)
        nets[best].save(a.save)
