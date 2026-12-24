"""The mirror maps are involutions and the tied network really is symmetric (inputs in raw units, symmetric normaliser)."""
import sys, re; sys.path.insert(0, "../kit/rig")
import numpy as np, torch, torch.nn as nn
from common import *
src = open("train.py").read(); exec(src[src.index("class Sym"):src.index("NC = NOBS + 6")])
assert (OP[OP] == np.arange(NOBS)).all() and (OS * OS[OP] == 1).all() and (JP[JP] == np.arange(29)).all() and (JS * JS[JP] == 1).all()
assert np.allclose(NOM[JP] * JS, NOM) and np.allclose(SCALE[JP], SCALE) 
T = lambda x: torch.as_tensor(x, dtype=torch.float32)
n = Sym(torch.as_tensor(OP), T(OS), torch.as_tensor(JP), T(JS)); n.c.data.normal_(); [b.data.normal_() for b in n.b]
x = torch.randn(64, NOBS); mx = x[:, OP] * T(OS)
assert torch.allclose(n(mx), n(x)[:, JP] * T(JS), atol=1e-5); print("symmetric to", (n(mx) - n(x)[:, JP] * T(JS)).abs().max().item())
v = Sym(torch.as_tensor(OP), T(OS)); assert torch.allclose(v(mx), v(x), atol=1e-5)
# the physical mirror of a pose must have mirrored foot positions
import mujoco; from batch import train_model
m = train_model(); d = mujoco.MjData(m); q = np.random.default_rng(0).normal(0, .3, 29); p = []
for qq in (q, q[JP] * JS):
    d.qpos[:] = 0; d.qpos[3] = 1; d.qpos[7:] = qq; mujoco.mj_kinematics(m, d); p.append([d.body(f"robot0_{s}_ankle_roll_link").xpos.copy() for s in ("left", "right")] + [d.geom(f"gripper0_{s}_g4_col").xpos.copy() for s in ("left", "right")])
p = np.array(p); assert np.allclose(p[1][[1, 0, 3, 2]] * [1, -1, 1], p[0], atol=2e-3), p; print("poses mirror")
