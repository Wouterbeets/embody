"""Robot core: the single 43-DOF G1 model. Pure stdlib, no simulator truth.

One kinematic tree, one CoM, one limit policy, one motor curve, one fixture Frame,
one per-tick feature dict. World frame is z-up; quaternions are (w, x, y, z);
`pelvis_angvel` arrives in the PELVIS frame and is rotated to world here, once.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

DT = 0.002
N, N_BODY = 43, 29
SPEC_PATHS = ("/run/robot/spec.json", "/live/spec.json")

L_LEG, R_LEG = tuple(range(0, 6)), tuple(range(6, 12))   # hip P R Y, knee, ankle P R
WAIST = (12, 13, 14)                                     # yaw, roll, pitch
L_ARM, R_ARM = tuple(range(15, 22)), tuple(range(22, 29))  # shoulder P R Y, elbow, wrist R P Y
L_HAND, R_HAND = tuple(range(29, 36)), tuple(range(36, 43))  # thumb 0 1 2, middle 0 1, index 0 1

# (link, parent row, joint index, axis 0/1/2, offset in parent, fixed quat or None, mass, link CoM)
# Extracted from the robot's own URDF tree; fingers are lumped into the wrist at zero pose.
LINKS = (
    ('pelvis', -1, -1, 0, (0.0, 0.0, 0.0), None, 3.813, (0.0, 0.0, -0.07605)),
    ('l_hip_pitch', 0, 0, 1, (0.0, 0.064452, -0.1027), None, 1.35, (0.002741, 0.047791, -0.02606)),
    ('l_hip_roll', 1, 1, 0, (0.0, 0.052, -0.030465), (0.9961787, 0.0, -0.0873386, 0.0), 1.52, (0.029812, -0.001045, -0.087934)),
    ('l_hip_yaw', 2, 2, 2, (0.025001, 0.0, -0.12412), None, 1.702, (-0.057709, -0.010981, -0.15078)),
    ('l_knee', 3, 3, 1, (-0.078273, 0.0021489, -0.17734), (0.9961787, 0.0, 0.0873386, 0.0), 1.932, (0.005457, 0.003964, -0.12074)),
    ('l_ankle_pitch', 4, 4, 1, (0.0, -9.44e-05, -0.30001), None, 0.074, (-0.007269, 0.0, 0.011137)),
    ('l_ankle_roll', 5, 5, 0, (0.0, 0.0, -0.017558), None, 0.608, (0.026505, 0.0, -0.016425)),
    ('r_hip_pitch', 0, 6, 1, (0.0, -0.064452, -0.1027), None, 1.35, (0.002741, -0.047791, -0.02606)),
    ('r_hip_roll', 7, 7, 0, (0.0, -0.052, -0.030465), (0.9961787, 0.0, -0.0873386, 0.0), 1.52, (0.029812, 0.001045, -0.087934)),
    ('r_hip_yaw', 8, 8, 2, (0.025001, 0.0, -0.12412), None, 1.702, (-0.057709, 0.010981, -0.15078)),
    ('r_knee', 9, 9, 1, (-0.078273, -0.0021489, -0.17734), (0.9961787, 0.0, 0.0873386, 0.0), 1.932, (0.005457, -0.003964, -0.12074)),
    ('r_ankle_pitch', 10, 10, 1, (0.0, 9.44e-05, -0.30001), None, 0.074, (-0.007269, 0.0, 0.011137)),
    ('r_ankle_roll', 11, 11, 0, (0.0, 0.0, -0.017558), None, 0.608, (0.026505, 0.0, -0.016425)),
    ('waist_yaw', 0, 12, 2, (0.0, 0.0, 0.0), None, 0.244, (0.003964, 0.0, 0.018769)),
    ('waist_roll', 13, 13, 0, (-0.0039635, 0.0, 0.035), None, 0.047, (0.0, -0.000236, 0.010111)),
    ('torso', 14, 14, 1, (0.0, 0.0, 0.019), None, 9.598, (0.003317, 0.000262, 0.179856)),
    ('l_shoulder_pitch', 15, 15, 1, (0.0039563, 0.10022, 0.23778), (0.9902641, 0.139201, 1.39e-05, -9.87e-05), 0.718, (0.0, 0.035892, -0.011628)),
    ('l_shoulder_roll', 16, 16, 0, (0.0, 0.038, -0.013831), (0.9902682, -0.139172, 0.0, 0.0), 0.643, (-0.000227, 0.00727, -0.063243)),
    ('l_shoulder_yaw', 17, 17, 2, (0.0, 0.00624, -0.1032), None, 0.734, (0.010773, -0.002949, -0.072009)),
    ('l_elbow', 18, 18, 1, (0.015783, 0.0, -0.080518), None, 0.6, (0.064956, 0.004454, -0.010062)),
    ('l_wrist_roll', 19, 19, 0, (0.1, 0.0018879, -0.01), None, 0.08544, (0.017139, 0.000538, 0.0)),
    ('l_wrist_pitch', 20, 20, 1, (0.038, 0.0, 0.0), None, 0.48405, (0.023, -0.001117, -0.001117)),
    ('l_wrist_yaw', 21, 21, 2, (0.046, 0.0, 0.0), None, 0.78112, (0.098834, -0.004431, -8.9e-05)),
    ('r_shoulder_pitch', 15, 22, 1, (0.0039563, -0.10021, 0.23778), (0.9902641, -0.139201, 1.39e-05, 9.87e-05), 0.718, (0.0, -0.035892, -0.011628)),
    ('r_shoulder_roll', 23, 23, 0, (0.0, -0.038, -0.013831), (0.9902682, 0.139172, 0.0, 0.0), 0.643, (-0.000227, -0.00727, -0.063243)),
    ('r_shoulder_yaw', 24, 24, 2, (0.0, -0.00624, -0.1032), None, 0.734, (0.010773, 0.002949, -0.072009)),
    ('r_elbow', 25, 25, 1, (0.015783, 0.0, -0.080518), None, 0.6, (0.064956, -0.004454, -0.010062)),
    ('r_wrist_roll', 26, 26, 0, (0.1, -0.0018879, -0.01), None, 0.08544, (0.017139, -0.000538, 0.0)),
    ('r_wrist_pitch', 27, 27, 1, (0.038, 0.0, 0.0), None, 0.48405, (0.023, 0.001117, -0.001117)),
    ('r_wrist_yaw', 28, 28, 2, (0.046, 0.0, 0.0), None, 0.78112, (0.098834, 0.004431, 0.000466)),
)

ROW = {r[0]: i for i, r in enumerate(LINKS)}
MASS = sum(r[6] for r in LINKS)
# Named points: (link, offset in link frame). l_hand/r_hand/l_foot/r_foot match state['body'].
POINTS = {
    "pelvis": ("pelvis", (0.0, 0.0, 0.0)), "torso": ("torso", (0.0, 0.0, 0.0)),
    "l_hand": ("l_wrist_yaw", (0.05, 0.0, 0.0)), "r_hand": ("r_wrist_yaw", (0.05, 0.0, 0.0)),
    "l_tip": ("l_wrist_yaw", (0.191, 0.005, 0.0)), "r_tip": ("r_wrist_yaw", (0.191, -0.005, 0.0)),
    "l_foot": ("l_ankle_roll", (0.0, 0.0, 0.0)), "r_foot": ("r_ankle_roll", (0.0, 0.0, 0.0)),
}
SOLE = ((0.12, 0.03), (0.12, -0.03), (-0.05, -0.03), (-0.05, 0.03))  # corners in the ankle-roll frame

RATED = ((32.0, 20.0, 32.0, 20.0, 30.0, 30.0) * 2 + (32.0, 30.0, 30.0)
         + (37.0, 37.0, 37.0, 37.0, 37.0, 22.0, 22.0) * 2 + (1e9,) * 14)  # rad/s; fingers unlimited
LIMIT_PAD = 0.03
# Multipliers on spec gains: (kp, kd, leg, ankle, waist, arm)
PRESETS = {
    "flat": (0.8, 1.4, 1.0, 1.2, 1.2, 1.5), "stiff": (1.5, 1.25, 1.9, 2.6, 2.5, 4.0),
    "balance": (1.6, 1.5, 2.0, 3.4, 2.5, 2.2), "damp": (0.3, 1.5, 1.0, 1.0, 1.0, 1.0),
    "spec": (1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
}
FALL_Z, CROUCH_Z, UPRIGHT_COS = 0.45, 0.55, 0.72


def is_down(z, upright, sum_fn):
    """The one fall predicate every module shares. A crouch carried by the feet is not a fall."""
    return upright < UPRIGHT_COS or z < FALL_Z or (z < CROUCH_Z and sum_fn < 200.0)


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def quat_mat(q):
    """Unit rotation matrix as three rows; the columns are the body axes in world."""
    w, x, y, z = q
    n = w * w + x * x + y * y + z * z
    if n < 1e-9:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    s = 2.0 / n
    return ((1 - s * (y * y + z * z), s * (x * y - w * z), s * (x * z + w * y)),
            (s * (x * y + w * z), 1 - s * (x * x + z * z), s * (y * z - w * x)),
            (s * (x * z - w * y), s * (y * z + w * x), 1 - s * (x * x + y * y)))


def mat_vec(R, v):
    a, b, c = v
    return (R[0][0] * a + R[0][1] * b + R[0][2] * c,
            R[1][0] * a + R[1][1] * b + R[1][2] * c,
            R[2][0] * a + R[2][1] * b + R[2][2] * c)


def mat_mul(A, B):
    return tuple(tuple(r[0] * B[0][k] + r[1] * B[1][k] + r[2] * B[2][k] for k in (0, 1, 2)) for r in A)


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _spin(R, axis, a):
    """R times an elementary rotation about a link axis; touches two columns only."""
    c, s = math.cos(a), math.sin(a)
    (a0, a1, a2), (b0, b1, b2), (c0, c1, c2) = R
    if axis == 0:
        return ((a0, c * a1 + s * a2, c * a2 - s * a1), (b0, c * b1 + s * b2, c * b2 - s * b1),
                (c0, c * c1 + s * c2, c * c2 - s * c1))
    if axis == 1:
        return ((c * a0 - s * a2, a1, c * a2 + s * a0), (c * b0 - s * b2, b1, c * b2 + s * b0),
                (c * c0 - s * c2, c1, c * c2 + s * c0))
    return ((c * a0 + s * a1, c * a1 - s * a0, a2), (c * b0 + s * b1, c * b1 - s * b0, b2),
            (c * c0 + s * c1, c * c1 - s * c0, c2))


_FIXED = tuple(quat_mat(r[5]) if r[5] else None for r in LINKS)
_CHAIN = []
for _i, _r in enumerate(LINKS):
    _CHAIN.append(() if _r[1] < 0 else _CHAIN[_r[1]] + (_i,))
_SUBTREE = tuple(tuple(k for k in range(len(LINKS)) if i in _CHAIN[k]) for i in range(len(LINKS)))
_JOINT_ROW = {r[2]: i for i, r in enumerate(LINKS) if r[2] >= 0}


class Kin:
    """Forward kinematics of one posture; links are solved on demand and cached.

    With `pos`/`quat` results are in world; without them, in the pelvis frame.
    """

    def __init__(self, q, quat=(1.0, 0.0, 0.0, 0.0), pos=(0.0, 0.0, 0.0)):
        self.q = q
        self.R = [None] * len(LINKS)
        self.p = [None] * len(LINKS)
        self.R[0], self.p[0] = quat_mat(quat), tuple(pos)
        self._com = None

    def link(self, name):
        i = ROW[name] if isinstance(name, str) else name
        if self.R[i] is None:
            _, parent, joint, axis, off, _, _, _ = LINKS[i]
            R, p = self.link(parent)
            d = mat_vec(R, off)
            self.p[i] = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
            if _FIXED[i]:
                R = mat_mul(R, _FIXED[i])
            self.R[i] = _spin(R, axis, self.q[joint])
        return self.R[i], self.p[i]

    def point(self, name, off=None):
        """Position of a named point, or of `off` (link frame) on that point's link."""
        link, default = POINTS.get(name, (name, (0.0, 0.0, 0.0)))
        R, p = self.link(link)
        d = mat_vec(R, default if off is None else off)
        return (p[0] + d[0], p[1] + d[1], p[2] + d[2])

    def rot(self, name):
        return self.link(POINTS.get(name, (name,))[0])[0]

    def _axis(self, i):
        R, k = self.link(i)[0], LINKS[i][3]
        return (R[0][k], R[1][k], R[2][k])

    def jac(self, name, joints, off=None):
        """(Jv, Jw): 3 rows by len(joints) columns; joints off the chain get zero columns."""
        chain = _CHAIN[ROW[POINTS.get(name, (name,))[0]]]
        tip = self.point(name, off)
        cols = []
        for j in joints:
            i = _JOINT_ROW.get(j)
            if i not in chain:
                cols.append(((0.0,) * 3, (0.0,) * 3))
                continue
            ax, o = self._axis(i), self.link(i)[1]
            cols.append((cross(ax, (tip[0] - o[0], tip[1] - o[1], tip[2] - o[2])), ax))
        return (tuple(tuple(c[0][k] for c in cols) for k in (0, 1, 2)),
                tuple(tuple(c[1][k] for c in cols) for k in (0, 1, 2)))

    def _masses(self):
        out = []
        for i, r in enumerate(LINKS):
            R, p = self.link(i)
            d = mat_vec(R, r[7])
            out.append((r[6], p[0] + d[0], p[1] + d[1], p[2] + d[2]))
        return out

    def com(self):
        """Exact whole-body centre of mass."""
        if self._com is None:
            ms = self._masses()
            self._com = tuple(sum(m[0] * m[k] for m in ms) / MASS for k in (1, 2, 3))
        return self._com

    def com_jac(self, joints):
        """3 rows by len(joints): d(com)/dq with the pelvis fixed."""
        ms, cols = self._masses(), []
        for j in joints:
            i = _JOINT_ROW.get(j)
            if i is None:
                cols.append((0.0, 0.0, 0.0))
                continue
            sub = [ms[k] for k in _SUBTREE[i]]
            w = sum(m[0] for m in sub)
            c = [sum(m[0] * m[k] for m in sub) / w for k in (1, 2, 3)]
            o = self.link(i)[1]
            v = cross(self._axis(i), (c[0] - o[0], c[1] - o[1], c[2] - o[2]))
            cols.append(tuple(w / MASS * x for x in v))
        return tuple(tuple(c[k] for c in cols) for k in (0, 1, 2))

    def gravity(self, joints):
        """Feed-forward torque that carries each joint's outboard weight (needs world `quat`)."""
        return [MASS * 9.81 * z for z in self.com_jac(joints)[2]]


