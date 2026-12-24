"""Powerlift by tipping: raise one end of the bar, walk it up, and leave it standing on its plate.

The arms cannot hold 104 kg (40 Nm at the shoulder, 18 Nm at the elbow), but one end weighs half as much, and a bar
standing on its plate keeps its centre at 0.95 m without help. Training runs backwards: it starts with the bar
nearly upright beside the robot and lowers the first angle as the policy succeeds.
"""
import mujoco
import numpy as np

import lift
from h1 import DT, N, Q0, tolerance

SCALE = np.array([0.2, 0.2, 0.5, 0.5, 0.3, 0.2, 0.2, 0.5, 0.5, 0.3, 0.4, 0.6, 0.4, 0.4, 0.6, 0.6, 0.4, 0.4, 0.6])
SMOOTH = 0.6
HALF, RIM = 0.95, 0.2            # half the bar's length, radius of a plate
LEG = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle"]
ARM = ["shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow"]
JOINTS = [f"left_{j}" for j in LEG] + [f"right_{j}" for j in LEG] + ["torso"] + [f"left_{j}" for j in ARM] + [f"right_{j}" for j in ARM]


class Body:
    HORIZON, NOISE, FAST = 1000, 0.01, True

    def __init__(self, count=1, seed=0, model=None, datas=None, train=True):
        self.m = m = model or (lift.fast()[0] if self.FAST else lift.official())
        self.d = datas or [mujoco.MjData(m) for _ in range(count)]
        self.k, self.rng, self.train = len(self.d), np.random.default_rng(seed), train
        self.substeps = round(DT / m.opt.timestep)
        self.act_id = np.array([m.actuator(n).id for n in JOINTS])
        self.qa = np.array([m.joint(n).qposadr[0] for n in JOINTS])
        self.va = np.array([m.joint(n).dofadr[0] for n in JOINTS])
        self.lo, self.hi = m.actuator_ctrlrange[self.act_id].T
        self.bar, self.torso = m.body("dumbbell").id, m.body("torso_link").id
        self.touch = [m.body(b).id for b in ("left_shoulder_roll_link", "right_shoulder_roll_link", "left_elbow_link", "right_elbow_link")]
        self.head_site = m.site("head").id
        self.bq, self.bv = m.joint("free_dumbbell").qposadr[0], m.joint("free_dumbbell").dofadr[0]
        self.stance = np.zeros(m.nq)
        self.stance[2:4], self.stance[self.bq:self.bq + 7] = (0.98, 1), (0.5, 0, 0.2, 1, 0, 0, 0)
        self.stance[self.qa] = np.array([0, 0, -0.4, 0.8, -0.4, 0, 0, -0.4, 0.8, -0.4] + [0] * 9)
        self.rest = np.zeros(m.nu)
        k = self.k
        self.nact, self.nobs = N, 10 + 3 * N + 3 + 3 + 3 + 3 + 3 + 4
        self.R, self.rp, self.rv = np.zeros((k, 3, 3)), np.zeros((k, 3)), np.zeros((k, 6))
        self.q, self.dq, self.cmd = np.zeros((k, N)), np.zeros((k, N)), np.zeros((k, N))
        self.zz, self.head, self.force = np.zeros(k), np.zeros(k), np.zeros((k, m.nu))
        self.b, self.bw, self.bvel, self.axis = (np.zeros((k, 3)) for _ in range(4))
        self.off = np.zeros((k, 4))                                 # heights of shoulders and elbows below the post
        self.last, self.prev, self.t = np.zeros((k, N)), np.zeros((k, N)), np.zeros(k, int)
        self.setup()
        if datas is None:
            for i in range(k):
                self.reset(i)

    def setup(self): ...

    # ---- state -------------------------------------------------------------------------------------------
    def begin(self, i):
        self.last[i] = self.prev[i] = 0
        self.cmd[i] = self.q[i]
        self.t[i] = 0

    def reset(self, i):
        m, d = self.m, self.d[i]
        for _ in range(40):
            mujoco.mj_resetData(m, d)
            d.qpos[:] = self.stance + self.rng.uniform(-self.NOISE, self.NOISE, m.nq)
            if self.start(i, d):
                break
        mujoco.mj_forward(m, d)
        self.read(i)
        self.begin(i)

    def start(self, i, d):
        return True

    def read(self, i):
        d = self.d[i]
        self.R[i] = d.xmat[self.torso].reshape(3, 3)
        self.zz[i], self.head[i] = d.xmat[self.torso][8], d.site_xpos[self.head_site, 2]
        self.rp[i], self.rv[i] = d.qpos[:3], d.qvel[:6]
        self.q[i], self.dq[i], self.force[i] = d.qpos[self.qa], d.qvel[self.va], d.actuator_force
        self.b[i], self.bvel[i], self.bw[i] = d.xpos[self.bar], d.qvel[self.bv:self.bv + 3], d.qvel[self.bv + 3:self.bv + 6]
        self.axis[i] = d.xmat[self.bar].reshape(3, 3)[:, 1]
        for j, b in enumerate(self.touch):
            r = d.xpos[b] - self.b[i]
            along = np.clip(r @ self.axis[i], -0.55, 0.55)
            self.off[i, j] = np.linalg.norm(r - along * self.axis[i])

    def obs(self):
        R, v = self.R, self.rv
        pull = lambda x: np.einsum("kji,kj->ki", R, x)               # world vector -> trunk frame
        head = np.concatenate([R[:, 2], R[:, 0, :1], R[:, 1, :1], 0.5 * pull(v[:, :3]), 3 * self.rp[:, 2:] - 2.7, 0 * self.zz[:, None]], 1)
        return np.concatenate([head, self.q - Q0, 0.05 * self.dq, self.cmd - Q0, 0.25 * v[:, 3:], pull(self.b - self.rp),
                               pull(self.axis), 0.5 * pull(self.bvel), 0.5 * self.bw, 2 * self.off], 1).astype(np.float32)

    # ---- action ------------------------------------------------------------------------------------------
    def ctrl(self, act):
        self.prev[:], self.last[:] = self.last, np.clip(act, -4, 4)
        self.cmd += SMOOTH * (np.clip(Q0 + SCALE * self.last, self.lo, self.hi) - self.cmd)
        return self.cmd.copy()

    def step(self, act):
        q = self.ctrl(act)
        for i, d in enumerate(self.d):
            d.ctrl[:] = self.rest
            d.ctrl[self.act_id] = q[i]
            mujoco.mj_step(self.m, d, self.substeps)
            self.read(i)
        self.t += 1

    # ---- official reward ---------------------------------------------------------------------------------
    def official(self):
        stand = tolerance(self.head, 1.65, np.inf, 0.55) * tolerance(self.zz, 0.8, np.inf, 1.9, "linear", 0)
        small = tolerance(self.force, 0, 0, 10, "quadratic", 0).mean(1)
        return 0.2 * stand * (4 + small) / 5 + 0.8 * tolerance(self.b[:, 2], 1.9, 2.1, 2)


