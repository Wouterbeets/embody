"""Moved boxes must act exactly like boxes compiled in place."""
import sys; sys.path.insert(0, "../kit/rig")
import numpy as np; from starts import *
from g1_world import World, build_model
bx = PARK.copy(); bx[2] = [1.06, 0, .45]; bx[0] = [0, .65, .45]
a = World(build_model([(*p, *h) for p, h in zip(bx, HALF)])); a.reset_floor(); w = world(PARK); w.reset_floor(); w = world(bx); w.reset_floor()
assert np.abs(a.d.qpos - w.d.qpos).max() < 1e-6, np.abs(a.d.qpos - w.d.qpos).max(); assert a.d.xpos[a.track[2]][0] < .72; print("moved boxes collide like fixed ones")