class RobotModel:
    """Limits, gains and actuator commands from the published hardware spec."""

    def __init__(self, path=None):
        path = path or next((p for p in SPEC_PATHS if Path(p).is_file()), None)
        if path is None:
            raise FileNotFoundError(f"no robot spec in {SPEC_PATHS}")
        joints = sorted(json.loads(Path(path).read_text())["joints"], key=lambda j: j["idx"])
        if len(joints) != N:
            raise ValueError(f"expected {N} joints, spec has {len(joints)}")
        col = lambda k: [float(j[k]) for j in joints]
        self.names = [j["name"] for j in joints]
        self.q_min, self.q_max, self.tau_max = col("q_min"), col("q_max"), col("max_tau")
        self.q_init, self.kp0, self.kd0 = col("q_init"), col("default_kp"), col("default_kd")
        self.v_rated = RATED
        self._gains = {}

    def gains(self, preset="spec"):
        """(kp, kd) fresh lists, capped to what the physics accepts."""
        if preset not in self._gains:
            a, b, leg, ank, waist, arm = PRESETS[preset]
            kp, kd = [], []
            for i in range(N):
                if i >= N_BODY:
                    kp.append(1.5), kd.append(0.15)
                    continue
                m = arm if i >= 15 else waist if i >= 12 else ank if i % 6 >= 4 else leg
                kp.append(min(250.0, self.kp0[i] * a * m))
                kd.append(min(40.0, self.kd0[i] * b * math.sqrt(m)))
            self._gains[preset] = (kp, kd)
        kp, kd = self._gains[preset]
        return kp[:], kd[:]

    def clamp_q(self, q, pad=LIMIT_PAD):
        """The one joint-limit policy. The pad shrinks on joints too narrow to carry it."""
        out = []
        for x, lo, hi in zip(q, self.q_min, self.q_max):
            p = min(pad, 0.1 * (hi - lo))
            out.append(clamp(x, lo + p, hi - p))
        return out

    def motor_curve(self, q, dq, q_tgt, kp, kd, fade=(0.83, 0.94)):
        """Fade driving torque out near rated speed so the physics never clamps velocity."""
        lo, hi = fade
        out = list(q_tgt)
        for i in range(N_BODY):
            v = dq[i]
            r = abs(v) / self.v_rated[i]
            if r <= lo or kp[i] <= 1e-6:
                continue
            cap = self.tau_max[i] * ((hi - r) / (hi - lo) if r < hi else -0.05)
            s = 1.0 if v > 0 else -1.0
            if s * (kp[i] * (out[i] - q[i]) - kd[i] * v) > cap:
                out[i] = q[i] + (s * cap + kd[i] * v) / kp[i]
        return out

    def act(self, q_tgt, kp, kd, q=None, dq=None):
        """Limit-safe command; pass measured q and dq to apply the motor curve too."""
        tgt = self.clamp_q(q_tgt)
        if q is not None and dq is not None:
            tgt = self.motor_curve(q, dq, tgt, kp, kd)
        # the wire keeps the last torque it was sent: say zero, or a reach's gravity feed-forward outlives the reach
        return {"q": [round(x, 5) for x in tgt], "kp": kp, "kd": kd, "tau": [0.0] * N}

    def safe_damp(self, q):
        """Bleed energy around the MEASURED posture. For bad telemetry and nothing-else-to-do."""
        return self.act(q, *self.gains("damp"))

    def hold(self, q, preset="flat"):
        return self.act(q, *self.gains(preset))


