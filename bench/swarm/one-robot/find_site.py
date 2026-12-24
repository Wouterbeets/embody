"""Where in a kitchen is there room to shoot? Prints a sites.json entry, or null: a spot with .8 m clear all around (an arm swings there), 2.3 m of free lane, a hoop out of the way.

    MUJOCO_GL=egl python find_site.py LAYOUT [SEED]
"""
import json
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "robocasa"), str(HERE)]
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import mujoco
import numpy as np
import robosuite
import world
import house

FAR, STEP = 2.3, .1
L, seed = int(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 777
house.House.hoop = dict(pos=(40., 40.))
env = robosuite.make("House", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=False, use_camera_obs=False, ignore_done=True,
                     control_freq=50, layout_ids=L, style_ids=L, seed=seed, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
env.reset()
m, d = env.sim.model._model, env.sim.data._data
if (env.layout_id, None in env.places.values()) != (L, False):
    print(json.dumps({str(L): None}), "no place for", [j for j, p in env.places.items() if p is None]); sys.exit()
P = np.array([p[:2] for p in env.places.values()])
root = m.body("robot0_pelvis").id
d.qpos[int(m.jnt_qposadr[m.body_jntadr[root]]):][:3] = [40, 45, 1]; mujoco.mj_forward(m, d)       # the robot itself is not furniture
xs, ys = (np.arange(P[:, k].min() - 7, P[:, k].max() + 7, STEP) for k in (0, 1))       # well past the walls: outside there is no floor
free = np.zeros((len(xs), len(ys)), bool); gid = np.array([-1], np.int32); grp = np.array([1, 0, 0, 0, 0, 0], np.uint8)
for i, x in enumerate(xs):
    for j, y in enumerate(ys):
        h = mujoco.mj_ray(m, d, np.array([x, y, 2.4]), np.array([0, 0, -1.]), grp, 1, -1, gid)
        free[i, j] = 0 <= h and 2.4 - h < .03
for g in range(m.ngeom):                                       # walls are thinner than the grid
    if m.body(m.geom_bodyid[g]).name.startswith("wall") and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX:
        c, e = d.geom_xpos[g][:2], np.abs(d.geom_xmat[g].reshape(3, 3) @ np.diag(m.geom_size[g])).sum(1)[:2] + STEP / 2
        free[np.ix_(np.abs(xs - c[0]) <= e[0], np.abs(ys - c[1]) <= e[1])] = False
blocked = np.argwhere(~free) * STEP + [xs[0], ys[0]]
gap = lambda p: np.min(np.linalg.norm(blocked - p, axis=1))
best = None
for x in xs[::2]:
    for y in ys[::2]:
        if gap((x, y)) < .8: continue
        for a in (0, math.pi / 2, math.pi, -math.pi / 2):
            u = np.array([math.cos(a), math.sin(a)]); hoop = np.array([x, y]) + FAR * u
            if min(gap(hoop), gap(hoop + .35 * u)) < .3 or np.linalg.norm(P - hoop, axis=1).min() < .75 or np.linalg.norm(P - hoop - .37 * u, axis=1).min() < .75: continue
            if min(gap(np.array([x, y]) + k * u) for k in np.arange(.2, 2.2, .2)) < .35: continue
            # the walks between the jobs should not run through the hoop
            worst = min(np.linalg.norm(p + np.clip(np.dot(hoop - p, q - p) / max(1e-6, np.dot(q - p, q - p)), 0, 1) * (q - p) - hoop) for p in P for q in P)
            s = min(1., worst) + .5 * min(1.2, gap((x, y)))
            if best is None or s > best[0]:
                best = s, dict(hoop=[round(float(hoop[0]), 2), round(float(hoop[1]), 2), round((a + math.pi + math.pi) % (2 * math.pi) - math.pi, 4)], spot=[round(float(x), 2), round(float(y), 2), round(a, 4)])
print(json.dumps({str(L): best and best[1]}), best and round(float(best[0]), 2))
