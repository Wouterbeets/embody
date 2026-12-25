"""One arm and the waist, driven to places and angles in the fixture frame. Stand-in until grow/hands delivers better.

Fixture frame: origin on the floor below the worktop's front edge, +x right when facing it, +y into it, +z up.
Damped least squares over ten joints (waist 3, arm 7), every axis with its own weight, a rest posture in the null space.
The hand's force is measured motor torque less gravity, through the arm's Jacobian.
"""
import math

import numpy as np

import robot_core as core
from stance import WAIST_KD, WAIST_KP, rot_error

ARM_KP, ARM_KD = np.array([90, 90, 70, 90, 50, 40, 40.0]), np.array([3, 3, 2, 3, 1.5, 1.2, 1.2])
TIP, PALM = 0.19, 0.11                                       # along the wrist-yaw link
ELBOW_MAX, SPEED, OUT = 1.28, 2.5, 0.35
#            shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw   (left arm; right mirrors roll and yaw)
TUCK = (0.45, 0.16, 0.0, 1.15, 0.0, 0.0, 0.0)               # hanging beside the hip, clear of a counter 24 cm ahead
BEND = (1.05, 0.30, 0.0, -0.95, 0.0, -0.6, 0.0)             # elbow behind, forearm level: the hand stays short of the edge
FOLD = (0.0, 0.30, 0.0, -1.0, 0.0, -0.6, 0.0)               # then fingers up before the shoulder: 15 cm short of the edge, well over the worktop
REST = np.array((0.0, 0.0, 0.05, 0.1, 0.35, 0.0, 0.6, 0.0, 0.0, 0.0))
FLAT = (0.0, 0.35, 0.0, 0.0, 0.0, 0.0, 0.0)                 # fingers straight; the thumb stands out and keeps things from slipping off on the wrist side
MIRROR = np.array((1, -1, -1, 1, -1, 1, -1.0))


def arm_pose(shape, side):
    return np.array(shape) * (MIRROR if side else 1.0)


class Fixture:
    def __init__(self, x, y, yaw):
        self.x, self.y, self.yaw = x, y, yaw                 # yaw: heading of a body that faces it

    def world(self, p):
        c, s = math.cos(self.yaw), math.sin(self.yaw)        # into = (c, s), right = (s, -c)
        return (self.x + s * p[0] + c * p[1], self.y - c * p[0] + s * p[1], p[2])

    def local(self, p):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        dx, dy = p[0] - self.x, p[1] - self.y
        return np.array((s * dx - c * dy, c * dx + s * dy, p[2] if len(p) > 2 else 0.0))

    def hand(self, turn, dip, roll=0.0):
        """World rotation of a hand whose fingers point into the fixture, turned left by `turn`, tips `dip` down."""
        return core.mul(core.rpy_rot(0, 0, self.yaw + turn), core.mul(core.rpy_rot(0, dip, 0), core.rpy_rot(roll, 0, 0)))


