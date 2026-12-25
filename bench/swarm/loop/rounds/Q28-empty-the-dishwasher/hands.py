"""The body: hand paths in, joint targets out. Q23's whole-body solver, now with the direction of the hand and the wrist's three joints.

A path is a list of knots (seconds, x, y, z, pitch, roll, grip). x, y, z place the pinch point (between thumb and fingers) in metres from the
ankles, y toward the working hand's side. pitch is how far the fingers point down; roll turns the hand about its fingers: 0 puts the thumb on the
inner side, +90 turns the palm down, -90 turns it up. grip runs from 0 (open) to 1 (closed).
"""
import math

import mujoco
import numpy as np

import washer
from washer import N_BODY

PINCH = np.array([.14, -.032, 0.])                                       # in the left wrist's frame; the right one is its mirror image
WEIGHT_AT = .045
TILT = math.radians(68)
GAIN, TURN, DAMP, SERVO = 4., 1., .004, math.radians(50)
TRIM, TRIM_MAX = .4, math.radians(15)
P, D, TOES = 3., .8, math.radians(15)
# hip, knee, ankle, waist, shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw: radians, signs of the left arm
QLOW = np.radians([-140., 0., -48., -25., -165., -20., -100., -55., -110., -88., -88.])
QHIGH = np.radians([20., 150., 25., 29., 60., 100., 100., 115., 110., 88., 88.])
LIKE = np.radians([-60., 0., 0., 12., -60., 12., 0., 50., 0., 0., 0.])
TALL = np.radians([-5., 0., 0., 2., -30., 12., 0., 40., 0., 0., 0.])     # the same when the hand is at counter height
CARE = np.array([.10, .5, .15, .3, .10, .3, .3, .10, .10, .3, .3])
STAND = np.zeros(11)
OPEN = np.radians([0., 0., 0., 0., 0., 0., 0.])                         # thumb x3, middle x2, index x2
SHUT = np.radians([0., 60., 100., -20., 0., -20., 0.])


def hand_axes(pitch, roll):
    """Columns: where the fingers point, the hand's y, the hand's z. Left hand, x ahead, y left, z up."""
    c, s = math.cos(pitch), math.sin(pitch)
    x, y = np.array([c, 0., -s]), np.array([0., 1., 0.])
    z = np.cross(x, y)
    return np.stack([x, math.cos(roll) * y + math.sin(roll) * z, math.cos(roll) * z - math.sin(roll) * y], 1)


