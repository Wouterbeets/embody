"""Supine starts with a counter front at the soles, as the kitchens lay the robot. Writes starts_front.npz: states and box centres."""
import os, sys
from multiprocessing import get_context
import numpy as np
sys.path.insert(0, os.environ.get("RIG", "../kit/rig"))


def make(seed):
    from g1_world import World, build_model
    rng = np.random.default_rng(seed); S, B = [], []
    for _ in range(12):
        gap, side = rng.uniform(.69, .92), rng.uniform(-1.3, 1.3)
        w = World(build_model([(gap + .3, side, .45, .3, 1.2, .45)]))
        for j in range(7):
            w.reset_floor(yaw=0 if j == 0 else rng.normal(0, .08), settle=500)
            for k in range(1 if j == 0 else 3):
                if k: w.d.qvel[w.va[:29]] = rng.normal(0, rng.uniform(0, 2), 29)
                for _ in range(0 if not k else int(rng.integers(50, 250))): w.step()
                S.append(np.r_[w.d.qpos[:7], w.d.qpos[w.qa[:29]], w.d.qvel[:6], w.d.qvel[w.va[:29]]]); B.append((gap + .3, side))
    return S, B


if __name__ == "__main__":
    with get_context("spawn").Pool(4) as p: r = p.map(make, range(3000, 3008))
    np.savez("starts_front.npz", s=np.array([x for a, _ in r for x in a]), b=np.array([x for _, b in r for x in b]))
    z = np.load("starts_front.npz"); print(z["s"].shape, np.isfinite(z["s"]).all(), "pelvis to front", np.quantile(z["b"][:, 0] - .3 - z["s"][:, 0], [0, .25, .5, .75, 1]).round(3))