class Train(Body):
    HORIZON = 300
    FIRST, STEP = 72.0, 2.0      # degrees: tilt the first lessons start from, and how much lower each new lesson goes
    low = FIRST

    def setup(self):
        self.phi0, self.wins, self.z0 = np.zeros(self.k), 0.0, np.zeros(self.k)

    def start(self, i, d):
        rng = self.rng
        if self.t[i] > 0 and self.phi0[i] < self.low + 4:
            self.wins += 0.03 * ((self.b[i, 2] > 0.9) - self.wins)
            if self.wins > 0.6:
                Train.low, self.wins = max(self.low - self.STEP, 0), 0.2
        self.t[i] = 0
        deg = rng.uniform(self.low, self.low + 4) if rng.random() < 0.6 else rng.uniform(self.low, 80)
        self.phi0[i] = deg
        phi = np.radians(deg)
        axis = np.array([0, np.cos(phi), np.sin(phi)])
        foot = np.array([0, -HALF * np.cos(phi) + RIM * np.sin(phi), 0])   # the plate's edge on the floor, seen from the centre
        d.qpos[self.bq:self.bq + 7] = 0, 0, HALF * np.sin(phi) + RIM * np.cos(phi) + 0.001, np.cos(phi / 2), np.sin(phi / 2), 0, 0
        # the robot faces the floor end or stands sideways, bent just enough for the post to rest on it
        yaw = rng.choice([0, -np.pi / 2]) + rng.normal(0, 0.3)
        lean, side = rng.uniform(0, 1.1), rng.uniform(-0.25, 0.25)
        along = rng.uniform(0.0, 0.5)
        at = d.qpos[self.bq:self.bq + 3] + along * axis
        a, b = np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]), np.array([np.cos(lean / 2), 0, np.sin(lean / 2), 0])
        mujoco.mju_mulQuat(d.qpos[3:7], a, b)
        d.qpos[self.qa] = Q0 + rng.normal(0, 0.08, N)
        reach = 0.42 * np.sin(lean)                                  # shoulders ahead of the hips
        fwd, left = np.array([np.cos(yaw), np.sin(yaw)]), np.array([-np.sin(yaw), np.cos(yaw)])
        d.qpos[:2] = at[:2] - reach * fwd + side * left + rng.normal(0, 0.05) * fwd
        good, last = False, None
        for depth in np.linspace(1, 0, 9):
            shin = 0.8 * depth
            thigh = np.arcsin(np.clip(np.sin(shin) + 0.4 * np.sin(lean) - 0.05, -1, 0.96))
            d.qpos[2] = 0.07 + 0.4 * (np.cos(shin) + np.cos(thigh)) + 0.175
            for hip in (2, 7):
                d.qpos[self.qa[hip:hip + 3]] = -thigh - lean, thigh + shin, -shin
            mujoco.mj_forward(self.m, d)
            near = min([c.dist for c in d.contact if self.touches(c)], default=9.0)
            if near < -0.015:
                break
            good, last = near < 9 or min(self.gap(d, b) for b in self.touch[:2]) < 0.14, d.qpos.copy()
            if near < 0:
                break
        if last is not None:
            d.qpos[:] = last
        return good

    def begin(self, i):
        super().begin(i)
        self.z0[i] = self.b[i, 2]

    def touches(self, c):
        pair = self.m.geom_bodyid[c.geom1], self.m.geom_bodyid[c.geom2]
        return self.bar in pair and 0 not in pair

    def gap(self, d, b):
        r, ax = d.xpos[b] - d.xpos[self.bar], d.xmat[self.bar].reshape(3, 3)[:, 1]
        return np.linalg.norm(r - (r @ ax) * ax)

    def reward(self):
        off = self.official()
        z = self.b[:, 2]
        jerk = ((self.last - self.prev) ** 2).mean(1)
        up = (z > 0.9) & (np.abs(self.axis[:, 2]) > 0.97)
        r = off + 3 * np.clip((z - 0.2) / 0.75, 0, 1) ** 2 + 2.0 * up + 0.3 * self.zz + 0.3 * np.clip(self.head / 1.65, 0, 1) \
            - 0.03 * jerk - 0.0005 * (self.dq ** 2).mean(1) - 0.1 * np.clip(np.abs(self.bw).max(1) - 1.5, 0, 5)
        dead = (self.rp[:, 2] < 0.25) | (self.zz < 0.1) | (z < self.z0 - 0.15)      # a dropped bar ends the lesson
        r = r - 5 * dead
        return r, dead, {"official": off, "z": z.copy(), "up": up.astype(float), "low": np.full(self.k, self.low), "phi0": self.phi0.copy()}
