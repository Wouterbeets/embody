"""A throw as a short list of numbers: joint knots, release time, balance gains. `play` runs one throw and measures it.

The robot stands behind the line x = 0 with the left foot ahead. Knots are joint targets in radians, straight lines
between them. Fast enough for a search: about 0.15 s per throw on one core.
"""
import math

import mujoco
import numpy as np
from scipy.optimize import least_squares

from rig import ARM, DT, FINGERS, G1, LEG

UP = ["waist_yaw", "waist_roll", "waist_pitch"] + ["right_" + a for a in ARM]
LEFT = ["left_" + a for a in ARM[:4]]
LEGS = [f"{s}_{j}" for s in ("left", "right") for j in LEG]
TIMES = np.array([0, .15, .75, .85, .93, 1.01, 1.09, 1.17, 1.32, 2.0])   # s; start pose until .15, wound up at .75
CHECK = max(1, round(.004 / DT))
UPK, LEGK = [1, 2, 3, 4, 5, 6, 7, 8], [2, 4, 6, 8]
CLOSE = dict(thumb_0=0, thumb_1=-.6, thumb_2=-1.5, middle_0=1.3, middle_1=1.5, index_0=1.3, index_1=1.5)
OPEN = dict(thumb_0=0, thumb_1=.7, thumb_2=0, middle_0=0, middle_1=0, index_0=0, index_1=0)
SECTOR = math.tan(math.radians(14.46))
N = len(UPK) * len(UP) + len(LEGK) * len(LEGS) + 3 * len(LEFT) + 8


def split(x):
    a, i = {}, 0
    for k, shape in (("up", (len(UPK), len(UP))), ("legs", (len(LEGK), len(LEGS))), ("left", (3, len(LEFT))), ("misc", (8,))):
        n = int(np.prod(shape)); a[k] = x[i:i + n].reshape(shape); i += n
    return a


