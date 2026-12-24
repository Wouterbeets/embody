"""Record running states of the sprint policy at many speeds: the starts for the running jumps."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "kit")]
import numpy as np

from g1 import Lane
from ppo import Policy


def main(count=64, seconds=8, keep=3000):
    e, pi = Lane(count, 11), Policy(HERE / "sprint.npz")
    rows, ok = [], np.ones(count, bool)
    want = np.linspace(3, 8.5, count)
    for t in range(seconds * 50):
        type(e).SPEED = want
        e.command()
        e.step(pi(e.obs()))
        ok &= ~e.fallen()
        if t > 75 and t % 3 == 0:
            for i in np.flatnonzero(ok):
                rows.append((i, t, e.qpos[i].copy(), e.qvel[i].copy(), e.last[i].copy(), e.phase[i], e.rate[i]))
    alive = {i for i in range(count) if ok[i]}                       # only runs that never fell
    rows = [r for r in rows if r[0] in alive]
    pick = np.random.default_rng(0).choice(len(rows), min(keep, len(rows)), replace=False)
    out = {k: np.array([rows[j][n] for j in pick], np.float32) for k, n in (("qpos", 2), ("qvel", 3), ("last", 4), ("phase", 5), ("rate", 6))}
    np.savez_compressed(HERE / "bank.npz", **out)
    print(len(alive), "of", count, "runs;", len(pick), "states; speed", np.percentile(out["qvel"][:, 0], [0, 10, 50, 90, 100]).round(2))


if __name__ == "__main__":
    main()
