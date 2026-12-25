"""Planted legs and reaching arms for the G1: kinematics, balance, ten-joint reach control. numpy only.

    a = Arms()
    a.reach("r", pos, R)                 # world pose of a point on the hand, see TOOLS; moves there on a minimum-jerk line
    cmd = a.tick(state)                  # every 2 ms; states q, dq, kp, kd, tau for all 43 joints

There are two bodies in here. The *command* body is a full robot that stands perfectly still on the feet as planted; the reach
is solved on it, its pelvis goes wherever its centre of mass needs it, and its joints become the motor targets. The *measured*
body (state) only corrects it: a slow integral on hand error, an integral and damping on the centre of mass. The arms therefore
never chase the sway of the trunk, and the two loops cannot excite each other.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

DT = 0.002
G = 9.81
LEG = (np.arange(0, 6), np.arange(6, 12))
WAIST = np.arange(12, 15)
ARM = {"l": np.arange(15, 22), "r": np.arange(22, 29)}
HAND = {"l": np.arange(29, 36), "r": np.arange(36, 43)}
SIGN = {"l": -1.0, "r": 1.0}                # the palm looks along SIGN * y of the wrist-yaw link
TAU = np.array((88, 88, 88, 139, 50, 50) * 2 + (88, 50, 50) + (25, 25, 25, 25, 25, 5, 5) * 2 + (2.45, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4) * 2, float)
# Points of the hand in the wrist-yaw link (right hand; y flips on the left).
TOOLS = {"wrist": (0.0, 0.0, 0.0), "palm": (0.105, 0.025, 0.0), "pinch": (0.105, 0.075, 0.0), "tip": (0.205, 0.0, 0.0)}
SOLE = np.array((0.035, 0.0, -0.03))        # centre of the sole in the ankle-roll link
FRONT, BACK, HALF = 0.12, 0.05, 0.03        # sole corners measured from the ankle

KP = np.array((250, 250, 180, 250, 250, 250) * 2 + (250, 250, 250) + (160, 160, 120, 140, 80, 60, 60) * 2 + (6,) * 14, float)
KD = np.array((10, 10, 6, 10, 8, 8) * 2 + (9, 9, 9) + (5, 5, 3.5, 4, 1.8, 1.2, 1.2) * 2 + (0.25,) * 14, float)
STIFF, DAMP = 500.0, 260.0                  # N per m and per m/s of centre-of-mass error, on top of the stiff legs
# Where the arms rest in the null space of a reach, left then mirrored right: elbow out and level with the hand.
REST = {"l": np.array((-0.6, 1.0, -0.4, 0.35, 0.0, 0.0, 0.0)), "r": np.array((-0.6, -1.0, 0.4, 0.35, 0.0, 0.0, 0.0))}
FOLD = {"l": np.array((0.25, 0.25, 0.0, -1.0, 0.0, -0.6, 0.0)), "r": np.array((0.25, -0.25, 0.0, -1.0, 0.0, -0.6, 0.0))}


def quat_mat(q):
    w, x, y, z = q
    return np.array(((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
                     (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
                     (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y))))


def rot_log(R):
    """Rotation vector of R, sound up to 180 degrees."""
    t = R[0, 0] + R[1, 1] + R[2, 2]
    v = np.array((R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]))
    s = math.sqrt(v @ v)
    if s < 1e-9 and t > 0:
        return 0.5 * v
    a = math.atan2(s, t - 1.0)
    if a < 3.0:
        return v * (a / s)
    k = int(np.argmax((R[0, 0], R[1, 1], R[2, 2])))            # near 180 deg the axis comes from the symmetric part
    c = 0.5 * (R[:, k] + R[k]) - math.cos(a) * np.eye(3)[k]
    c /= np.linalg.norm(c)
    return a * (c if c @ v >= 0 else -c)


def rot_exp(v):
    a = math.sqrt(v @ v)
    if a < 1e-9:
        return np.eye(3)
    x, y, z = v / a
    K = np.array(((0, -z, y), (z, 0, -x), (-y, x, 0)))
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * (K @ K)


def cross(a, b):
    """Row-wise cross product; numpy's own is several times slower on small arrays."""
    a0, a1, a2, b0, b1, b2 = a[..., 0], a[..., 1], a[..., 2], b[..., 0], b[..., 1], b[..., 2]
    out = np.empty(np.broadcast_shapes(a.shape, b.shape))
    out[..., 0], out[..., 1], out[..., 2] = a1 * b2 - a2 * b1, a2 * b0 - a0 * b2, a0 * b1 - a1 * b0
    return out


