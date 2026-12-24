"""Bench only: a scripted tour through the plain kitchen, recorded with every sense but the wrist cameras.

There is no walking policy yet, so the body is moved, not driven: the pelvis follows a path with gait sway, the feet are planted in
turn and the leg joints come from inverse kinematics, so joints, feet, IMU and lidar agree with each other as in a real walk.
Each planted foot creeps and twists a little (SLIP). The run starts flat on the back, gets up in 2 s, then tours for 60 s.

    python motion.py --seeds 0-9 --out DIR [--low]        -> DIR/tour_<seed>.npz
"""
import argparse
import math
import os
import sys
from multiprocessing import Pool

import mujoco
import numpy as np

sys.path.insert(0, os.environ.get("SENSORS", "/mnt/project-files/swarm/sensors"))
import plain_kitchen as pk
from g1_senses import DT, SenseRig
from kin import ANKLE, exp_mat, rpy_mat

STEP, DOUBLE, LIFT, HALF = 0.345, 0.2, 0.05, 0.10          # s per step, share with both feet down, m, m
SLIP = (0.004, 0.010)                                      # m and rad each planted foot creeps per step (1 sigma)
STAND_Z, LIE, RISE, TOUR = 0.745, 1.0, 2.0, 60.0
FN = 175.0


def world(seed, low=True):
    """The plain kitchen, plus up to three low things on the floor. -> (model, scene, low boxes as (lo, hi))"""
    keep, real = [], mujoco.MjSpec.from_file

    class Spy:
        from_file = staticmethod(lambda p: keep.append(real(p)) or keep[-1])
    pk.mujoco, held = type("M", (), {k: getattr(mujoco, k) for k in dir(mujoco) if not k.startswith("__")}), pk.mujoco
    pk.mujoco.MjSpec = Spy
    try:
        m, scene = pk.build(seed)
    finally:
        pk.mujoco = held
    s, boxes, r = keep[-1], [], np.random.default_rng([seed, 5])
    solid = furniture(m)
    sx, sy = scene["spawn"]
    if low:
        for k in range(400):
            if len(boxes) == 3:
                break
            size, h = r.uniform(0.10, 0.45, 2) / 2, (0.11, 0.2, 0.45)[len(boxes)] * r.uniform(1.0, 1.3)
            c = np.array([r.uniform(solid["w"] + 0.3, solid["e"] - 0.3), r.uniform(solid["s"] + 0.3, scene["front"] - 0.7)])
            lo, hi = np.array([*(c - size), 0.0]), np.array([*(c + size), h])
            crowd = any((lo[:2] < b[1][:2] + 0.6).all() and (hi[:2] > b[0][:2] - 0.6).all() for b in solid["boxes"] + boxes if b[0][1] < scene["front"] - 0.02 or b[0][2] < 0.5)
            lying = lo[0] < sx + 0.6 and hi[0] > sx - 0.6 and hi[1] > sy - 1.45
            if crowd or lying:
                continue
            f = Floor(solid, scene["front"], boxes + [(lo, hi)], (sx, sy))
            if f.free.sum() < 0.8 * f.roomy:                    # it would wall off part of the room
                continue
            s.worldbody.add_geom(name=f"low_{len(boxes)}", type=mujoco.mjtGeom.mjGEOM_BOX, size=((hi - lo) / 2).tolist(), pos=((hi + lo) / 2).tolist(), rgba=[.5, .3, .2, 1])
            boxes.append((lo, hi))
        m = s.compile()
    return m, scene, boxes


def furniture(m):
    """Every fixed box of the room: walls' inner faces and (lo, hi) of the rest."""
    out = {"boxes": [], "names": []}
    for g in range(m.ngeom):
        n = m.geom(g).name
        if m.geom_bodyid[g] or m.geom_type[g] != mujoco.mjtGeom.mjGEOM_BOX:
            continue
        lo, hi = m.geom_pos[g] - m.geom_size[g], m.geom_pos[g] + m.geom_size[g]
        if n.startswith("wall_"):
            out[n[-1]] = {"n": lo[1], "s": hi[1], "w": hi[0], "e": lo[0]}[n[-1]]
        else:
            out["boxes"].append((lo, hi)), out["names"].append(n)
    return out


