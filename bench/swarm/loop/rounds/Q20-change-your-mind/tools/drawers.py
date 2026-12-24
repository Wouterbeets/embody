#!/usr/bin/env python3
"""The target of each practice kitchen's OpenDrawer scene, and its neighbours. No body. Usage: drawers.py SEED[,SEED] KITCHEN...   (other pools are refused)"""
import json, os, sys
from pathlib import Path
os.environ.setdefault("MUJOCO_GL", "egl")
EMBODY = os.environ.get("EMBODY", "/home/user/embody")
sys.path[:0] = [EMBODY + "/bench/robocasa", str(Path(__file__).resolve().parents[2] / "Q13-kitchen-track/candidate/kitchen")]
import play
seeds, kitchens = [int(s) for s in sys.argv[1].split(",")], [int(k) for k in sys.argv[2:]]
assert set(kitchens) <= set(play.PRACTICE), "not a practice kitchen"
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import numpy as np, robosuite, world
for k in kitchens:
    for seed in seeds:
        env = err = None
        for a in range(4):
            try:
                env = robosuite.make("OpenDrawer", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=True, use_camera_obs=False,
                    ignore_done=True, control_freq=world.CTRL_HZ, layout_ids=k, style_ids=k, seed=seed + a, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
                env.reset(); break
            except Exception as e:
                err, env = e, None
        if env is None:
            print(json.dumps(dict(kitchen=k, seed=seed, error=str(err)[:200])), flush=True); continue
        m, d, f = env.sim.model._model, env.sim.data._data, env.drawer
        grips = {}
        for g in range(m.ngeom):
            b = m.body(m.geom_bodyid[g]).name
            if "handle" in b and m.geom_contype[g] | m.geom_conaffinity[g] and m.body(m.geom_bodyid[g]).name:
                p = m.body(m.body_parentid[m.geom_bodyid[g]]).name
                grips.setdefault(b, []).append(g)
        def box(gs):
            lo, hi = np.full(3, 9.), np.full(3, -9.)
            for g in gs:
                c, h = m.geom_aabb[g][:3], m.geom_aabb[g][3:]
                R = d.geom_xmat[g].reshape(3, 3); x = d.geom_xpos[g] + R @ c; e = np.abs(R) @ h
                lo, hi = np.minimum(lo, x - e), np.maximum(hi, x + e)
            return (lo + hi) / 2, hi - lo
        mine = [b for b in grips if b.startswith(f.naming_prefix)]
        if not mine:
            print(json.dumps(dict(kitchen=k, seed=seed, drawer=f.name, error="no handle found")), flush=True); env.close(); continue
        c, size = box(grips[mine[0]])
        near = []
        for b, gs in grips.items():
            if b not in mine and "drawer" in b.lower() or b not in mine and "door" in b.lower():
                q, _ = box(gs); r = q - c
                if np.linalg.norm(r) < .9: near.append([b[-40:], *[round(float(v), 2) for v in r]])
        near.sort(key=lambda n: np.linalg.norm(n[1:]))
        print(json.dumps(dict(kitchen=k, seed=seed, drawer=f.name, kind=type(f).__name__, lang=env.get_ep_meta().get("lang"), handle=[round(float(v), 3) for v in c], size=[round(float(v), 3) for v in size], near=near[:4], attempt=a)), flush=True)
        env.close()
