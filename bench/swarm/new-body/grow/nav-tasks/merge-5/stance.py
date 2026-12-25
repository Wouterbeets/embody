"""Planted legs: the feet stay exactly where walking left them, the true centre of mass stays over them. Never steps.

Leg targets come from inverse kinematics of "pelvis here, feet there", so any foot placement works. Balance is centre-of-mass
feedback on the ankles and hips. Skills may ask for `lean` (m, forward and left in the feet's frame), `height` and `bow`, all slewed.
"""
import math

import numpy as np

import robot_core as core

KA = 60
LEG_KP = np.array([200, 200, 150, 220, KA, 100.0])
LEG_KD = np.array([6, 6, 4, 6, 4, 3.0])
WAIST_KP, WAIST_KD = np.array([150, 150, 180.0]), np.array([4, 4, 5.0])
HEIGHT = 0.74                                         # pelvis over the sole, a slightly bent knee
KX, KV, KI = 0.8, 0.3, 0.5                            # metres of pelvis shift per metre of error, per m/s, per metre-second
CARRY = 1.0                                           # share of its load each leg carries straight down by torque; without it the feet creep apart
KC = 2.5                                              # the pressure point leads the capture point by this share of its error


def leg_ik(q, side, want_R, want_p, steps=2):
    """Six joints of a leg so that its ankle-roll link sits at (want_R, want_p) in the pelvis frame. Starts from q (6)."""
    first, q = 1 + 6 * side, list(q)
    for _ in range(steps):
        R, p, frames = (1.0, 0, 0, 0, 1.0, 0, 0, 0, 1.0), (0.0, 0.0, 0.0), []
        for k in range(6):
            _, o, rot, axis, _, _ = core.TREE[first + k]
            x, y, z = core.act(R, o)
            p = (p[0] + x, p[1] + y, p[2] + z)
            if rot:
                R = core.mul(R, rot)
            c, s = math.cos(q[k]), math.sin(q[k])
            R = core.mul(R, ((1, 0, 0, 0, c, -s, 0, s, c), (c, 0, s, 0, 1, 0, -s, 0, c), (c, -s, 0, s, c, 0, 0, 0, 1))[axis])
            frames.append(((R[axis], R[3 + axis], R[6 + axis]), p))
        J = np.empty((6, 6))
        for k, (a, o) in enumerate(frames):
            rx, ry, rz = p[0] - o[0], p[1] - o[1], p[2] - o[2]
            J[:, k] = (a[1] * rz - a[2] * ry, a[2] * rx - a[0] * rz, a[0] * ry - a[1] * rx, *a)
        e = rot_error(want_R, R)
        err = np.array((want_p[0] - p[0], want_p[1] - p[1], want_p[2] - p[2], *e))
        step = np.linalg.solve(J.T @ J + 1e-5 * np.eye(6), J.T @ err)
        q = [a + max(-0.2, min(0.2, b)) for a, b in zip(q, step)]
    return q


def rot_error(want, have):
    """Rotation vector that takes `have` to `want`, both 9-tuples in the same frame. Sound up to 180 degrees."""
    E = core.mul(want, (have[0], have[3], have[6], have[1], have[4], have[7], have[2], have[5], have[8]))
    v = (E[7] - E[5], E[2] - E[6], E[3] - E[1])
    s, c = 0.5 * math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2), 0.5 * (E[0] + E[4] + E[8] - 1)
    if s < 1e-6:
        if c > 0:
            return (0.5 * v[0], 0.5 * v[1], 0.5 * v[2])
        d = [math.sqrt(max(0.0, (E[k] + 1) / 2)) for k in (0, 4, 8)]
        return tuple(math.pi * x for x in d)
    k = math.atan2(s, c) / (2 * s)
    return (k * v[0], k * v[1], k * v[2])