class Floor:
    """Where the pelvis may go on a 5 cm grid, keeping GAP from everything, and shortest ways between places."""
    GAP, CELL = 0.42, 0.05

    def __init__(self, solid, front, low, start):
        blocks = [(lo[:2], hi[:2]) for lo, hi in solid["boxes"] if lo[2] < 1.3] + [(lo[:2], hi[:2]) for lo, hi in low]
        x, y = np.arange(solid["w"] + self.GAP, solid["e"] - self.GAP, self.CELL), np.arange(solid["s"] + self.GAP, front, self.CELL)
        self.x, self.y, X = x, y, np.stack(np.meshgrid(x, y, indexing="ij"), -1)
        self.free = np.ones(X.shape[:2], bool)
        for lo, hi in blocks:
            self.free &= np.linalg.norm(np.maximum(np.maximum(lo - X, X - hi), 0), axis=2) > self.GAP
        self.roomy = int(self.free.sum())
        self.home = self.cell(start)
        self.free &= self.flood(self.home) >= 0

    def cell(self, p):
        """The nearest free cell."""
        d = (self.x[:, None] - p[0]) ** 2 + (self.y[None] - p[1]) ** 2
        return np.unravel_index(np.argmin(np.where(self.free, d, 1e9)), d.shape)

    def at(self, c):
        return np.array([self.x[c[0]], self.y[c[1]]])

    def flood(self, c):
        far, edge, k = np.full(self.free.shape, -1), np.zeros_like(self.free), 0
        edge[c] = True
        while edge.any():
            far[edge] = k
            grow = edge.copy()
            grow[1:] |= edge[:-1]
            grow[:-1] |= edge[1:]
            grow[:, 1:] |= edge[:, :-1]
            grow[:, :-1] |= edge[:, 1:]
            edge, k = grow & self.free & (far < 0), k + 1
        return far

    def line(self, a, b):
        p = a + np.linspace(0, 1, 2 + int(np.linalg.norm(b - a) / 0.03))[:, None] * (b - a)
        i, j = np.rint((p[:, 0] - self.x[0]) / self.CELL).astype(int), np.rint((p[:, 1] - self.y[0]) / self.CELL).astype(int)
        return bool(self.free[i, j].all())

    def way(self, a, b):
        """Corners from a (left out) to b."""
        far, c, chain = self.flood(b), a, [a]
        while c != b:
            c = min(((c[0] + i, c[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= c[0] + i < len(self.x) and 0 <= c[1] + j < len(self.y) and far[c[0] + i, c[1] + j] >= 0), key=lambda n: far[n])
            chain.append(c)
        out, k = [], 0
        while k < len(chain) - 1:
            k = next(n for n in range(len(chain) - 1, k, -1) if n == k + 1 or self.line(self.at(chain[k]), self.at(chain[n])))
            out.append(self.at(chain[k]))
        return out


def tour(seed, m, scene, low):
    """Waypoints (place, heading or None): random places, with calls at the counter and as near as allowed to each low thing."""
    r, solid = np.random.default_rng([seed, 6]), furniture(m)
    start = np.array(scene["spawn"])
    f = Floor(solid, scene["front"], low, start)
    calls = []
    for lo, hi in low:
        c = (lo[:2] + hi[:2]) / 2
        k = f.cell(c)
        u = c - f.at(k)
        calls.append((k, math.atan2(u[1], u[0])))
    calls += [(f.cell((scene["sink"][0] + r.uniform(-0.8, 0.8), scene["front"] - f.GAP)), math.pi / 2) for _ in range(3)]
    calls = [calls[i] for i in r.permutation(len(calls))]
    pts, at, some = [(start, math.pi / 2)], f.home, np.argwhere(f.free)
    while len(pts) < 80:
        goal, face = calls.pop(0) if calls and r.random() < 0.6 else (tuple(some[r.integers(len(some))]), None)
        if goal == at:
            continue
        way = f.way(at, goal)
        pts += [(p, None) for p in way[:-1]] + [(way[-1], face)]
        at = goal
    return pts, r


def script(seed, m, scene, low):
    """-> pelvis path at 500 Hz: x, y, yaw (n x 3) and a mask of standing still."""
    pts, r = tour(seed, m, scene, low)
    n = int(TOUR / DT)
    out, still = np.zeros((n, 3)), np.zeros(n, bool)
    p, yaw, i = pts[0][0].copy(), math.pi / 2, 0
    v, w = np.zeros(2), 0.0
    for goal, face in pts[1:]:
        speed, turn = r.uniform(0.35, 0.8), r.uniform(0.8, 1.3)
        travel = goal - p
        head = math.atan2(travel[1], travel[0]) if np.linalg.norm(travel) > 0.9 or r.random() < 0.5 else yaw + r.uniform(-0.8, 0.8)
        phase, t0 = 0, i
        while i < n:
            left = goal - p
            dist = np.linalg.norm(left)
            want = head if dist > 0.35 or face is None else face
            err = (want - yaw + math.pi) % (2 * math.pi) - math.pi
            go = 0.0 if abs(err) > 0.9 and dist > 0.35 else speed
            vt = left / max(dist, 1e-6) * min(go, 1.6 * dist)
            v += np.clip(vt - v, -1.5 * DT, 1.5 * DT)
            wt = np.clip(2.5 * err, -turn, turn)
            w += np.clip(wt - w, -5 * DT, 5 * DT)
            p, yaw = p + v * DT, yaw + w * DT
            out[i] = *p, yaw
            i += 1
            if dist < 0.02 and abs(err) < 0.03:
                break
        rest = int(r.choice([0.0, 0.7, 2.0]) / DT)
        for _ in range(min(rest, n - i)):
            v *= 0.99
            w *= 0.99
            p, yaw = p + v * DT, yaw + w * DT
            out[i], still[i] = (*p, yaw), True
            i += 1
        if i >= n:
            break
    return out, still


class Legs:
    """Leg angles that put an ankle link at a wanted pose in the pelvis frame. Newton steps on the leg's own chain."""

    def __init__(self):
        import kin
        self.k = kin
        self.q = [np.array([-0.35, 0, 0, 0.7, -0.35, 0.0]), np.array([-0.35, 0, 0, 0.7, -0.35, 0.0])]

    def solve(self, side, R, p, steps=2):
        k, q, first = self.k, self.q[side], 1 + 6 * side
        for _ in range(steps):
            Rs, ps, ax = np.eye(3), np.zeros(3), []
            for j in range(6):
                i = first + j
                ps = ps + Rs.dot(k._P0[i])
                Rs = Rs.dot(k._R0[i] + math.sin(q[j]) * k._R0K[i] + (1 - math.cos(q[j])) * k._R0KK[i])
                ax.append((Rs.dot(k.ROWS[i]["axis"]), ps))
            E = R.dot(Rs.T)
            e = np.array([*(p - ps), (E[2, 1] - E[1, 2]) / 2, (E[0, 2] - E[2, 0]) / 2, (E[1, 0] - E[0, 1]) / 2])
            J = np.array([[a[1] * (ps - o)[2] - a[2] * (ps - o)[1], a[2] * (ps - o)[0] - a[0] * (ps - o)[2], a[0] * (ps - o)[1] - a[1] * (ps - o)[0], *a] for a, o in ax]).T
            q = q + np.linalg.solve(J.T @ J + 1e-6 * np.eye(6), J.T @ e)
        q[3] = max(q[3], 0.03)
        self.q[side] = q
        return q, float(np.abs(e[:3]).max())


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * x * (10 - 15 * x + 6 * x * x)


def record(job):
    seed, out, low = job
    m, scene, boxes = world(seed, low)
    d, r = mujoco.MjData(m), np.random.default_rng([seed, 8])
    J = [m.joint(n) for n in pk.joint_names()]
    qa, va = np.array([j.qposadr[0] for j in J]), np.array([j.dofadr[0] for j in J])
    path, still = script(seed, m, scene, boxes)
    rig = SenseRig(m, d, ("lidar", "imu"), seed, ray_groups=(1, 1, 1, 0, 0, 0))
    legs, n0 = Legs(), int((LIE + RISE) / DT)
    n = n0 + len(path)
    base = m.jnt_qposadr[m.body_jntadr[m.body("pelvis").id]]
    vbase = m.jnt_dofadr[m.body_jntadr[m.body("pelvis").id]]
    mujoco.mj_forward(m, d)
    # ---- footfalls: planned at every lift-off from the path ahead
    foot = [None, None]                                         # planted pose (x, y, yaw)
    x0, y0, yaw0 = path[0]
    side_of = lambda s: HALF if s == 0 else -HALF

    def spot(i, s):
        x, y, a = path[min(max(i, 0), len(path) - 1)]
        return np.array([x - math.sin(a) * side_of(s), y + math.cos(a) * side_of(s), a])
    foot = [spot(0, 0), spot(0, 1)]
    swing, frm, to, t_step = -1, None, None, 0.0
    last = 1
    creep = [np.zeros(3), np.zeros(3)]
    k_step = int(STEP / DT)
    arm = np.array([0.2, 0.22, 0, 0.9, 0, 0, 0, 0.2, -0.22, 0, 0.9, 0, 0, 0])
    phase = r.uniform(0, 6.28, 20)
    lie_yaw, stand0 = math.pi / 2, None
    log = {k: np.zeros((n, w), np.float32) for k, w in (("q", 43), ("dq", 43), ("fn", 2), ("gyro", 3), ("acc", 3), ("quat", 4), ("tau", 1))}
    truth = np.zeros((n, 10))
    ring, frames, ticks, own = [], [], [], []
    q_prev, pose_prev, worst, reach, amp = None, None, 0.0, 0.0, 0.0
    R_prev = None
    for i in range(n):
        t, q = (i + 1) * DT, np.zeros(43)
        if i < n0:
            a = smooth((t - LIE) / RISE)
            x, y, yaw = path[0]
            back = pk.LIE_BACK * (1 - a)
            pos = np.array([x - math.cos(yaw) * back, y - math.sin(yaw) * back, 0.10 + (STAND_Z - 0.10) * smooth((t - LIE) / RISE * 1.2 - 0.2)])
            R = rpy_mat(0, 0, yaw) @ rpy_mat(0.25 * math.sin(math.pi * a), -math.pi / 2 * (1 - a) + 0.5 * math.sin(math.pi * a), 0.3 * math.sin(math.pi * a))
            fn = [0.0, 0.0]
            if stand0 is None:
                R1, p1 = rpy_mat(0, 0, yaw), np.array([x, y, STAND_Z])
                for _ in range(10):
                    qs = [legs.solve(s, R1.T @ rpy_mat(0, 0, foot[s][2]), R1.T @ (np.array([*foot[s][:2], ANKLE]) - p1))[0] for s in (0, 1)]
                stand0 = np.concatenate(qs)
            crouch = np.array([-1.6, 0.15, 0, 2.0, -0.5, 0, -1.6, -0.15, 0, 2.0, -0.5, 0]) * math.sin(math.pi * a)
            q[:12] = stand0 * a + crouch
            q[15:29] = arm * a
            if i == n0 - 1:
                fn = [FN, FN]
        else:
            k = i - n0
            x, y, yaw = path[k]
            ahead = path[min(k + k_step, len(path) - 1)]
            if swing < 0:                   # does a foot need to move?
                need = [np.abs((spot(k + k_step, s) - foot[s]) * (1, 1, 0.2)).max() for s in (0, 1)]
                if max(need) > 0.02:
                    swing = 1 - last if need[1 - last] > 0.02 else last
                    frm, t_step, last = foot[swing].copy(), 0.0, swing
                    to = spot(k + k_step + k_step // 2, swing)
                    to[:2] += r.normal(0, 0.008, 2)
                    for s in (0, 1):
                        creep[s] = np.array([*r.normal(0, SLIP[0], 2), r.normal(0, SLIP[1])]) / k_step
            fpos, fR, fn = [None, None], [None, None], [FN, FN]
            u = 0.0
            if swing >= 0:
                t_step += DT / STEP
                u = (t_step - DOUBLE) / (1 - DOUBLE)
            for s in (0, 1):
                z = ANKLE
                pitch = 0.0
                if s == swing and u > 0:
                    a = smooth(u)
                    foot[s] = frm + (to - frm) * a
                    z += LIFT * math.sin(math.pi * a)
                    pitch = 0.25 * math.sin(2 * math.pi * a)
                    fn = [0.0, 2 * FN] if s == 0 else [2 * FN, 0.0]
                elif swing >= 0:
                    foot[s] = foot[s] + creep[s]
                fpos[s], fR[s] = np.array([*foot[s][:2], z]), rpy_mat(0, pitch, foot[s][2])
            amp += ((1.0 if swing >= 0 else 0.0) - amp) * DT / 0.2
            g = math.pi * t / STEP
            sway = amp * 0.022 * math.sin(g)
            pos = np.array([x - math.sin(yaw) * sway, y + math.cos(yaw) * sway, STAND_Z + amp * 0.010 * math.cos(2 * g) + 0.0])
            R = rpy_mat(0, 0, yaw) @ rpy_mat(amp * 0.025 * math.sin(g), 0.03 + amp * 0.02 * math.sin(2 * g), amp * 0.04 * math.cos(g))
            if swing >= 0 and t_step >= 1:
                swing = -1
            for s in (0, 1):
                q[6 * s:6 * s + 6], e = legs.solve(s, R.T @ fR[s], R.T @ (fpos[s] - pos))
                worst = max(worst, e)
            reach += ((1.0 if still[k] else 0.0) - reach) * DT / 0.35
            slow = np.sin(phase[:14] + t * 0.9)
            q[12:15] = reach * np.array([0.25, 0.08, 0.30]) * np.sin(phase[14:17] + 0.7 * t)
            q[15:29] = arm + 0.10 * slow + reach * np.array([-0.7, 0.1, 0.2, -0.2, 0, 0, 0, -0.7, -0.1, -0.2, -0.2, 0, 0, 0])
            q[15] += amp * 0.25 * math.sin(g)
            q[22] -= amp * 0.25 * math.sin(g)
            if i == n0:                                          # the getup ends exactly here
                pass
        if q_prev is None:
            q_prev, pose_prev, R_prev = q, pos, R
        dR = R_prev.T @ R
        w = np.array([dR[2, 1] - dR[1, 2], dR[0, 2] - dR[2, 0], dR[1, 0] - dR[0, 1]]) / 2 / DT
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, R.ravel())
        d.qpos[base:base + 3], d.qpos[base + 3:base + 7], d.qpos[qa] = pos, quat, q
        d.qvel[vbase:vbase + 3], d.qvel[vbase + 3:vbase + 6], d.qvel[va] = (pos - pose_prev) / DT, w, (q - q_prev) / DT
        mujoco.mj_kinematics(m, d)
        mujoco.mj_comPos(m, d)
        mujoco.mj_comVel(m, d)
        tick = i + 1
        state = rig.step(tick)
        im = state["imu"]
        log["q"][i], log["dq"][i], log["fn"][i] = q.round(4), ((q - q_prev) / DT).round(3), fn
        log["gyro"][i], log["acc"][i], log["quat"][i] = im["gyro"], im["acc"], im["quat"]
        truth[i] = *pos, *quat, *((pos - pose_prev) / DT)
        if "lidar" in rig.frames and (not ticks or rig.frames["lidar"][0] != ticks[-1]):
            ticks.append(rig.frames["lidar"][0])
            frames.append(rig.frames["lidar"][1])
        if tick % 50 == 0:
            ring.append(eight(m, d, pos))
        q_prev, pose_prev, R_prev = q, pos, R
    sizes = np.array([len(f) for f in frames])
    solid = furniture(m)
    np.savez(f"{out}/tour_{seed}.npz", **{k: v for k, v in log.items() if k != "tau"}, truth=truth, ring=np.array(ring), lidar=np.concatenate(frames), lidar_n=sizes, lidar_tick=np.array(ticks),
             n0=n0, low=np.array(boxes).reshape(-1, 2, 3), boxes=np.array(solid["boxes"]), names=np.array(solid["names"]), walls=np.array([solid[k] for k in "nswe"]),
             front=scene["front"], sink=np.array(scene["sink"]), top=pk.TOP)
    gone = np.linalg.norm(np.diff(path[:, :2], axis=0), axis=1).sum()
    return seed, len(boxes), round(float(gone), 1), round(float(np.degrees(np.abs(np.diff(path[:, 2])).sum()))), round(worst * 1000, 2)


def eight(m, d, pos):
    """The kitchen's own ring: eight range rays 15 cm above the pelvis."""
    o, out, g = np.array([pos[0], pos[1], max(0.3, pos[2] + 0.15)]), [], np.zeros(1, np.int32)
    me = m.body_rootid[m.body("pelvis").id]
    for k in range(8):
        u, gone, p = np.array([math.cos(k * math.pi / 4), math.sin(k * math.pi / 4), 0.0]), 0.0, o.copy()
        while gone < 3:
            h = mujoco.mj_ray(m, d, p, u, pk.VISIBLE, 1, -1, g)
            if h < 0:
                gone = 3.0
                break
            gone += h
            if m.body_rootid[m.geom_bodyid[g[0]]] != me:
                break
            gone += 0.03
            p = o + gone * u
        out.append(round(min(gone, 3.0), 2))
    return out


def seeds(text):
    a, _, b = text.partition("-")
    return range(int(a), int(b or a) + 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0-9")
    ap.add_argument("--out", default="/dev/shm/tours")
    ap.add_argument("--bare", action="store_true", help="no low things on the floor")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with Pool(4) as pool:
        for x in pool.imap(record, [(s, a.out, not a.bare) for s in seeds(a.seeds)]):
            print("seed %d: %d low things, walked %s m, turned %s deg, leg fit within %s mm" % x, flush=True)
