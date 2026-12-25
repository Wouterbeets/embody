#!/usr/bin/env python3
"""How big the wall-cabinet doors are, without a body or a camera: sizes.py SCENE LAYOUT:STYLE ... -> one JSON line per kitchen. Tuning doors and plain practice kitchens only.
For each door: width, handle to hinge, height of the handle's middle, of the door's lower edge and of the first thing below that edge (m)."""
import json
import os
import sys

os.environ.setdefault("MUJOCO_GL", "egl")
import split  # noqa: E402

EMBODY = os.environ.get("EMBODY", "/home/user/embody")
sys.path[:0] = [EMBODY + "/bench/robocasa"]
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
import robosuite  # noqa: E402
import world  # noqa: E402
import yaml  # noqa: E402

yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
scene = int(sys.argv[1])
for pair in sys.argv[2:]:
    k, y = map(int, pair.split(":"))
    assert {k, y} <= set(split.FREE) and (k == y or k not in split.CLOSED["layouts"] or y not in split.CLOSED["styles"]), "not a tuning door"
    env = err = None
    for a in range(4):                                      # world.py retries the same kitchen with the next seed
        try:
            env = robosuite.make("OpenCabinet", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=False, use_camera_obs=False, ignore_done=True,
                                 control_freq=world.CTRL_HZ, layout_ids=k, style_ids=y, seed=scene + a, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
            env.reset(); break
        except Exception as e:
            err, env = e, None
    if env is None:
        print(json.dumps(dict(layout=k, style=y, error=str(err)[:200])), flush=True); continue
    m, d, f = env.sim.model._model, env.sim.data._data, env.fxtr
    doors = []
    for i in (i for i in range(m.njnt) if m.joint(i).name in f.door_joint_names):
        body = m.jnt_bodyid[i]; geoms = [g for g in range(m.ngeom) if m.body_weldid[m.geom_bodyid[g]] == m.body_weldid[body]]
        slab = max((g for g in geoms if m.geom_type[g] == 6 and m.geom_contype[g]), key=lambda g: np.prod(m.geom_size[g][[0, 2]]))
        names = [g for g in geoms if "handle" in m.geom(g).name]
        handle = d.geom_xpos[names].mean(0) if names else np.full(3, np.nan)
        low = d.geom_xpos[slab] - [0, 0, m.geom_size[slab][2]]
        hit = np.zeros(1, np.int32); out = d.geom_xmat[slab].reshape(3, 3)[:, 1] * m.geom_size[slab][1]
        gap = mujoco.mj_ray(m, d, low - [0, 0, 0.005], np.array([0.0, 0.0, -1.0]), None, 1, body, hit)
        doors.append(dict(opens="ccw" if m.jnt_range[i][1] > 0 else "cw", width=round(2 * float(m.geom_size[slab][0]), 3), hinge_to_handle=round(float(np.linalg.norm(handle[:2] - d.xanchor[i][:2])), 3),
                          handle_z=round(float(handle[2]), 3), edge_z=round(float(low[2]), 3), free_below=round(float(gap), 3), below=m.body(m.geom_bodyid[hit[0]]).name[-40:] if hit[0] >= 0 else None))
    print(json.dumps(dict(layout=k, style=y, scene=scene + a, doors=doors)), flush=True)
    env.close()