class Stance:
    def __init__(self, spec):
        self.spec = spec
        self.lean, self.height, self.bow = (0.0, 0.0), HEIGHT, 0.0       # what a skill asks for
        self.reset()

    def reset(self):
        self.feet = None

    def _plant(self, s):
        """Remember where the feet stand (world) and start from the pelvis as it is."""
        self.feet = []
        for i in (0, 1):
            R = core.mul(s.R, s.pose.R[core.FOOT[i]])
            yaw = math.atan2(R[3], R[0])
            self.feet.append((core.rpy_rot(0, 0, yaw), s.world(s.pose.p[core.FOOT[i]])))
        self.yaw = core.wrap(self._yaw(0) + 0.5 * core.wrap(self._yaw(1) - self._yaw(0)))
        self.mid = [0.5 * (s.feet[0][k] + s.feet[1][k]) for k in range(3)]
        self.now_h, self.now_lean, self.now_bow = s.pos[2] - self.mid[2], [0.0, 0.0], 0.0
        c, n = math.cos(self.yaw), math.sin(self.yaw)
        dx, dy = s.pos[0] - s.com[0], s.pos[1] - s.com[1]
        self.offset = [c * dx + n * dy, c * dy - n * dx]                 # pelvis relative to the centre of mass, feet frame
        self.sum, self.age, self.load = [0.0, 0.0], 0, [max(0.0, min(500.0, f)) for f in s.fn]
        self.tilt0 = (s.R, s.yaw)
        self.q = [list(s.q[0:6]), list(s.q[6:12])]

    def _yaw(self, i):
        R = self.feet[i][0]
        return math.atan2(R[3], R[0])

    def legs(self, s):
        """-> (12 targets, waist pitch for the bow). Call once per tick."""
        if self.feet is None or s.fresh:
            self._plant(s)
        dt, self.age = s.dt, self.age + 1
        slew = lambda a, b, r: a + max(-r * dt, min(r * dt, b - a))
        self.now_h = slew(self.now_h, self.height, 0.10)
        self.now_lean = [slew(a, b, 0.04) for a, b in zip(self.now_lean, self.lean)]
        self.now_bow = slew(self.now_bow, self.bow, 0.4)
        c, n = math.cos(self.yaw), math.sin(self.yaw)
        ex, ey = s.com[0] - self.mid[0], s.com[1] - self.mid[1]
        e = (c * ex + n * ey - self.now_lean[0], c * ey - n * ex - self.now_lean[1])
        v = (c * s.com_vel[0] + n * s.com_vel[1], c * s.com_vel[1] - n * s.com_vel[0])
        self.sum = [max(-0.06, min(0.06, a + KI * b * dt)) for a, b in zip(self.sum, e)]
        # where the pelvis should be: over the lean, less what the upper body carries forward, less the feedback
        px, py = s.pos[0] - s.com[0], s.pos[1] - s.com[1]
        off = (c * px + n * py, c * py - n * px)
        self.offset = [a + 0.02 * (b - a) for a, b in zip(self.offset, off)]
        fx, fy = (self.now_lean[k] + self.offset[k] - self.sum[k] - max(-0.08, min(0.08, KX * e[k] + KV * v[k])) for k in (0, 1))
        goal = (self.mid[0] + c * fx - n * fy, self.mid[1] + n * fx + c * fy, self.mid[2] + self.now_h)
        R = core.rpy_rot(0, 0, self.yaw)
        out = []
        for i in (0, 1):
            fR, fp = self.feet[i]
            rel = core.tact(R, (fp[0] - goal[0], fp[1] - goal[1], fp[2] - goal[2]))
            Rt = (R[0], R[3], R[6], R[1], R[4], R[7], R[2], R[5], R[8])
            self.q[i] = leg_ik(self.q[i], i, core.mul(Rt, fR), rel)
            self.q[i] = [max(self.spec.lo[6 * i + k], min(self.spec.hi[6 * i + k], x)) for k, x in enumerate(self.q[i])]
            out += self.q[i]
        # ankles press where the capture point asks: pressure point = capture point + KC x its error, kept on the sole
        w = math.sqrt(9.81 / 0.68)
        self.ankle = [0.0, 0.0], [0.0, 0.0]
        load = [max(0.0, min(500.0, f)) for f in s.fn]
        for k, (lo, hi) in enumerate((core.SOLE_X, (-core.SOLE_Y, core.SOLE_Y))):
            err = e[k] + v[k] / w
            for i in (0, 1):
                ax = (s.pose.p[core.FOOT[i]])
                a = core.act(s.R, ax)
                dx, dy = s.pos[0] + a[0] - self.mid[0], s.pos[1] + a[1] - self.mid[1]
                ankle = (c * dx + n * dy, c * dy - n * dx)[k]
                if k == 0:
                    p = self.now_lean[0] + err + KC * err + self.sum[0] - ankle
                    self.ankle[0][i] = load[i] * max(lo + 0.01, min(hi - 0.01, p))
                else:
                    self.ankle[1][i] = -load[i] * max(lo, min(hi, KC * err)) * 0.5
        # trunk attitude: hips turn the pelvis upright again
        roll, pitch = math.atan2(s.R[7], s.R[8]), -math.asin(max(-1, min(1, s.R[6])))
        for i in (0, 1):
            out[6 * i] += 0.5 * pitch + 0.03 * s.gyro[1]
            out[6 * i + 1] += 0.5 * roll + 0.03 * s.gyro[0]
        return out

    def carry(self, s):
        """12 torques that hold each leg and pass its load straight down through the ankle, with no push outward."""
        down, out = s.down_in_pelvis(), []
        for i in (0, 1):
            self.load[i] += 0.04 * (max(0.0, min(500.0, s.fn[i])) - self.load[i])
            joints = range(6 * i, 6 * i + 6)
            J = s.pose.jacobian(core.FOOT[i], (0.0, 0.0, 0.0), joints)[:3]
            out += [CARRY * (g + self.load[i] * float(a)) for g, a in zip(s.pose.gravity(down, joints), np.array(down) @ J)]
        return out

    def command(self, s, upper=None):
        """upper: {"q": 31, "tau": 31, "kp": 31, "kd": 31} for waist, arms and hands; without it they rest."""
        q, kp, kd, tau = np.array(core.STAND, float), self.spec.kp.copy(), self.spec.kd.copy(), np.zeros(core.N)
        q[:12] = self.legs(s)
        kp[:6] = kp[6:12] = LEG_KP
        kd[:6] = kd[6:12] = LEG_KD
        kp[12:15], kd[12:15] = WAIST_KP, WAIST_KD
        q[14] = self.now_bow
        tau[:12] = self.carry(s)
        tau[[4, 10]] += self.ankle[0]
        tau[[5, 11]] += self.ankle[1]
        if upper:
            for k, a in (("q", q), ("kp", kp), ("kd", kd), ("tau", tau)):
                a[12:] = upper[k]
        return core.command(q, kp, kd, tau)
