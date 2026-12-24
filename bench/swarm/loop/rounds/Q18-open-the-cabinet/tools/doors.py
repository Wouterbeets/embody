#!/usr/bin/env python3
"""Size of the doors in each practice kitchen's OpenCabinet scene. No body, no physics. Usage: doors.py SEED KITCHEN...   (held-out kitchens are refused)"""
import json, os, sys
os.environ.setdefault("MUJOCO_GL", "egl")
EMBODY = os.environ.get("EMBODY", "/home/user/embody")
sys.path[:0] = [EMBODY + "/bench/robocasa"]
seed, kitchens = int(sys.argv[1]), [int(k) for k in sys.argv[2:]]
assert not [k for k in kitchens if k % 6 == 0], "held out"
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import numpy as np, robosuite, world
for k in kitchens:
    env = err = None
    for a in range(4):          # world.py retries the same kitchen with the next seed
        try:
            env = robosuite.make("OpenCabinet", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=True, use_camera_obs=False,
                ignore_done=True, control_freq=world.CTRL_HZ, layout_ids=k, style_ids=k, seed=seed + a, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
            env.reset(); break
        except Exception as e:
            err, env = e, None
    if env is None:
        print(json.dumps(dict(kitchen=k, seed=seed, error=str(err)[:200])), flush=True); continue
    m, d, f, out = env.sim.model._model, env.sim.data._data, env.fxtr, []
    for i in (i for i in range(m.njnt) if m.joint(i).name in f.door_joint_names):
        n = m.joint(i).name
        side = next((x for x in ("left", "right") if n.endswith(x + "doorhinge")), "")
        hs = [g for g in range(m.ngeom) if (b := m.body(m.geom_bodyid[g]).name).startswith(f.name) and "handle" in b and (side + "_door" in b[len(f.name):] or not side)]
        h = d.geom_xpos[hs].mean(0) if hs else np.full(3, np.nan)
        out.append(dict(side=side or "one", hinge_to_handle=round(float(np.linalg.norm(h[:2] - d.xanchor[i][:2])), 3), z=round(float(h[2]), 3), at=[round(float(v), 3) for v in h], hinge=[round(float(v), 3) for v in d.xanchor[i]],
                        half=[round(float(v), 3) for v in (np.ptp([d.geom_xpos[g] + s * np.abs(d.geom_xmat[g].reshape(3, 3)) @ m.geom_size[g] for g in hs if m.geom_type[g] == 6 for s in (-1, 1)], 0) / 2 if any(m.geom_type[g] == 6 for g in hs) else (0, 0, 0))], opens="ccw" if m.jnt_range[i][1] > 0 else "cw"))
    print(json.dumps(dict(kitchen=k, seed=seed, cabinet=type(f).__name__, attempt=a, doors=out)), flush=True)
    env.close()
