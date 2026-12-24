"""Start states from the judged world: nudged supine (as the bench does), and limp drops from random poses. Writes starts.npz."""
import math, os, sys
from multiprocessing import get_context
import numpy as np
sys.path.insert(0, os.environ.get("RIG", "../kit/rig"))


def make(seed):
    from g1_world import World, QMIN, QMAX, Q_INIT
    rng = np.random.default_rng(seed); w = World(); out = {"supine": [], "fallen": []}
    snap = lambda: np.r_[w.d.qpos[:7], w.d.qpos[w.qa[:29]], w.d.qvel[:6], w.d.qvel[w.va[:29]]]
    for k in range(60):
        w.reset_floor(settle=500)
        w.d.qvel[w.va[:29]] = rng.normal(0, rng.uniform(0, 3), 29)
        for _ in range(int(rng.integers(20, 300))): w.step()
        out["supine"].append(snap())
        quat = rng.normal(size=4); quat /= np.linalg.norm(quat)
        q = Q_INIT.copy(); q[:29] += rng.normal(0, .5, 29); q[29:] = 0
        w._reset(rng.uniform(.5, .9), quat, np.clip(q, QMIN, QMAX)); w.kd[:] = rng.uniform(0, 3)
        for _ in range(int(rng.integers(350, 700))): w.step()
        out["fallen"].append(snap())
    return out


if __name__ == "__main__":
    with get_context("spawn").Pool(4) as p: r = p.map(make, range(2000, 2004))
    np.savez("starts.npz", **{k: np.array([x for o in r for x in o[k]]) for k in ("supine", "fallen")})
    z = np.load("starts.npz")
    for k in z: print(k, z[k].shape, "z", np.quantile(z[k][:, 2], [0, .5, 1]).round(3), "finite", np.isfinite(z[k]).all())
