"""A throw as a short list of numbers: joint knots, release time, balance gains. `play` runs one throw and measures it.

The robot stands behind the line x = 0 with the left foot ahead. Knots are joint targets in radians, straight lines
between them. The fingers open when the hand's direction of travel, known from the joint angles, reaches a set angle. Fast enough for a search: about 0.15 s per throw on one core.
"""
import ctypes
import math

import mujoco
import numpy as np
from scipy.optimize import least_squares

from legs import Legs
from rig import ARM, BALL, DT, FINGERS, G1, LEG, LIB

UP = ["waist_yaw", "waist_roll", "waist_pitch"] + ["right_" + a for a in ARM]
LEFT = ["left_" + a for a in ARM[:4]]
LEGS = [f"{s}_{j}" for s in ("left", "right") for j in LEG]
TIMES1 = np.array([0, .15, .75, .85, .93, 1.01, 1.09, 1.17, 1.32, 2.0])   # s; start pose until .15, wound up at .75
UPK, LEGK = [1, 2, 3, 4, 5, 6, 7, 8], [2, 4, 6, 8]
CLOSE = dict(thumb_0=0, thumb_1=-.6, thumb_2=-1.5, middle_0=1.3, middle_1=1.5, index_0=1.3, index_1=1.5)
OPEN = dict(thumb_0=0, thumb_1=.7, thumb_2=0, middle_0=0, middle_1=0, index_0=0, index_1=0)
SECTOR = math.tan(math.radians(14.46))
N = len(UPK) * len(UP) + len(LEGK) * len(LEGS) + 3 * len(LEFT) + 12


def split(x):
    a, i = {}, 0
    for k, shape in (("up", (len(UPK), len(UP))), ("legs", (len(LEGK), len(LEGS))), ("left", (3, len(LEFT))), ("misc", (12,))):
        n = int(np.prod(shape)); a[k] = x[i:i + n].reshape(shape); i += n
    return a


def flight(p, v, z=BALL["radius"], cd=.5, dt=.005):
    """Where a ball released at p with velocity v first reaches height z."""
    k = .5 * 1.2 * cd * math.pi * BALL["radius"] ** 2 / BALL["mass"]
    p, v = np.array(p, float), np.array(v, float)
    while p[2] > z or v[2] > 0:
        a = -k * np.linalg.norm(v) * v - [0, 0, 9.81]
        q = p + v * dt + .5 * a * dt * dt
        v = v + a * dt
        if q[2] <= z:
            return (p + (q - p) * (p[2] - z) / (p[2] - q[2]))[:2]
        p = q
    return p[:2]


def load(event, folder):
    """The thrower and the numbers saved with a swing."""
    f = np.load(f"{folder}/{event}.npz")
    return Thrower("javelin" if event.startswith("jav") else "ball", tuple(f["stance"]), int(f["tip"])), f


