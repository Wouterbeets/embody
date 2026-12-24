import math

import mujoco
import numpy as np
import world
from scipy.spatial.transform import Rotation

LIE_BACK, LIE_Z, CLEAR = 0.45, 0.18, 0.003
_after_reset = world.RoboCasaG1World._after_reset


def _depth(m, d, robot, floor):
    worst = 0.0
    for i in range(d.ncon):
        c = d.contact[i]
        if robot[c.geom1] != robot[c.geom2] and not floor[c.geom1] and not floor[c.geom2]:
            worst = max(worst, -c.dist)
    return worst


def _reachable(m, d, robot, a, b):
    step = np.array([b[0] - a[0], b[1] - a[1], 0.0])
    dist = float(np.linalg.norm(step))
    if dist < 1e-6:
        return True
    hit = np.array([-1], dtype=np.int32)
    for z in (0.25, 0.6):
        p, left = np.array([a[0], a[1], z]), dist
        for _ in range(12):
            r = mujoco.mj_ray(m, d, p, step / dist, None, 1, -1, hit)
            if r < 0 or r > left:
                break
            if not robot[hit[0]]:
                return False
            p, left = p + step / dist * (r + 0.02), left - r - 0.02
    return True


def find_open_floor(w):
    m, d = w.env.sim.model._model, w.env.sim.data._data
    mm = w.env.robots[0].composite_controller.mmap
    bq, qa = mm["base_qpos_adr"], mm["qpos_adr"]
    keep, vel = d.qpos.copy(), d.qvel.copy()
    names = [m.body(b).name for b in m.geom_bodyid]
    robot = np.array([n.startswith(("robot0_", "gripper0_")) for n in names])
    floor = np.array([n == "floor_room_main" or m.geom(g).name.startswith("floor_room_") for g, n in enumerate(names)])
    p0, q0 = keep[bq:bq + 3].copy(), keep[bq + 3:bq + 7].copy()
    stand = Rotation.from_quat(q0[[1, 2, 3, 0]])
    tries = [(0.0, 0.0, 0.0)] + [(r, a * math.pi / 8, y) for r in np.arange(0.1, 1.65, 0.1) for y in (0.0, math.pi / 2, -math.pi / 2, math.pi) for a in range(16)]
    best = None
    for r, a, y in tries:
        turned = Rotation.from_euler("z", y) * stand
        xy = p0[:2] + r * np.array([math.cos(a), math.sin(a)])
        lie = xy + turned.apply([-LIE_BACK, 0.0, 0.0])[:2]
        q = (turned * Rotation.from_euler("y", -math.pi / 2)).as_quat()
        d.qpos[bq:bq + 3] = [*lie, LIE_Z]
        d.qpos[bq + 3:bq + 7] = q[[3, 0, 1, 2]]
        d.qpos[qa] = 0.0
        mujoco.mj_forward(m, d)
        depth = _depth(m, d, robot, floor)
        if depth <= CLEAR and _reachable(m, d, robot, p0, lie):
            best = (xy, turned, (r, a, y))
            break
    d.qpos[:], d.qvel[:] = keep, vel
    if best is not None and best[2][0] > 0:
        d.qpos[bq:bq + 2] = best[0]
        t = best[1].as_quat()
        d.qpos[bq + 3:bq + 7] = t[[3, 0, 1, 2]]
    mujoco.mj_forward(m, d)
    w.spawn_moved = None if best is None else round(float(best[2][0]), 2)
    if best is None:
        print("[spawn] no open floor found near the task", flush=True)


def after_reset(self):
    find_open_floor(self)
    return _after_reset(self)


world.RoboCasaG1World._after_reset = after_reset
