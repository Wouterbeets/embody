"""The one hardware model everything imports: joints, limits, gains, kinematics, centre of mass, gravity torque, features.

Frames: `P` is the pelvis frame, `W` the world. Rotations are 9-tuples, row by row. Pure Python on purpose: 30 links take
about 0.1 ms, less than numpy needs to start thinking.
"""
import json
import math
import os
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SPEC_PATHS = tuple(p for p in (os.environ.get("G1_SPEC"), str(HERE / "spec.json")) if p)   # a bench may point this elsewhere

N, NB = 43, 29
LEGS, WAIST = (tuple(range(0, 6)), tuple(range(6, 12))), (12, 13, 14)
ARMS = (tuple(range(15, 22)), tuple(range(22, 29)))
HANDS = (tuple(range(29, 36)), tuple(range(36, 43)))
TORSO, FOOT, WRIST = 15, (6, 12), (22, 29)          # link numbers in the tree (link = joint + 1)
STAND = (-0.30, 0, 0, 0.62, -0.32, 0) * 2 + (0, 0, 0) + (0.2, 0.22, 0, 0.6, 0, 0, 0) + (0.2, -0.22, 0, 0.6, 0, 0, 0) + (0,) * 14
SOLE = (0.035, 0.0, -0.035)                         # sole centre in the ankle-roll frame
SOLE_X, SOLE_Y = (-0.05, 0.12), 0.03                # sole corners, from the ankle
CAMERA_P, CAMERA_Q = (0.0576235, 0.01753, 0.42987), (0.65925249, 0.25570717, -0.25570717, -0.65925249)
LIDAR_P, LIDAR_RPY = (0.0002835, 0.00003, 0.428434), (math.pi, 0.05112069379091391, 0.0)


class Spec:
    def __init__(self, paths=None):
        path = next(p for p in (paths or SPEC_PATHS) if os.path.exists(p))
        told = json.loads(Path(path).read_text())
        joints = told["joints"]
        use_tree("tree_menagerie.json" if "plain kitchen" in told.get("robot", "") else "tree.json")
        if len(joints) != N:
            raise ValueError(f"{path}: {len(joints)} joints, need {N}")
        get = lambda k: np.array([float(j[k]) for j in joints])
        self.q_min, self.q_max, self.tau_max = get("q_min"), get("q_max"), get("max_tau")
        self.kp, self.kd = get("default_kp"), get("default_kd")
        margin = np.minimum(0.03, 0.1 * (self.q_max - self.q_min))
        self.lo, self.hi = self.q_min + margin, self.q_max - margin


def mul(a, b):
    a0, a1, a2, a3, a4, a5, a6, a7, a8 = a
    b0, b1, b2, b3, b4, b5, b6, b7, b8 = b
    return (a0 * b0 + a1 * b3 + a2 * b6, a0 * b1 + a1 * b4 + a2 * b7, a0 * b2 + a1 * b5 + a2 * b8,
            a3 * b0 + a4 * b3 + a5 * b6, a3 * b1 + a4 * b4 + a5 * b7, a3 * b2 + a4 * b5 + a5 * b8,
            a6 * b0 + a7 * b3 + a8 * b6, a6 * b1 + a7 * b4 + a8 * b7, a6 * b2 + a7 * b5 + a8 * b8)


def act(R, v):
    x, y, z = v
    return (R[0] * x + R[1] * y + R[2] * z, R[3] * x + R[4] * y + R[5] * z, R[6] * x + R[7] * y + R[8] * z)


def tact(R, v):
    x, y, z = v
    return (R[0] * x + R[3] * y + R[6] * z, R[1] * x + R[4] * y + R[7] * z, R[2] * x + R[5] * y + R[8] * z)


def quat_rot(q):
    w, x, y, z = q
    n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    w, x, y, z = w / n, x / n, y / n, z / n
    return (1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
            2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
            2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y))