_NEG = {1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28}  # roll and yaw joints
_SWAP = tuple(R_LEG + L_LEG + WAIST + R_ARM + L_ARM + R_HAND + L_HAND)
# Finger thumb_0 turns about y (sign kept); every other finger joint turns about z (sign flips).
_SIGN = tuple(-1.0 if i in _NEG or (i >= N_BODY and (i - N_BODY) % 7) else 1.0 for i in range(N))


def mirror(v):
    """Reflect a 43-vector of joint values left to right. Applying it twice is the identity."""
    return [_SIGN[i] * v[_SWAP[i]] for i in range(N)]


@dataclass(frozen=True)
class Frame:
    """Fixture frame: +y into the fixture, +x to the right when facing it, +z up."""
    x: float
    y: float
    z: float
    yaw: float

    @classmethod
    def facing(cls, x, y, z, fx, fy):
        return cls(x, y, z, wrap(math.atan2(fy, fx) - math.pi / 2))

    def turn_in(self, vx, vy):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return c * vx + s * vy, c * vy - s * vx

    def turn_out(self, vx, vy):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return c * vx - s * vy, s * vx + c * vy

    def into(self, p):
        x, y = self.turn_in(p[0] - self.x, p[1] - self.y)
        return x, y, p[2] - self.z

    def out(self, p):
        x, y = self.turn_out(p[0], p[1])
        return x + self.x, y + self.y, p[2] + self.z

    def pose_out(self, stance):
        """Stance (x, y, yaw), yaw 0 meaning square to the fixture, as a world pose."""
        x, y = self.turn_out(stance[0], stance[1])
        return x + self.x, y + self.y, wrap(self.yaw + math.pi / 2 + stance[2])


