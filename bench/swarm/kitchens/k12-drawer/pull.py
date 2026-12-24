#!/usr/bin/env python3
"""UNSCORED diagnostic: loads the first scene of a kitchen, names the target drawer, and pulls on it with a plain force, no robot involved.
Usage: MUJOCO_GL=egl $SIM/venv/bin/python pull.py LAYOUT"""
import os, sys, tempfile
from pathlib import Path

E = Path(__file__).resolve().parents[4]
H = E / "bench/kitchen60/harness/fresh60"
sys.path[:0] = [str(E / "bench/robocasa"), str(H), str(H / "kit")]
os.environ.setdefault("MUJOCO_GL", "egl")
os.chdir(tempfile.mkdtemp())
import mujoco
import numpy as np
import robosuite
import world

n = int(sys.argv[1])
env = robosuite.make("OpenDrawer", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=True,
                     use_camera_obs=False, ignore_done=True, control_freq=500, layout_ids=n, style_ids=n, seed=777, generative_textures=None,
                     obj_registries=("objaverse", "lightwheel"))
env.reset()
world.match_base_sim_physics(env.sim.model._model)
m, d = env.sim.model._model, env.sim.data._data
dr = env.drawer
print("target", dr.name, type(dr).__name__, "size", np.round(dr.size, 3), "pos", np.round(dr.pos, 3))
j = next(i for i in range(m.njnt) if m.joint(i).name.startswith(dr.naming_prefix))
adr, dof = m.jnt_qposadr[j], m.jnt_dofadr[j]
print("joint", m.joint(j).name, "range", m.jnt_range[j], "friction", m.dof_frictionloss[dof], "damping", m.dof_damping[dof], "mass", round(float(m.body_subtreemass[m.jnt_bodyid[j]]), 2))
for g in range(m.ngeom):
    if m.geom(g).name.startswith(dr.naming_prefix) and "handle" in m.geom(g).name:
        print("handle", m.geom(g).name, "type", m.geom_type[g], "half size", np.round(m.geom_size[g], 3), "at", np.round(d.geom_xpos[g], 3), "collides", bool(m.geom_contype[g]))
d.qpos[env.robots[0].composite_controller.mmap["base_qpos_adr"]:][:2] += 50        # robot out of the way
s = np.sign(m.jnt_range[j][np.argmax(abs(m.jnt_range[j]))])
q0, v0 = d.qpos.copy(), d.qvel.copy()
for force in (2, 5, 10, 20, 40, 80):
    d.qpos[:], d.qvel[:] = q0, 0
    mujoco.mj_forward(m, d)
    for _ in range(500):
        d.qfrc_applied[:] = 0
        d.qfrc_applied[dof] = s * force
        mujoco.mj_step(m, d)
    hit = {m.body(m.geom_bodyid[a if m.geom_bodyid[b] == m.jnt_bodyid[j] else b]).name for a, b in ((c.geom1, c.geom2) for c in d.contact[:d.ncon]) if m.jnt_bodyid[j] in (m.geom_bodyid[a], m.geom_bodyid[b])}
    print(f"{force} N for 1 s: opened {abs(d.qpos[adr]):.3f} m, touching {sorted(hit) or 'nothing'}")