class Solver:
    """Damped least squares with exact derivatives, both feet flat. Always works on the left hand."""
    def __init__(self):
        m, names, aa, *_ = washer._model()
        self.m, self.d, self.names = m, mujoco.MjData(m), names
        self.qa = np.array([m.joint(n).qposadr[0] for n in names])
        self.root = m.jnt_qposadr[0]
        ids = lambda i: m.joint(names[i]).id                          # noqa: E731
        self.groups = [[ids(0), ids(6)], [ids(3), ids(9)], [ids(4), ids(10)], [ids(14)], *[[ids(i)] for i in range(15, 22)]]
        self.foot = [m.body(f"{s}_ankle_roll_link").id for s in ("left", "right")]
        self.wrist = m.body("left_wrist_yaw_link").id
        self.kp = m.actuator_gainprm[aa, 0].copy()
        self.index = [0, 3, 4, 6, 9, 10, 14, *range(15, 22), *range(22, 29)]
        self.robot = 1
        self.total = float(m.body_subtreemass[1])
        self.lift = 0.
        self.lift = float(self.pose(np.zeros(11))[3][2])

    def full(self, q, side=0):
        out = np.zeros(43)
        for leg in (0, 6):
            out[leg], out[leg + 3], out[leg + 4] = q[0], q[1], q[2]
        out[14] = q[3]
        a, s = 15 + 7 * side, (1, -1)[side]
        out[a:a + 7] = q[4], s * q[5], s * q[6], q[7], s * q[8], q[9], s * q[10]
        return out

    def pose(self, q, side=0):
        """Pinch point, hand axes and mass centre seen from the flat feet."""
        m, d = self.m, self.d
        d.qpos[:] = m.qpos0
        d.qpos[self.root:self.root + 7] = 0, 0, .79, 1, 0, 0, 0
        d.qpos[self.qa] = self.full(q, side)
        mujoco.mj_kinematics(m, d)
        mujoco.mj_comPos(m, d)
        F, p = d.xmat[self.foot[0]].reshape(3, 3), d.xpos[self.foot].mean(0)
        W = d.xmat[self.wrist].reshape(3, 3)
        pinch = d.xpos[self.wrist] + W @ PINCH
        return F.T @ (pinch - p) + [0, 0, self.lift], F.T @ W, F.T @ (d.subtree_com[self.robot] - p), p

    def residual(self, q, goal, axes, like):
        at, W, com, _ = self.pose(q)
        return np.r_[(at - goal) / .01, (W[:, 0] - axes[:, 0]) / .06, (W[:, 1] - axes[:, 1]) / .06, (com[0] - WEIGHT_AT) / .01,
                     max(0., -q[0] - q[1] - q[2] - TILT) / .02, CARE * (q - like)]

    def solve(self, goal, axes, knee, q0, steps=10):
        low, q = min(1., max(0., (.95 - goal[2]) / .45)), q0.copy()
        like = TALL + (LIKE - TALL) * low
        like[1] = knee * low
        r = self.residual(q, goal, axes, like)
        for _ in range(steps):
            J = np.empty((len(r), 11))
            for i in range(11):
                dq = q.copy()
                dq[i] += 1e-4
                J[:, i] = (self.residual(dq, goal, axes, like) - r) / 1e-4
            q = np.clip(q + np.clip(np.linalg.solve(J.T @ J + .05 * np.eye(11), -J.T @ r), -.4, .4), QLOW, QHIGH)
            new = self.residual(q, goal, axes, like)
            done = abs(new @ new - r @ r) < 1e-3
            r = new
            if done:
                break
        return q

    def command(self, q, side):
        """Joint targets that hold `q` still: motors sag under weight, so each aims past its angle by weight / stiffness."""
        m, d = self.m, self.d
        self.pose(q, side)
        out = self.full(q, side)
        g = d.xmat[self.foot[0]].reshape(3, 3) @ np.array([0., 0., -9.81])
        total, whole = self.total, d.subtree_com[self.robot] * self.total
        for i in self.index:
            j = m.joint(self.names[i]).id
            b, a, c = m.jnt_bodyid[j], d.xaxis[j], d.xanchor[j]
            mass, first = float(m.body_subtreemass[b]), d.subtree_com[b] * m.body_subtreemass[b]
            if i < 12:
                other = m.jnt_bodyid[m.joint(self.names[(i + 6) % 12]).id]
                rest = total - mass - m.body_subtreemass[other]
                centre = (whole - first - d.subtree_com[other] * m.body_subtreemass[other]) / rest
                centre = centre - np.array([0., centre[1] - c[1], 0.])
                torque = a @ np.cross(centre - c, rest * g) / 2
            else:
                torque = -a @ np.cross(first / mass - c, mass * g)
            out[i] += torque / self.kp[i]
        return out


_SOLVER = None


def solver():
    global _SOLVER
    _SOLVER = _SOLVER or Solver()
    return _SOLVER


def ease(a):
    a = min(1., max(0., a))
    return a * a * (3 - 2 * a)