def hull_margin(pts, x, y):
    """(signed distance inside, outward nx, outward ny) of a point against a convex hull.

    Works for any number of points: one point or a line has no inside, so the margin is <= 0.
    """
    ps = sorted(set((round(a, 6), round(b, 6)) for a, b in pts))
    if not ps:
        return -1.0, 0.0, 0.0

    def half(seq):
        out = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]

    ring = half(ps) + half(ps[::-1]) if len(ps) > 1 else ps
    inside, best = len(ring) > 2, None
    for a, b in zip(ring, ring[1:] + ring[:1]):
        ex, ey = b[0] - a[0], b[1] - a[1]
        L2 = ex * ex + ey * ey
        if L2 and ex * (y - a[1]) - ey * (x - a[0]) < 0:
            inside = False
        t = clamp(((x - a[0]) * ex + (y - a[1]) * ey) / L2, 0.0, 1.0) if L2 else 0.0
        dx, dy = x - (a[0] + t * ex), y - (a[1] + t * ey)
        d = math.hypot(dx, dy)
        if best is None or d < best[0]:
            L = math.sqrt(L2) or 1.0
            best = (d, dx, dy, ey / L, -ex / L)
    d, dx, dy, nx, ny = best
    if inside:
        return d, nx, ny
    return -d, (dx / d if d > 1e-9 else nx), (dy / d if d > 1e-9 else ny)