def rpy_rot(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return (cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr, sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr, -sp, cp * sr, cp * cr)


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def use_tree(name):
    """Two G1 models are in use and differ by 1 cm at the waist. The spec says which robot this is."""
    global TREE, MASS
    out = []
    for link in json.loads((HERE / name).read_text()):
        rot = tuple(link.get("rot", (1, 0, 0, 0, 1, 0, 0, 0, 1)))
        plain = all(abs(a - b) < 1e-9 for a, b in zip(rot, (1, 0, 0, 0, 1, 0, 0, 0, 1)))
        out.append((link.get("parent", -1), tuple(link.get("pos", (0, 0, 0))), None if plain else rot, link.get("axis", 0), link["mass"], tuple(link["com"])))
    TREE, MASS = out, sum(t[4] for t in out)


use_tree("tree.json")
CAMERA_R, LIDAR_R = quat_rot(CAMERA_Q), rpy_rot(*LIDAR_RPY)


class Pose:
    """Forward kinematics of one joint vector, in the pelvis frame. Everything else is computed when first asked for."""

    def __init__(self, q):
        R, p = [(1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0)], [(0.0, 0.0, 0.0)]
        for i in range(1, 30):
            a, o, rot, axis, _, _ = TREE[i]
            A, b = R[a], p[a]
            p.append((b[0] + A[0] * o[0] + A[1] * o[1] + A[2] * o[2], b[1] + A[3] * o[0] + A[4] * o[1] + A[5] * o[2], b[2] + A[6] * o[0] + A[7] * o[1] + A[8] * o[2]))
            if rot:
                A = mul(A, rot)
            c, s = math.cos(q[i - 1]), math.sin(q[i - 1])
            a0, a1, a2, a3, a4, a5, a6, a7, a8 = A
            if axis == 0:
                R.append((a0, a1 * c + a2 * s, a2 * c - a1 * s, a3, a4 * c + a5 * s, a5 * c - a4 * s, a6, a7 * c + a8 * s, a8 * c - a7 * s))
            elif axis == 1:
                R.append((a0 * c - a2 * s, a1, a0 * s + a2 * c, a3 * c - a5 * s, a4, a3 * s + a5 * c, a6 * c - a8 * s, a7, a6 * s + a8 * c))
            else:
                R.append((a0 * c + a1 * s, a1 * c - a0 * s, a2, a3 * c + a4 * s, a4 * c - a3 * s, a5, a6 * c + a7 * s, a7 * c - a6 * s, a8))
        self.R, self.p = R, p
        self._sub = None

    def _subtrees(self):
        """Mass and mass-weighted centre carried by each link, tip to root."""
        if self._sub is None:
            m = [t[4] for t in TREE]
            c = []
            for i, t in enumerate(TREE):
                x, y, z = act(self.R[i], t[5])
                p = self.p[i]
                c.append([m[i] * (p[0] + x), m[i] * (p[1] + y), m[i] * (p[2] + z)])
            for i in range(29, 0, -1):
                a = TREE[i][0]
                m[a] += m[i]
                ca, ci = c[a], c[i]
                ca[0] += ci[0]; ca[1] += ci[1]; ca[2] += ci[2]
            self._sub = m, c
        return self._sub

    @property
    def com(self):
        m, c = self._subtrees()
        return tuple(v / m[0] for v in c[0])

    def axis(self, joint):
        k, R = TREE[joint + 1][3], self.R[joint + 1]
        return (R[k], R[3 + k], R[6 + k])

    def gravity(self, down, joints):
        """Torque that holds each joint against gravity. `down`: unit vector of gravity in the pelvis frame."""
        m, c = self._subtrees()
        out = []
        for j in joints:
            i, a, p = j + 1, self.axis(j), self.p[j + 1]
            rx, ry, rz = c[i][0] - m[i] * p[0], c[i][1] - m[i] * p[1], c[i][2] - m[i] * p[2]
            tx, ty, tz = ry * down[2] - rz * down[1], rz * down[0] - rx * down[2], rx * down[1] - ry * down[0]
            out.append(-9.81 * (a[0] * tx + a[1] * ty + a[2] * tz))
        return out

    def point(self, link, local):
        x, y, z = act(self.R[link], local)
        p = self.p[link]
        return (p[0] + x, p[1] + y, p[2] + z)

    def jacobian(self, link, local, joints):
        """6 x len(joints): velocity of a point fixed to `link`, then its turning rate, pelvis frame."""
        px, py, pz = self.point(link, local)
        J = np.empty((6, len(joints)))
        for k, j in enumerate(joints):
            ax, ay, az = self.axis(j)
            o = self.p[j + 1]
            rx, ry, rz = px - o[0], py - o[1], pz - o[2]
            J[:, k] = (ay * rz - az * ry, az * rx - ax * rz, ax * ry - ay * rx, ax, ay, az)
        return J


class Body:
    """What one state line says about the body, computed once per tick and shared by every module."""

    def __init__(self):
        self.last_tick, self.com_v, self.off, self.was_valid = None, (0.0, 0.0), None, True

    def read(self, state):
        b, mo = state["body"], state["motors"]
        s = Sense()
        s.tick = state.get("tick", 0)
        s.dt = 0.002 * max(1, min(25, s.tick - self.last_tick)) if self.last_tick is not None and s.tick > self.last_tick else 0.002
        fresh = self.last_tick is None or not 0 < s.tick - self.last_tick <= 25
        s.q, s.dq, s.tau = mo["q"], mo["dq"], mo["tau"]
        s.pos, s.vel, s.fn = b["pelvis_pos"], b["pelvis_vel"], b["foot_fn"]
        s.R = R = quat_rot(b["pelvis_quat"])
        s.quat, s.up, s.gyro = b["pelvis_quat"], R[8], b["pelvis_angvel"]
        s.valid = bool(b.get("valid", True)) and all(map(math.isfinite, (*s.pos, *s.quat, *s.vel)))
        s.omega = act(R, s.gyro)                                       # rotated to world here, once
        # Lying flat the forward axis points at the ceiling or the floor; the feet (on its back) or the head (on its face) point ahead.
        s.yaw = math.atan2(R[3], R[0]) if abs(R[6]) < 0.8 else math.atan2(-R[5], -R[2]) if R[6] > 0 else math.atan2(R[5], R[2])
        s.pose = Pose(s.q)
        s.feet = [_world(s, s.pose.point(FOOT[i], SOLE)) for i in (0, 1)]
        x, y, z = s.pose.com
        off = act(R, (x, y, z))
        s.com = (s.pos[0] + off[0], s.pos[1] + off[1], s.pos[2] + off[2])
        if fresh or self.off is None:
            self.com_v = (0.0, 0.0)
        else:
            self.com_v = tuple(v + 0.12 * ((off[i] - self.off[i]) / s.dt - v) for i, v in enumerate(self.com_v))
        self.off, self.last_tick = off, s.tick
        s.com_vel = (s.vel[0] + self.com_v[0], s.vel[1] + self.com_v[1])
        load = s.fn[0] + s.fn[1]
        z = s.pos[2]
        s.down = s.up < 0.72 or z < 0.45 or (z < 0.55 and load < 200.0)
        s.standing = z > 0.60 and s.up > 0.9
        s.calm = z > 0.66 and s.up > 0.92 and math.hypot(s.vel[0], s.vel[1]) < 0.5 and math.hypot(s.gyro[0], s.gyro[1]) < 1.0 and min(s.fn) > 5.0
        s.margin = s.capture_margin()
        s.fresh = fresh
        return s


class Sense:
    """Plain attributes: tick, q, dq, tau, pos, vel, R, yaw, omega, pose, com, com_vel, feet, fn, up, down, standing, calm, margin, valid."""

    def capture_point(self):
        w = math.sqrt(9.81 / max(0.3, self.com[2] - min(self.feet[0][2], self.feet[1][2])))
        return self.com[0] + self.com_vel[0] / w, self.com[1] + self.com_vel[1] / w

    def capture_margin(self):
        """Metres the capture point lies inside (+) or outside (-) the hull of both soles."""
        pts = []
        for i in (0, 1):
            for x in SOLE_X:
                for y in (-SOLE_Y, SOLE_Y):
                    pts.append(_world(self, self.pose.point(FOOT[i], (x, y, SOLE[2])))[:2])
        hull = _hull(pts)
        cx, cy = self.capture_point()
        best = 9.0
        for (ax, ay), (bx, by) in zip(hull, hull[1:] + hull[:1]):
            n = math.hypot(bx - ax, by - ay) or 1.0
            best = min(best, ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / n)
        return best

    def world(self, p):
        return _world(self, p)

    def down_in_pelvis(self):
        return (-self.R[6], -self.R[7], -self.R[8])


def _world(s, p):
    x, y, z = act(s.R, p)
    return (s.pos[0] + x, s.pos[1] + y, s.pos[2] + z)


def _hull(points):
    pts = sorted(set(points))
    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return half(pts) + half(pts[::-1])


def command(q, kp, kd, tau=None, dq=None):
    """Every command states every field. The wire remembers what it is not told, torque included."""
    z = np.zeros(N)
    return {"q": np.asarray(q, float), "dq": z if dq is None else np.asarray(dq, float), "kp": np.asarray(kp, float),
            "kd": np.asarray(kd, float), "tau": z if tau is None else np.asarray(tau, float)}