def yaw_mat(a):
    c, s = math.cos(a), math.sin(a)
    return np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))


def pitch_mat(a):
    c, s = math.cos(a), math.sin(a)
    return np.array(((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)))


def min_jerk(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * u * (10 + u * (6 * u - 15))


# ------------------------------------------------------------------ kinematics
class Pose:
    """One solved configuration: link origins O, rotations R, joint axes A, link masses' centres C, all in world."""
    __slots__ = ("p", "Rp", "O", "R", "A", "C", "com")


class Tree:
    def __init__(self, path=None, table=None):
        t = table or json.loads(Path(path or Path(__file__).with_name("g1_tree.json")).read_text())
        L = t["links"]
        self.parent = [l["parent"] for l in L]
        self.pos = np.array([l["pos"] for l in L])
        self.axis = np.array([l["axis"] for l in L])
        self.com0 = np.array([l["com"] for l in L])
        self.mass = np.array([l["mass"] for l in L])
        self.pm, self.pc = t["pelvis"]["mass"], np.array(t["pelvis"]["com"])
        self.M = self.pm + self.mass.sum()
        self.lo, self.hi = np.array([l["range"] for l in L]).T
        R0 = np.array([l["rot"] for l in L])
        K = np.zeros((29, 3, 3))
        x, y, z = self.axis.T
        K[:, 0, 1], K[:, 0, 2], K[:, 1, 0], K[:, 1, 2], K[:, 2, 0], K[:, 2, 1] = -z, y, z, -x, -y, x
        self.R0, self.K1, self.K2 = R0, R0 @ K, R0 @ K @ K
        self.sub = np.zeros((29, 29))                        # sub[j, i]: link i hangs on joint j
        for i in range(29):
            j = i
            while j >= 0:
                self.sub[j, i] = 1.0
                j = self.parent[j]
        self.subm = self.sub * self.mass

    def solve(self, q, p, Rp):
        q = q[:29]
        loc = self.R0 + np.sin(q)[:, None, None] * self.K1 + (1 - np.cos(q))[:, None, None] * self.K2
        O, R = np.empty((29, 3)), np.empty((29, 3, 3))
        for i, k in enumerate(self.parent):
            if k < 0:
                O[i], R[i] = p + Rp @ self.pos[i], Rp @ loc[i]
            else:
                O[i], R[i] = O[k] + R[k] @ self.pos[i], R[k] @ loc[i]
        s = Pose()
        s.p, s.Rp, s.O, s.R = p, Rp, O, R
        s.A = np.einsum("nij,nj->ni", R, self.axis)
        s.C = O + np.einsum("nij,nj->ni", R, self.com0)
        s.com = (self.mass @ s.C + self.pm * (p + Rp @ self.pc)) / self.M
        return s

    def jac(self, s, joints, point):
        """6 x n: velocity then angular velocity of a point carried by all the given joints."""
        A = s.A[joints]
        return np.concatenate((cross(A, point - s.O[joints]), A), 1).T

    def gravity(self, s, load=None):
        """Torque each joint needs to hold what hangs on it, the pelvis being fixed. load: {joint index: (kg, world point)}."""
        m, mc = self.subm.sum(1), self.subm @ s.C
        if load:
            for j, (kg, at) in load.items():
                m, mc = m + self.sub[:, j] * kg, mc + self.sub[:, j, None] * kg * at
        r = mc - m[:, None] * s.O
        return G * (s.A[:, 1] * -r[:, 0] + s.A[:, 0] * r[:, 1])  # A . (r x -g) with the sign of a holding torque


# ------------------------------------------------------------------ the body
class Line:
    """Minimum-jerk straight move of one hand, position and rotation together."""

    def __init__(self, p0, R0, p1, R1, seconds):
        self.p0, self.R0, self.p1, self.T, self.t = p0, R0, p1, max(seconds, 0.02), 0.0
        self.w = rot_log(R1 @ R0.T)
        self.R1 = R1

    def step(self, dt):
        self.t += dt
        u = min_jerk(self.t / self.T)
        return self.p0 + u * (self.p1 - self.p0), rot_exp(u * self.w) @ self.R0

    done = property(lambda self: self.t >= self.T)


class Arms:
    EVERY = 2                                    # solve on every second tick; the command is held between

    def __init__(self, tree=None, height=0.0, rot_weight=0.35, far=False):
        """far: for a hand that works at the edge of its reach (fetch.py). The arm unfolds when it is folded wrongly, does not go overhead,
        forgets corrections wound up on places it cannot reach, and wide feet do not pull the body aside. Off, nothing changes for others."""
        self.far = far
        self.tree = tree or Tree()
        self.cmd = self.meas = None
        self.height, self.rot_weight = height, rot_weight
        self.fingers = np.zeros(14)
        self.finger_tau = np.zeros(14)
        self.finger_kp, self.finger_kd = np.full(14, 6.0), np.full(14, 0.25)
        self.lo = self.tree.lo + 0.03
        self.hi = self.tree.hi - 0.03
        self.lo[12:15], self.hi[12:15] = (-0.9, -0.3, -0.15), (0.9, 0.3, 0.45)
        self.hi[16], self.lo[23] = 1.75, -1.75   # further out the upper arm lies beside the head and flips
        if far:
            self.lo[[15, 22]] = -2.0             # higher and the arm comes from overhead, elbow straight, and finds no way back
        self.hi[[18, 25]] = 1.28                 # a straighter elbow has no strength and no way back
        self.reset()

    def reset(self):
        self.ready = False
        self.n = 0
        self.line = {"l": None, "r": None}
        self.goal = {"l": None, "r": None}       # (p, R, tool) of a hand in task control; None: joint control
        self.joint_goal, self.joint_rate = {}, 1.6
        self.rw = {"l": self.rot_weight, "r": self.rot_weight}   # falls while a hand cannot reach: the place matters more than the angle
        self.firm = {"l": False, "r": False}
        self.trim = {"l": np.zeros(3), "r": np.zeros(3)}
        self.give = 0.2
        self.rest, self.rest_waist = dict(REST), np.zeros(3)     # posture the null space drifts to; a skill may set its own
        self.press = {}                          # side -> (force in N, world vector) the hand should put on things, on top of its moves
        self.waist_goal = np.zeros(3)            # where the waist goes while no hand is in task control
        self.keep = False                        # hold on to the rest posture even where the hand cannot reach
        self.load = {}                           # side -> kg carried at the pinch point
        self.lean, self.bow = np.zeros(2), 0.0   # wanted CoM offset from the sole centre (m, feet frame), pelvis pitch
        self.lean_now, self.bow_now, self.h_now = np.zeros(2), 0.0, 0.0
        self.com_i = np.zeros(2)
        self.com_v, self.off_v, self.com_last = np.zeros(2), np.zeros(2), None
        self.force = {"l": np.zeros(3), "r": np.zeros(3)}
        self.tipping = 0
        self.worktop = None                      # height of the surface being worked over, if there is one
        self.out = None

    # ---- what a skill asks for
    def tool(self, side, name):
        x, y, z = TOOLS[name] if isinstance(name, str) else name
        return np.array((x, y * SIGN[side], z))

    def where(self, side, tool="pinch", body="meas"):
        """(position, rotation) of the hand now, measured, or as commanded with body="cmd"."""
        s = self.meas if body == "meas" else self.cmd
        k = ARM[side][-1]
        return s.O[k] + s.R[k] @ self.tool(side, tool), s.R[k]

    def reach(self, side, pos, R=None, tool="pinch", seconds=None, speed=0.35, firm=False):
        """Move the hand's tool point in a straight line to a world position (and rotation). Where both cannot be had the angle
        gives way, unless firm."""
        g = self.goal[side]
        t = self.tool(side, tool)
        if g is None:                            # leaving joint control: start from the commanded pose
            p0, R0 = self.where(side, tool, "cmd")
            self.trim[side][:] = 0
        else:
            p0, R0 = g[0] + g[1] @ (t - g[2]), g[1]
        pos = np.array(pos, float)
        R = R0 if R is None else np.array(R, float)
        if seconds is None:
            far = np.linalg.norm(pos - p0)
            seconds = max(0.25, 1.875 * far / speed, np.linalg.norm(rot_log(R @ R0.T)) / 1.2)
        self.goal[side] = (p0, R0, t)
        self.rw[side], self.firm[side] = self.rot_weight, firm
        self.line[side] = Line(p0, R0, pos, R, seconds)
        self.joint_goal.pop(side, None)

    def halt(self, side):
        """Stop a move where the hand has got to."""
        self.line[side] = None

    def moving(self, side):
        return self.line[side] is not None or side in self.joint_goal

    def pose(self, side, q, rate=1.6):
        """Joint-space move of one arm."""
        self.joint_goal[side] = np.array(q, float)
        self.joint_rate = rate
        self.goal[side] = self.line[side] = None

    def lag(self, side):
        """How far the hand is from where it was told to be, world vector."""
        g = self.goal[side]
        if g is None:
            return np.zeros(3)
        k = ARM[side][-1]
        return g[0] - (self.meas.O[k] + self.meas.R[k] @ g[2])

    # ---- the loop
    def _plant(self, q):
        """Take the feet as they stand for the fixed base of the command body."""
        s = self.meas
        self.feet = [(s.O[k].copy(), s.R[k].copy()) for k in (5, 11)]
        yaws = [math.atan2(R[1, 0], R[0, 0]) for _, R in self.feet]
        a = yaws[0] + 0.5 * math.remainder(yaws[1] - yaws[0], math.tau)
        self.feet = [(np.array((p[0], p[1], p[2])), yaw_mat(y)) for (p, _), y in zip(self.feet, yaws)]     # soles are flat on the floor
        self.Yaw = yaw_mat(a)
        self.sole = 0.5 * sum(p + R @ SOLE for p, R in self.feet)
        if self.far:                             # feet left wide apart by the last step: stay over the place the body came to
            half = 0.5 * abs((self.Yaw.T @ (self.feet[0][0] - self.feet[1][0]))[1])
            room = min(max(half - 0.09, 0.0), 0.12)
            self.lean = np.array((0.0, min(max(float((self.Yaw.T @ (s.com - self.sole))[1]), -room), room)))
            self.lean_now = self.lean.copy()
        self.q = np.clip(q[:29], self.tree.lo, self.tree.hi)
        self.p, self.h0 = s.p.copy(), s.p[2]
        self.R = self.Yaw.copy()
        self.p_off = self.p[:2] - s.com[:2]
        self.ready = True

    def _legs(self, q, dt):
        """Move the command pelvis so that the command CoM stands over the soles, then the legs under it."""
        self.lean_now += np.clip(self.lean - self.lean_now, -0.03 * dt, 0.03 * dt)
        self.bow_now += min(max(self.bow - self.bow_now, -0.25 * dt), 0.25 * dt)
        self.h_now += min(max(self.height - self.h_now, -0.05 * dt), 0.05 * dt)
        want = self.sole[:2] + (self.Yaw[:2, :2] @ (self.lean_now + self.com_i))
        off = self.cmd.p[:2] - self.cmd.com[:2]
        self.p_off += np.clip(off - self.p_off, -0.6 * dt, 0.6 * dt)
        target = np.array((*(want + self.p_off), self.h0 + self.h_now))
        self.p += np.clip(target - self.p, -0.3 * dt, 0.3 * dt)
        self.R = self.Yaw @ pitch_mat(self.bow_now)
        s = self.cmd
        dp = self.p - s.p
        for (fp, fR), leg in zip(self.feet, LEG):
            k = leg[-1]
            e = np.concatenate((fp - s.O[k] - dp, rot_log(fR @ s.R[k].T)))
            J = self.tree.jac(s, leg, s.O[k])
            q[leg] += np.clip(np.linalg.solve(J.T @ J + 1e-5 * np.eye(6), J.T @ e), -0.02, 0.02)
        return q

    def _reach(self, q, side, dt, waist):
        """One damped least-squares step of the working arm (and the waist, if this arm owns it)."""
        p, R, tool = self.goal[side]
        if self.line[side]:
            p, R = self.line[side].step(dt)
            self.goal[side] = (p, R, tool)
            if self.line[side].done:
                self.line[side] = None
        s, k = self.cmd, ARM[side][-1]
        J_ids = np.concatenate((WAIST, ARM[side])) if waist else ARM[side]
        tip = s.O[k] + s.R[k] @ tool
        miss = p + self.trim[side] - tip
        if miss @ miss > 0.003 ** 2 and self.line[side] is None and not self.firm[side]:
            self.rw[side] = max(self.rw[side] * (1 - 5 * dt), 0.004)
        rw = self.rw[side]
        wrist = p - R @ tool - s.O[ARM[side][0]]                 # from the shoulder to where the wrist should be
        near = self.far and wrist @ wrist < 0.40 ** 2            # within easy reach: if it does not get there it is folded wrongly, not too short
        rest_gain, damp = (0.02, 4e-4) if self.keep or near or rw > 0.9 * self.rot_weight else (0.002, 1e-4)      # stretched: every bit of reach goes to the hand
        e = np.concatenate((np.clip(miss, -0.05, 0.05), np.clip(rw * rot_log(R @ s.R[k].T), -0.1, 0.1)))
        J = self.tree.jac(s, J_ids, tip)
        J[3:] *= rw
        rest = np.concatenate((self.rest_waist, self.rest[side])) if waist else self.rest[side]
        cost = np.concatenate(((6.0, 6.0, 3.0), np.ones(7))) if waist else np.ones(7)         # the waist moves when the arm cannot
        lift = 0.0
        if self.worktop is not None:             # keep the elbow off the worktop, with whatever freedom the hand leaves
            j = ARM[side][3]
            low = self.worktop + 0.10 - s.O[j][2]
            if low > 0:
                lift = 0.6 * min(low, 0.1) * self.tree.jac(s, J_ids, s.O[j])[2] * (s.O[k][2] > self.worktop)
                lift[-4:] = 0.0                  # only joints above the elbow move it
                lift[:len(J_ids) - 7] *= 0.3
        free = np.ones(len(J_ids), bool)
        for _ in range(3):                       # a joint that would pass its limit is put on it and the rest solved again
            W = np.where(free, 1.0 / cost, 0.0)
            JW = J * W
            A = np.linalg.inv(JW @ J.T + damp * np.eye(6))
            null = rest_gain * (rest - q[J_ids]) + lift
            dq = W * (J.T @ (A @ (e - J @ (null * free)))) + null * free
            bad = free & ((q[J_ids] + dq < self.lo[J_ids]) & (dq < 0) | (q[J_ids] + dq > self.hi[J_ids]) & (dq > 0))
            if not bad.any():
                break
            free &= ~bad
        q[J_ids] += np.clip(np.where(free, dq, 0.0), -3.0 * dt, 3.0 * dt)
        err = p - (self.meas.O[k] + self.meas.R[k] @ tool)
        if np.abs(self.force[side]).max() < 6.0 and np.linalg.norm(err) < 0.04:
            self.trim[side] = np.clip(self.trim[side] + 3.0 * dt * err, -0.03, 0.03)
        if self.far and self.line[side] is None and miss @ miss > 0.01 ** 2:
            self.trim[side] = self.trim[side] * (1 - 6.0 * dt)      # out of reach: a correction wound up here would spoil the next reach
        return q

    def _forces(self, tau, s, grav):
        for side in "lr":
            ids = ARM[side]
            k = ids[-1]
            J = self.tree.jac(s, ids, s.O[k] + s.R[k] @ self.tool(side, "palm"))[:3]
            f = np.linalg.solve(J @ J.T + 1e-3 * np.eye(3), J @ (grav[ids] - tau[ids]))        # what the world does to the hand
            self.force[side] += 0.10 * (f - self.force[side])

    def tick(self, state):
        b, mot = state["body"], state["motors"]
        self.n += 1
        if self.out is not None and self.n % self.EVERY:
            return self.out
        q, tau = np.asarray(mot["q"], float), np.asarray(mot["tau"], float)
        T, dt = self.tree, DT * self.EVERY
        self.q_meas, self.dq_meas = q, np.asarray(mot["dq"], float)
        self.meas = m = T.solve(q, np.asarray(b["pelvis_pos"], float), quat_mat(b["pelvis_quat"]))
        if not self.ready:
            self._plant(q)
        if sum(b.get("foot_fn") or (0.0,)) > 200 and self.n > 100:      # feet creep under load: follow them slowly
            for i, k in enumerate((5, 11)):
                (fp, fR), R = self.feet[i], m.R[k]
                turn = math.remainder(math.atan2(R[1, 0], R[0, 0]) - math.atan2(fR[1, 0], fR[0, 0]), math.tau)
                self.feet[i] = (fp + 0.5 * dt * (np.array((m.O[k][0], m.O[k][1], fp[2])) - fp), yaw_mat(0.5 * dt * turn) @ fR)
            self.sole = 0.5 * sum(p + R @ SOLE for p, R in self.feet)
            f = self.feet[0][1] + self.feet[1][1]
            self.Yaw = yaw_mat(math.atan2(f[1, 0], f[0, 0]))
        self.cmd = s = T.solve(self.q, self.p, self.R)
        # balance: what the true centre of mass does
        if self.com_last is not None:
            self.off_v += 0.12 * ((m.com[:2] - m.p[:2] - self.com_last) / dt - self.off_v)
        self.com_last = m.com[:2] - m.p[:2]
        self.com_v = np.asarray(b["pelvis_vel"], float)[:2] + self.off_v
        want = self.sole[:2] + self.Yaw[:2, :2] @ self.lean_now
        err, vel = self.Yaw[:2, :2].T @ (m.com[:2] - want), self.Yaw[:2, :2].T @ self.com_v
        self.com_i = np.clip(self.com_i - 0.8 * dt * err, -0.03, 0.03)
        cap = err + self.lean_now + vel * math.sqrt(m.com[2] / G)      # capture point from the sole centre
        width = 0.5 * abs((self.Yaw.T @ (self.feet[0][0] - self.feet[1][0]))[1]) + HALF
        out = max(cap[0] - (FRONT - SOLE[0]), -cap[0] - (BACK + SOLE[0]), abs(cap[1]) - width)
        self.margin = -out
        self.tipping = self.tipping + 1 if out > 0.04 else 0
        # arms and waist, then the legs under them
        q1 = self.q.copy()
        work = [x for x in "rl" if self.goal[x] is not None]
        for i, side in enumerate(work):
            q1 = self._reach(q1, side, dt, waist=i == 0)
        if not work:
            q1[WAIST] += np.clip(self.waist_goal - q1[WAIST], -2.5 * dt, 2.5 * dt) if self.waist_goal.any() else np.clip(-q1[WAIST], -0.8 * dt, 0.8 * dt)
        for side, g in list(self.joint_goal.items()):
            ids = ARM[side]
            q1[ids] += np.clip(g - q1[ids], -self.joint_rate * dt, self.joint_rate * dt)
            if np.abs(g - q1[ids]).max() < 1e-3:
                del self.joint_goal[side]
        q1 = self._legs(q1, dt)
        dq = (q1 - self.q) / dt
        self.q = q1
        # feed-forward: gravity on everything, the ground pushing at the soles under the centre of mass
        load = {ARM[x][-1]: (kg, self.where(x, "pinch")[0]) for x, kg in self.load.items() if kg}
        grav = T.gravity(m, load)
        self._forces(tau, m, T.gravity(m) if load else grav)
        ff = np.zeros(43)
        ff[:29] = grav
        W = (T.M + sum(self.load.values())) * G
        # where the pressure point has to be to bring the centre of mass back: spring and damper on it, as a shift from right below it
        push = (STIFF * err + DAMP * vel) * m.com[2] / W
        ahead = min(max(err[0] + self.lean_now[0] + push[0], -0.07), 0.07)
        lat = self.Yaw[:2, 1]
        l, r = m.O[5][:2] @ lat, m.O[11][:2] @ lat
        share = min(max((m.com[:2] @ lat + push[1] - r) / (l - r), 0.0), 1.0)
        for (fp, fR), leg, w in zip(self.feet, LEG, (share, 1 - share)):
            cop = fp + fR @ SOLE + self.Yaw @ np.array((ahead, 0.0, 0.0))
            ff[leg] -= W * w * self.tree.jac(m, leg, cop)[2]
        for x, F in self.press.items():
            ids = np.concatenate((WAIST, ARM[x]))
            ff[ids] += T.jac(m, ids, self.where(x, "tip")[0])[:3].T @ F
        if state["body"].get("foot_fn") and sum(b["foot_fn"]) < 60:
            ff[:12] = grav[:12]
        qc, dqc = np.empty(43), np.zeros(43)
        qc[:29], qc[29:] = self.q, self.fingers
        dqc[:29] = np.clip(dq, -4, 4)
        ff[29:] = self.finger_tau
        kp, kd = KP.copy(), KD.copy()
        for x in self.press:                     # where a set force is wanted the springs give way to it
            kp[[12, *ARM[x][[0, 2]]]] *= self.give
        kp[29:], kd[29:] = self.finger_kp, self.finger_kd
        self.out = {"q": qc, "dq": dqc, "kp": kp, "kd": kd, "tau": np.clip(ff, -TAU, TAU)}
        return self.out