class Follow:
    """Plays one path. `begin` is where the last path ended, so that paths can be chained."""
    def __init__(self, knots, s, knee=20., begin=None, home=False):
        S, self.side, sign = solver(), s["side"], (1, -1)[s["side"]]
        self.sign, self.t0, self.x0 = sign, s["t"], s["x0"]
        q = STAND if begin is None else begin["q"]
        self.first = np.r_[0., S.pose(q)[0], 0., 0., 0.] if begin is None else begin["knot"]
        rows, qs, last = [self.first.copy()], [q], self.first
        rows[0][0] = 0.
        q = LIKE.copy() if begin is None else q
        t = 0.
        for k in knots:                                                 # a straight line for the hand, solved every 4 cm or 15 degrees
            k = np.asarray(k, float)
            n = 1 if begin is None and len(qs) == 1 else max(1, math.ceil(max(np.linalg.norm(k[1:4] - last[1:4]) / .04, np.abs(k[4:6] - last[4:6]).max() / 15)))
            for i in range(1, n + 1):
                row = last + (k - last) * i / n
                q = S.solve(row[1:4], hand_axes(math.radians(row[4]), math.radians(row[5])), math.radians(knee), q, 40 if len(qs) == 1 and begin is None else 8)
                row[0] = t + k[0] * i / n
                rows.append(row)
                qs.append(q)
            t, last = t + k[0], k
        self.rows, self.qs = np.array(rows), np.array(qs)
        self.legs = np.cumsum([0.] + [k[0] for k in knots])             # each knot starts and ends slowly
        self.plan = np.array([S.full(x, self.side) for x in qs])
        self.cmds = np.array([S.command(x, self.side) for x in qs])
        self.length = t
        self.end = {"q": qs[-1], "knot": rows[-1]}
        self.free = begin is None
        self.fix = np.zeros(7) if begin is None else begin["fix"]
        self.trim = np.zeros(43) if begin is None else begin["trim"]
        self.last = None if begin is None else begin["last"]
        a = 15 + 7 * self.side
        m, d = S.m, None
        self.arm, self.joints = slice(a, a + 7), [m.joint(S.names[i]).id for i in range(a, a + 7)]
        self.trimmed = [0, 3, 6, 9, 14]

    def done(self, s):
        return s["t"] - self.t0 >= self.length

    def leave(self):
        return dict(self.end, fix=self.fix, trim=self.trim, last=self.last)

    def act(self, s):
        t = min(max(s["t"] - self.t0, 0.), self.length - 1e-9)
        leg = int(np.searchsorted(self.legs, t, side="right")) - 1
        a, b = self.legs[leg], self.legs[leg + 1]
        t = a + (b - a) * ease((t - a) / (b - a))
        i = min(int(np.searchsorted(self.rows[:, 0], t, side="right")) - 1, len(self.rows) - 2)
        f = (t - self.rows[i, 0]) / max(1e-9, self.rows[i + 1, 0] - self.rows[i, 0])
        mix = lambda x: x[i] + (x[i + 1] - x[i]) * f                    # noqa: E731
        plan, q, want = mix(self.plan), mix(self.cmds), mix(self.rows)
        self.trim[self.trimmed] = np.clip(self.trim + .01 * TRIM * (plan - s["q"]), -TRIM_MAX, TRIM_MAX)[self.trimmed]
        q = q + self.trim
        if self.free and leg == 0:                                      # from standing: no servo on the way to the first knot
            self.fix *= .97
        else:
            M = np.diag([1., self.sign, 1.])
            goal = M @ want[1:4] + [self.x0, 0., 0.]
            axes = M @ hand_axes(math.radians(want[4]), math.radians(want[5])) @ M
            at = s["wrist"] + s["R"] @ (M @ PINCH)
            e = np.clip(goal - at, -.08, .08)
            turn = np.clip(.5 * sum(np.cross(s["R"][:, k], axes[:, k]) for k in range(3)), -.5, .5)
            J = np.concatenate([np.cross(s["axes"], at - s["anchors"]).T, .15 * s["axes"].T])
            back = J.T @ np.linalg.inv(J @ J.T + DAMP * np.eye(6))
            idle = self.fix - back @ (J @ self.fix)                     # the part that does not move the hand fades
            self.fix = np.clip(self.fix + .01 * GAIN * back @ np.r_[e, .15 * TURN * turn] - .02 * idle, -SERVO, SERVO)
        v = 0. if self.last is None else (s["weight"] - self.last) / .01
        self.last = s["weight"]
        toes = max(-TOES, min(TOES, P * (s["weight"] - WEIGHT_AT) + D * v))
        q[4] += toes
        q[10] += toes
        q[self.arm] += self.fix
        g = OPEN + (SHUT - OPEN) * min(1., max(0., want[6]))
        fingers = N_BODY + 7 * self.side
        q[fingers] = g[0]
        q[fingers + 1:fingers + 7] = self.sign * g[1:]
        return q