class Arms:
    """Holds the reference of waist, both arms and fingers. One call per tick gives everything above the hips."""

    def __init__(self, spec):
        self.spec = spec
        self.lo, self.hi = spec.lo.copy(), spec.hi.copy()
        self.lo[12:15], self.hi[12:15] = (-0.9, -0.12, -0.10), (0.9, 0.12, 0.48)
        self.hi[[18, 25]] = ELBOW_MAX
        self.lo[16], self.hi[23] = 0.05, -0.05                 # further in the upper arm lies on the torso and winds up to 200 N
        self.ref = None

    def reset(self):
        self.ref = None

    def begin(self, ctx):
        """Take over from whoever commanded last, without a jump."""
        s, was = ctx.s, ctx.state.get("applied", {})
        q = np.array(was["q"] if any(was.get("kp", ())) else s.q, float)
        self.ref = np.clip(np.where(np.abs(q - np.array(s.q)) < 0.5, q, np.array(s.q)), self.spec.lo, self.spec.hi)
        self.force, self.behind, self.integral = np.zeros(3), 0.0, np.zeros(3)

    def joints(self, side, target, dt, rate=1.8, waist=(0.0, 0.0, 0.0)):
        """Joint-space move. -> largest distance still to go."""
        idx = np.r_[12:15, core.ARMS[side]]
        gap = np.r_[waist, target] - self.ref[idx]
        self.ref[idx] += np.clip(gap, -rate * dt, rate * dt)
        return float(np.abs(gap).max())

    def line(self, s, side, p, R, tool, w_rot=(0.3, 0.3, 0.3), dt=0.002, stiff=1.0):
        """One step of the solver toward world position p and rotation R. -> distance of the reference from p."""
        idx = list(core.WAIST + core.ARMS[side])
        link = core.WRIST[side]
        q = self.ref.tolist()
        pose = core.Pose(q)
        want = core.tact(s.R, (p[0] - s.pos[0] + self.integral[0], p[1] - s.pos[1] + self.integral[1], p[2] - s.pos[2] + self.integral[2]))
        here = pose.point(link, tool)
        e = np.array([want[k] - here[k] for k in range(3)])
        dist = float(np.linalg.norm(e))
        if dist > 0.05:
            e *= 0.05 / dist
        Rt = (s.R[0], s.R[3], s.R[6], s.R[1], s.R[4], s.R[7], s.R[2], s.R[5], s.R[8])
        r = np.array(rot_error(core.mul(Rt, R), pose.R[link]))
        n = np.linalg.norm(r)
        if n > 0.3:
            r *= 0.3 / n
        W = np.r_[1.0, 1.0, 1.0, w_rot]
        J = pose.jacobian(link, tool, idx) * W[:, None]
        err = np.r_[e, r] * W
        rest = np.array(REST)
        rest[4] = OUT
        if side:
            rest[3:] *= MIRROR
        price = np.r_[1.5, 6.0, 4.0, np.ones(7)]                # the waist is dearer than the arm
        free, step = np.ones(10, bool), np.zeros(10)
        now = self.ref[idx]
        for _ in range(3):
            Jf = J[:, free] / price[free]
            y = np.linalg.solve(Jf @ Jf.T + 2e-3 * np.eye(6), err)
            step[:] = 0
            step[free] = Jf.T @ y / price[free]
            pull = np.zeros(10)
            pull[free] = 0.02 * (rest - now)[free]
            step[free] += pull[free] - Jf.T @ np.linalg.solve(Jf @ Jf.T + 2e-3 * np.eye(6), J[:, free] @ pull[free]) / price[free]
            out = (now + step < self.lo[idx]) | (now + step > self.hi[idx])
            if not (out & free).any():
                break
            free &= ~out
        step = np.clip(0.35 * step, -SPEED * dt, SPEED * dt)
        self.ref[idx] = np.clip(now + step, self.lo[idx], self.hi[idx])
        # where the real hand is, and what it feels
        real = s.world(s.pose.point(link, tool))
        gap = np.array([p[k] - real[k] for k in range(3)])
        self.behind = float(np.linalg.norm(gap))
        if self.behind < 0.05:
            self.integral = np.clip(self.integral + 0.8 * dt * gap, -0.05, 0.05)
        return dist

    def feel(self, s, side, tool):
        """Smoothed world force on the hand, N, from the arm's motors."""
        arm = list(core.ARMS[side])
        J = s.pose.jacobian(core.WRIST[side], tool, arm)[:3]
        ext = np.array(s.pose.gravity(s.down_in_pelvis(), arm)) - np.array(s.tau)[arm]
        f = np.linalg.solve(J @ J.T + 1e-3 * np.eye(3), J @ ext)
        self.force += 0.05 * (np.array(core.act(s.R, f)) - self.force)
        return self.force

    def upper(self, s, stiff=1.0):
        """The 31 values above the hips: q, tau, kp, kd. Gravity is carried by torque, not by sag."""
        q = np.clip(self.ref, self.spec.lo, self.spec.hi)
        kp, kd, tau = self.spec.kp.copy(), self.spec.kd.copy(), np.zeros(core.N)
        kp[12:15], kd[12:15] = WAIST_KP, WAIST_KD
        for a in core.ARMS:
            kp[a[0]:a[-1] + 1], kd[a[0]:a[-1] + 1] = ARM_KP * stiff, ARM_KD
        joints = core.WAIST + core.ARMS[0] + core.ARMS[1]
        tau[list(joints)] = s.pose.gravity(s.down_in_pelvis(), joints)
        kp[29:], kd[29:] = 4.0, 0.3
        return {"q": q[12:], "tau": tau[12:], "kp": kp[12:], "kd": kd[12:]}

    def fingers(self, side, shape, dt, rate=4.0):
        idx = np.array(core.HANDS[side])
        want = np.array(shape) * (np.array((1, -1, -1, -1, -1, -1, -1.0)) if side else 1.0)
        self.ref[idx] += np.clip(want - self.ref[idx], -rate * dt, rate * dt)