class Thrower:
    def __init__(self, kind="ball", stance=(.30, -.30, .65), tip=-1):   # front foot, back foot, pelvis height; the javelin's point out of the bottom (-1) or top of the fist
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
        self.hold(tip)
        self.walker = Legs(g)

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

    def hold(self, tip):
        """Close the fingers around the object in weightlessness and remember where it sits in the hand."""
        g, m, d = self.g, self.m, self.d
        mujoco.mj_resetData(m, d); m.opt.gravity[2] = 0
        q = self.base.copy(); d.qpos[g.root + 2] = 2; d.qpos[g.q0:g.q0 + 43] = q
        mujoco.mj_kinematics(m, d)
        R = d.xmat[g.palm].reshape(3, 3)
        d.qpos[g.oq:g.oq + 3] = d.xpos[g.palm] + R @ ([.13, .05, 0] if g.kind == "ball" else [.12, .05, 0])
        R = R @ np.diag([1., tip, tip]) if g.kind == "javelin" else R
        mujoco.mju_mat2Quat(d.qpos[g.oq + 3:g.oq + 7], R.ravel())
        q[self.fing] = self.close
        for _ in range(int(.5 / DT)):
            g.step(q)
        m.opt.gravity[2] = -9.81
        R = d.xmat[g.palm].reshape(3, 3); O = d.xmat[g.obj_body].reshape(3, 3)
        self.grip_q = d.qpos[g.q0 + np.array(self.fing)].copy()
        self.grip_x, self.grip_R = R.T @ (d.xpos[g.obj_body] - d.xpos[g.palm]), R.T @ O

    def reset(self, seed=None, q=None, throw=0):
        """Put the robot on its feet with the object in the closed hand. The seed draws the robot
        and object, seed and throw number together the start angles."""
        g, m, d = self.g, self.m, self.d
        mujoco.mj_resetData(m, d)
        m.body_mass[:], m.body_inertia[:], m.geom_friction[:] = g.mass0, g.inertia0, g.fric0
        q = (self.base if q is None else q).copy()
        tau = g.tau0
        if seed is not None:
            r = np.random.default_rng(seed)
            k = r.uniform(.95, 1.05)
            m.body_mass[g.obj_body] *= k; m.body_inertia[g.obj_body] *= k
            m.geom_friction[g.obj, 0] = r.uniform(.8, 1.0)
            tau = g.tau0.copy(); tau[:29] *= r.uniform(.97, 1.03, 29)
            q[self.up + self.left + self.legs] += np.random.default_rng((seed, throw)).normal(0, .01, 26)
        g.strength(tau)
        q = np.clip(q, g.lo, g.hi); q[self.fing] = self.grip_q
        d.qpos[g.root:g.root + 7] = [*self.start, 1, 0, 0, 0]
        d.qpos[g.q0:g.q0 + 43] = q
        mujoco.mj_kinematics(m, d)
        R = d.xmat[g.palm].reshape(3, 3)
        d.qpos[g.oq:g.oq + 3] = d.xpos[g.palm] + R @ self.grip_x
        mujoco.mju_mat2Quat(d.qpos[g.oq + 3:g.oq + 7], (R @ self.grip_R).ravel())
        mujoco.mj_forward(m, d)

    def table(self, x, stretch=1.0, yaw=0.0):
        """Knots to a joint target for every step. `stretch` slows the swing after the wind-up, `yaw` turns the waist."""
        g, a = self.g, split(x)
        TIMES = np.where(TIMES1 > .75, .75 + (TIMES1 - .75) * stretch, TIMES1)
        K = np.tile(self.base, (len(TIMES), 1))
        K[:, self.up] = 0
        for k, row in zip(UPK, a["up"]):
            K[k, self.up] = row
        K[0, self.up] = K[1, self.up]
        K[9, self.up] = .3 * K[8, self.up] + .7 * self.base[self.up]
        dl = np.zeros((len(TIMES), 12))
        for j in range(12):
            dl[:, j] = np.interp(TIMES, [0, .15] + [TIMES[k] for k in LEGK] + [TIMES[9]], [0, 0, *a["legs"][:, j], 0])
        K[:, self.legs] += dl
        for j, i in enumerate(self.left):
            K[:, i] = np.interp(TIMES, TIMES[[0, 1, 2, 5, 8, 9]], [self.base[i]] * 2 + [self.base[i] + v for v in a["left"][:, j]] + [self.base[i]])
        K[2:9, g.ix["waist_yaw"]] += yaw
        K = np.clip(K, g.lo, g.hi)
        t = np.arange(int(TIMES[-1] / DT) + 1) * DT
        return np.stack([np.interp(t, TIMES, K[:, j]) for j in range(43)], 1), a["misc"]

    def play(self, x, seed=None, end=2.8, hook=None, stretch=1.0, yaw=0.0, throw=0, after=0.0, step_in=.05, quick=0.0, call=None, home=-.45):
        """One throw. Returns the measurements the rules need. `after` ends it that long after landing instead of at `end`.
        `hook(self, t, ctx)` runs after every step. `step_in` seconds after release a stepping policy takes over."""
        g, d, c = self.g, self.d, self.g.c
        T, misc = self.table(x, stretch, yaw)
        self.reset(seed, T[0], throw)
        # let go when the hand's direction of travel gets there, `late` if it never does
        c.soon, c.late, c.lag = .75 + (.2 + .1 * misc[0]) * stretch, TIMES1[7] * stretch + .3, .03 * misc[1] * stretch
        c.ca, c.sa, c.mark = math.cos(misc[6]), math.sin(misc[6]), .5 * misc[7]
        c.bal[:] = .9 + .3 * misc[2], .05 + .03 * misc[3], .9 + .3 * misc[4], .05 + .03 * misc[5], .5 * misc[8], .5 * misc[9], .5 * misc[10], .5 * misc[11]
        c.fing[:], c.close[:], c.open[:], c.pitch[:], c.roll[:], c.hip[:], c.grip[:] = self.fing, self.close, self.open, self.pitch, self.roll, self.hip, self.grip_x
        c.goal, c.call[:] = call if call is not None else (0.0, [0.0] * 9)      # (distance wanted, the fit)
        c.turn, c.rel, c.i, c.have_p0, c.nT = -9.0, 9.0, 0, 0, len(T)
        c.out = c.landed = c.fall = c.rehit = c.broken = 0
        c.line, c.up, c.peak_speed[:], c.attack, c.tumble = -9.0, 1.0, [0.0] * 43, 0.0, 0.0
        args = ctypes.byref(c), self.m._address, d._address, T.ctypes.data
        c.coarse, c.flying, c.mass = bool(quick), 0, self.m.body_mass[g.obj_body]
        self.m.geom_contype[g.obj] = self.m.geom_conaffinity[g.obj] = 1
        self.walker.home, c.legs, tick = home, 0, round(.02 / DT)
        while True:
            if step_in is not None and c.i * DT > c.rel + step_in and c.i % tick == 0:      # hand the body to the stepping policy
                if not c.legs: self.walker.begin()
                self.walker.act()
            n = 1 if hook else tick - c.i % tick
            if not LIB.run(*args, n, end, after): break
            if quick and c.out and not c.landed and c.i * DT > c.last_t + quick:      # for searches: the rest is ballistics
                p = flight(d.qpos[g.oq:g.oq + 3], d.qvel[g.ov:g.ov + 3])
                c.land[:], c.landed, c.t_land = (*p, BALL["radius"]), 1, c.i * DT
                break
            if hook: hook(self, c.i * DT, c)
        ok = not c.broken
        hand = np.zeros(8); LIB.hand_state(ctypes.byref(c), round(c.rel / DT) if c.rel < 9 else 750, hand.ctypes.data)
        over = max(c.peak_speed[i] / g.x2[i] for i, n in enumerate(g.names) if "hand" not in n)
        return dict(overspeed=over, hand=hand, land=np.array(c.land) if c.landed and ok else None, t_land=c.t_land, axis=np.array(c.axis), attack=c.attack, tumble=c.tumble, rel=c.rel,
                    out=(c.last_t, np.array(c.last_p), np.array(c.last_v)) if c.out and ok else None, rehit=bool(c.rehit),
                    fall=bool(c.fall), t_fall=c.t_fall, broken=not ok, line=c.line, foul=c.line > 0, end=c.i * DT, up=c.up,
                    spin=float(np.linalg.norm(d.qvel[3:6])), drift=float(np.linalg.norm(d.qvel[:2])), peak_speed=np.array(c.peak_speed), path=np.array(c.path))
