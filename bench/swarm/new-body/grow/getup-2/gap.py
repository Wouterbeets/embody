"""Same start, same network: judged world against training model, for the bench's supine starts."""
import sys, os
import numpy as np
sys.path.insert(0, os.environ.get("RIG", "../kit/rig")); sys.path.insert(0, sys.argv[1])
from g1_world import World; from batch import Batch, SENSORS
from getup import GetUp
import mujoco
b = Batch(1, 1); names = None
for i in range(int(sys.argv[2]) if len(sys.argv) > 2 else 6):
    rng = np.random.default_rng(1000 + i); w = World(); s = w.reset_floor(yaw=i * np.pi / 6)
    if i:
        w.d.qvel[w.va[:29]] = rng.normal(0, 2.0, 29)
        for _ in range(250): s = w.step()
    q0 = np.r_[w.d.qpos[:7], w.d.qpos[w.qa[:29]]]; v0 = np.r_[w.d.qvel[:6], w.d.qvel[w.va[:29]]]
    b.set_state(0, q0, v0); b.sensor[:] = 0
    g, h = GetUp(), GetUp(); tr, pairs = [], {}
    for k in range(75):
        f = {"tick": k * 10, "body": dict(pelvis_pos=b.qpos[0, :3], pelvis_quat=b.qpos[0, 3:7], pelvis_vel=b.qvel[0, :3], pelvis_angvel=b.qvel[0, 3:6], upright=1, foot_fn=b.sensor[0, 6:8]), "motors": dict(q=b.qpos[0, 7:], dq=b.qvel[0, 6:])}
        cb = h.tick(f); cw = g.tick(s); w.command(cw)
        for _ in range(10):
            s = w.step()
            for c in w.d.contact[:w.d.ncon]:
                n = [w.m.body(w.m.geom_bodyid[x]).name.replace("robot0_", "").replace("gripper0_", "") for x in (c.geom1, c.geom2)]
                if "world" not in n and c.dist < 0: pairs[tuple(sorted(n))] = pairs.get(tuple(sorted(n)), 0) + 1
        b.step(np.array([cb["q"][:29]]))
        zb = b.qpos[0]; ub = 1 - 2 * (zb[4] ** 2 + zb[5] ** 2); tr.append((s["body"]["pelvis_pos"][2], zb[2], s["body"]["upright"], ub))
    tr = np.array(tr)
    print(i, "z world", tr[::5, 0].round(2), "\n  z batch", tr[::5, 1].round(2), "\n  up world", tr[::5, 2].round(2), "\n  up batch", tr[::5, 3].round(2))
    print("  self contacts (ticks):", sorted(pairs.items(), key=lambda x: -x[1])[:6])