def heading(R):
    """Yaw the robot faces, or would face once stood up from where it lies."""
    fx, fy, fz = R[0][0], R[1][0], R[2][0]
    if math.hypot(fx, fy) < 0.5:      # lying: feet point the way it faced (supine), or the head does
        s = -1.0 if fz > 0 else 1.0
        fx, fy = s * R[0][2], s * R[1][2]
    return math.atan2(fy, fx)


class Senses:
    """Folds each raw tick into state['derived']: plain JSON, computed once, shared by every module.

    The `Kin` for the tick stays on `self.kin`, outside the state, so the state remains loggable.
    """
    ALPHA = 0.12

    def __init__(self):
        self.kin = None
        self.reset()

    def reset(self, reason="episode"):
        self._off = None
        self._voff = (0.0, 0.0)

    def derive(self, state):
        b, q = state["body"], state["motors"]["q"]
        pos, v = b["pelvis_pos"], b["pelvis_vel"]
        k = self.kin = Kin(q, b["pelvis_quat"], pos)
        R = k.R[0]
        com = k.com()
        w = mat_vec(R, b["pelvis_angvel"])
        off = (com[0] - pos[0], com[1] - pos[1])
        if self._off is not None:
            a = self.ALPHA
            self._voff = tuple((1 - a) * o + a * (n - p) / DT
                               for o, n, p in zip(self._voff, off, self._off))
        self._off = off
        cv = (v[0] + self._voff[0], v[1] + self._voff[1])
        fn = b.get("foot_fn") or (0.0, 0.0)
        pts, mid = [], [0.0, 0.0]
        for side, f in (("l_foot", fn[0]), ("r_foot", fn[1])):
            _, p = k.link(POINTS[side][0])
            c = k.point(side, (0.035, 0.0, -0.035))
            mid[0] += 0.5 * c[0]
            mid[1] += 0.5 * c[1]
            if f > 15.0 or p[2] < 0.05:
                pts += [k.point(side, (sx, sy, -0.035))[:2] for sx, sy in SOLE]
        omega = math.sqrt(9.81 / clamp(com[2], 0.35, 1.2))
        xi = (com[0] + cv[0] / omega, com[1] + cv[1] / omega)
        margin, nx, ny = hull_margin(pts, *xi)
        yaw = heading(R)
        c, s = math.cos(yaw), math.sin(yaw)
        fwd = lambda x, y: (c * x + s * y, c * y - s * x)
        rel, vel = fwd(com[0] - mid[0], com[1] - mid[1]), fwd(*cv)
        up = R[2][2]
        sp = state.get("spatial") or {}
        rays = sp.get("clearance_8") or []
        state["derived"] = d = {
            "z": pos[2], "yaw": yaw, "upright": up,
            "pitch": math.asin(clamp(-R[2][0], -1.0, 1.0)), "roll": math.asin(clamp(R[2][1], -1.0, 1.0)),
            "w_world": w, "com": com, "com_vel": cv, "capture": xi, "margin": margin, "out": (nx, ny),
            "feet_mid": tuple(mid), "com_fwd": rel[0], "com_left": rel[1], "v_fwd": vel[0], "v_left": vel[1],
            "fn_l": fn[0], "fn_r": fn[1], "min_fn": min(fn), "sum_fn": fn[0] + fn[1],
            "down": is_down(pos[2], up, fn[0] + fn[1]),
            "rays": list(rays) if len(rays) == 8 else [], "spatial_valid": len(rays) == 8,
        }
        return d


def ring_clear(rays, ux, uy, cap=3.0):
    """Clear distance along a world direction from the 8-ray ring; None when the ring is missing."""
    if len(rays) != 8:
        return None
    best = cap
    for i, r in enumerate(rays):
        dot = math.cos(i * math.pi / 4) * ux + math.sin(i * math.pi / 4) * uy
        if dot > 0.70:
            best = min(best, r / dot)
    return best