class Thrower:
    def __init__(self, kind="ball", stance=(.20, -.18, .70)):
        self.g = g = G1(kind)
        self.m, self.d = g.m, g.d
        self.up, self.left, self.legs = ([g.ix[n] for n in L] for L in (UP, LEFT, LEGS))
        self.fing = [g.ix["right_hand_" + f] for f in FINGERS]
        self.close, self.open = (np.array([D[f] for f in FINGERS], float) for D in (CLOSE, OPEN))
        self.base = np.zeros(43)
        for n, v in dict(left_shoulder_pitch=.2, left_shoulder_roll=.3, left_elbow=.6, right_shoulder_pitch=-.6, right_elbow=.2).items():
            self.base[g.ix[n]] = v
        self.pitch = [g.ix[f"{s}_ankle_pitch"] for s in ("left", "right")]
        self.roll = [g.ix[f"{s}_ankle_roll"] for s in ("left", "right")]
        self.hip = [g.ix[f"{s}_hip_pitch"] for s in ("left", "right")]
        self.stand(*stance)
        self.hold()

    def stand(self, front, back, height):
        """Leg angles that put both feet flat, one ahead of the other."""
        g, m, d = self.g, self.m, self.d
        want = np.array([[front, .13, -height], [back, -.13, -height]])

        def err(q):
            d.qpos[:] = m.qpos0; d.qpos[g.root:g.root + 7] = [0, 0, 0, 1, 0, 0, 0]
            d.qpos[g.q0 + np.array(self.legs)] = q
            mujoco.mj_kinematics(m, d)
            e = []
            for b, w in zip(g.foot_body, want):
                R = d.xmat[b].reshape(3, 3)
                e += [*(10 * (d.xpos[b] - w)), R[2, 0], R[2, 1], R[1, 0]]
            return np.r_[e, .001 * q]
        q0 = np.tile([-.4, 0, 0, .8, -.4, 0], 2)
        r = least_squares(err, q0, bounds=(g.lo[self.legs], g.hi[self.legs]))
        assert np.abs(r.fun[:12]).max() < .02, r.fun
        self.base[self.legs] = r.x
        err(r.x)
        mujoco.mj_forward(m, d)
        low = min(d.geom_xpos[f][2] - m.geom_size[f][0] for f in g.feet)
        toe = max(d.geom_xpos[f][0] + m.geom_size[f][0] for f in g.feet)
        self.start = np.array([-toe - .05, 0, -low + .001])

    def hold(self):
        """Close the fingers around the object in weightlessness and remember where it sits in the hand."""
        g, m, d = self.g, self.m, self.d
        mujoco.mj_resetData(m, d); m.opt.gravity[2] = 0
        q = self.base.copy(); d.qpos[g.root + 2] = 2; d.qpos[g.q0:g.q0 + 43] = q
        mujoco.mj_kinematics(m, d)
        R = d.xmat[g.palm].reshape(3, 3)
        d.qpos[g.oq:g.oq + 3] = d.xpos[g.palm] + R @ ([.13, .05, 0] if g.kind == "ball" else [.12, .05, 0])
        mujoco.mju_mat2Quat(d.qpos[g.oq + 3:g.oq + 7], R.ravel())
        q[self.fing] = self.close
        for _ in range(int(.5 / DT)):
            g.step(q)
        m.opt.gravity[2] = -9.81
        R = d.xmat[g.palm].reshape(3, 3); O = d.xmat[g.obj_body].reshape(3, 3)
        self.grip_q = d.qpos[g.q0 + np.array(self.fing)].copy()
        self.grip_x, self.grip_R = R.T @ (d.xpos[g.obj_body] - d.xpos[g.palm]), R.T @ O

    def reset(self, seed=None, q=None):
        """Put the robot on its feet with the object in the closed hand. A seed draws the event's start noise."""
        g, m, d = self.g, self.m, self.d
        mujoco.mj_resetData(m, d)
        m.body_mass[:], m.body_inertia[:], m.geom_friction[:], g.tau[:] = g.mass0, g.inertia0, g.fric0, g.tau0
        q = (self.base if q is None else q).copy()
        if seed is not None:
            r = np.random.default_rng(seed)
            k = r.uniform(.95, 1.05)
            m.body_mass[g.obj_body] *= k; m.body_inertia[g.obj_body] *= k
            m.geom_friction[g.obj, 0] = r.uniform(.8, 1.0)
            g.tau[:29] *= r.uniform(.97, 1.03, 29)
            q[self.up + self.left + self.legs] += r.normal(0, .01, 26)
        q = np.clip(q, g.lo, g.hi); q[self.fing] = self.grip_q
        d.qpos[g.root:g.root + 7] = [*self.start, 1, 0, 0, 0]
        d.qpos[g.q0:g.q0 + 43] = q
        mujoco.mj_kinematics(m, d)
        R = d.xmat[g.palm].reshape(3, 3)
        d.qpos[g.oq:g.oq + 3] = d.xpos[g.palm] + R @ self.grip_x
        mujoco.mju_mat2Quat(d.qpos[g.oq + 3:g.oq + 7], (R @ self.grip_R).ravel())
        mujoco.mj_forward(m, d)

    def table(self, x):
        """Knots to a joint target for every millisecond."""
        g, a = self.g, split(x)
        K = np.tile(self.base, (len(TIMES), 1))
        K[:, self.up] = 0
        for k, row in zip(UPK, a["up"]):
            K[k, self.up] = row
        K[0, self.up] = K[1, self.up]
        K[9, self.up] = .3 * K[8, self.up] + .7 * self.base[self.up]
        dl = np.zeros((len(TIMES), 12))
        for j in range(12):
            dl[:, j] = np.interp(TIMES, [0, .15] + [TIMES[k] for k in LEGK] + [2.0], [0, 0, *a["legs"][:, j], 0])
        K[:, self.legs] += dl
        for j, i in enumerate(self.left):
            K[:, i] = np.interp(TIMES, [0, .15, .75, 1.01, 1.32, 2.0], [self.base[i]] * 2 + [self.base[i] + v for v in a["left"][:, j]] + [self.base[i]])
        K = np.clip(K, g.lo, g.hi)
        t = np.arange(int(TIMES[-1] / DT) + 1) * DT
        return np.stack([np.interp(t, TIMES, K[:, j]) for j in range(43)], 1), a["misc"]

    def play(self, x, seed=None, end=2.8, hook=None, release=None):
        """One throw. Returns the measurements the rules need."""
        g, m, d = self.g, self.m, self.d
        T, misc = self.table(x)
        self.reset(seed, T[0])
        rel = 1.05 + .1 * misc[0] if release is None else release
        lag = .03 * misc[1]
        kp, kd, rp, rd = .9 + .3 * misc[2], .05 + .03 * misc[3], .9 + .3 * misc[4], .05 + .03 * misc[5]
        out = dict(land=None, out=None, foul=False, fall=False, peak=0.0, line=-9., rel=rel)
        fi, op = np.array(self.fing), self.open
        n = int(end / DT)
        for i in range(n):
            t = i * DT
            q = T[min(i, len(T) - 1)].copy()
            q[fi] = self.close
            if t > rel: q[fi[:3]] = op[:3]
            if t > rel + lag: q[fi[3:]] = op[3:]
            w, a, b, c = d.qpos[g.root + 3:g.root + 7].tolist()
            pitch, roll = 2 * (w * b - a * c), 2 * (w * a + b * c)
            wx, wy = d.qvel[3], d.qvel[4]
            q[self.pitch] += kp * pitch + kd * wy
            q[self.roll] += rp * roll + rd * wx
            g.step(q)
            if hook: hook(self, t)
            if i % CHECK == 0:
                fl, held, body = g.touching()
                if out["out"] is None:
                    if held or t < .2: last = t, d.qpos[g.oq:g.oq + 3].copy(), d.qvel[g.ov:g.ov + 3].copy()
                    elif t - last[0] > .03: out["out"] = last
                elif held and out["land"] is None: out["rehit"] = True
                if fl and out["land"] is None:
                    out["land"], out["t_land"] = d.qpos[g.oq:g.oq + 3].copy(), t
                    if out["out"] is None: out["out"] = last
                    out["axis"] = d.xmat[g.obj_body].reshape(3, 3)[:, 2].copy()
                if i % (4 * CHECK) == 0:
                    out["line"] = max(out["line"], max(d.geom_xpos[f][0] for f in g.feet) + .005)
                z, up = d.qpos[g.root + 2], 1 - 2 * (a * a + b * b)
                if body or z < .4 or up < .5:
                    out["fall"], out["t_fall"] = True, t
                    if out["land"] is not None: break
                    if t - out["t_fall"] > 0: break
        out["foul"] = out["line"] > 0
        out["end"], out["up"], out["z"] = t, 1 - 2 * (a * a + b * b), d.qpos[g.root + 2]
        out["spin"] = float(np.linalg.norm(d.qvel[3:6])); out["drift"] = float(np.linalg.norm(d.qvel[:2]))
        return out
