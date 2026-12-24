"""High bar: hang, pump, swing up to a handstand above the bar and hold it. Left and right always move together.

Six commands (shoulder pitch, shoulder roll, elbow, hip pitch, knee, ankle) drive both sides. The policy sees the
body only in the swing plane, so the same observation comes from the official model and from the fast copy.
"""
import mujoco
import numpy as np

import bar
from h1 import DT, tolerance

JOINTS = ("shoulder_pitch", "shoulder_roll", "elbow", "hip_pitch", "knee", "ankle")
Q0 = np.array([0.0, 3.05, 1.6, -0.1, 0.1, 0.0])
SCALE = np.array([0.5, 0.1, 0.15, 0.8, 0.5, 0.2])                  # nearly straight arms: a bent arm twists the hand off the bar
FIST = 2.5                                                       # slips at 3100 N; 3.14 holds 4000 N but drags more
SMOOTH = 0.35                                                    # share of a new command that gets through each 20 ms
SIGN = np.array([[1, 1, 1, 1, 1, 1], [1, -1, 1, 1, 1, 1.0]])       # right shoulder roll is the mirror of the left


class Body:
    HORIZON, NOISE = 1000, 0.01

    def __init__(self, count=1, seed=0, model=None, datas=None, train=True):
        self.fast = model is None and self.FAST
        self.m = m = model or (bar.fast() if self.FAST else bar.official())
        self.d = datas or [mujoco.MjData(m) for _ in range(count)]
        self.k, self.rng, self.train = len(self.d), np.random.default_rng(seed), train
        self.substeps = round(DT / m.opt.timestep)
        name = [[f"{s}_{j}" for j in JOINTS] for s in ("left", "right")]
        self.act_id = np.array([[m.actuator(n).id for n in r] for r in name])
        self.qa = np.array([[m.joint(n).qposadr[0] for n in r] for r in name])
        self.va = np.array([[m.joint(n).dofadr[0] for n in r] for r in name])
        self.lo, self.hi = m.actuator_ctrlrange[self.act_id[0]].T
        self.fore = [m.body(f"{s}_elbow_link").id for s in ("left", "right")]
        self.torso, self.pelvis = m.body("torso_link").id, m.body("pelvis").id
        self.palms = [m.body(h).id for h in ("lh_palm", "rh_palm")]
        self.sites = [m.site(s).id for s in ("head", "left_foot", "right_foot")]
        # the official hanging pose, by name, so that it fits both models
        o = bar.official(); d = mujoco.MjData(o); mujoco.mj_resetDataKeyframe(o, d, 0)
        self.hang, self.rest = np.zeros(m.nq), np.zeros(m.nu)
        self.hang[:7] = d.qpos[:7]
        for j in range(1, m.njnt):
            self.hang[m.jnt_qposadr[j]] = d.joint(m.joint(j).name).qpos[0]
        for i in range(m.nu):
            self.rest[i] = d.ctrl[o.actuator(m.actuator(i).name).id]
            if m.actuator(i).name[-4:] in ("FFJ0", "MFJ0", "RFJ0", "LFJ0"):
                self.rest[i] = FIST
        self.nact, self.nobs = 6, 4 + 4 + 12 + 6 + 2
        k = self.k
        self.th, self.w, self.p, self.v = (np.zeros(k), np.zeros(k), np.zeros((k, 3)), np.zeros((k, 3)))
        self.q, self.dq = np.zeros((k, 6)), np.zeros((k, 6))
        self.zz, self.head, self.feet, self.com = (np.zeros(k) for _ in range(4))
        self.side, self.force = np.zeros(k), np.zeros((k, m.nu))
        self.pull, self.push, self.shear = np.zeros(k), np.zeros(k), np.zeros(k)     # load on the worse hand, newtons
        self.cmd = np.tile(Q0, (k, 1))
        self.last, self.prev, self.drag = np.zeros((k, 6)), np.zeros((k, 6)), np.zeros(k)
        self.t = np.zeros(k, int)
        if datas is None:
            for i in range(k):
                self.reset(i)

    FAST = True

    # ---- state -------------------------------------------------------------------------------------------
    def begin(self, i):
        self.last[i] = self.prev[i] = 0
        self.cmd[i] = Q0
        self.t[i] = 0

    def reset(self, i):
        m, d = self.m, self.d[i]
        mujoco.mj_resetData(m, d)
        d.qpos[:] = self.hang + self.rng.uniform(-self.NOISE, self.NOISE, m.nq)
        self.start(i, d)
        self.begin(i)
        mujoco.mj_forward(m, d)
        self.read(i)

    def start(self, i, d): ...

    def read(self, i):
        d = self.d[i]
        R = d.xmat[self.torso]
        self.zz[i] = R[8]
        self.th[i] = np.arctan2(R[2], R[8])                          # pitch of the torso, 0 hanging, pi upside down
        self.w[i] = d.qvel[4]
        self.p[i], self.v[i] = d.qpos[:3] - bar.BAR, d.qvel[:3]
        self.q[i] = (d.qpos[self.qa] * SIGN).mean(0)
        self.dq[i] = (d.qvel[self.va] * SIGN).mean(0)
        z = d.site_xpos[self.sites, 2]
        self.head[i], self.feet[i] = z[0], (z[1] + z[2]) / 2
        self.com[i] = d.subtree_com[self.pelvis, 2]
        self.side[i] = abs(d.qpos[1]) + abs(R[7])
        self.force[i] = d.actuator_force
        if self.fast:
            f, load = d.efc_force[:12].reshape(2, 2, 3).sum(1), []
            for h in (0, 1):
                arm = d.xpos[self.palms[h]] - d.xpos[self.fore[h]]
                along = f[h] @ arm / np.linalg.norm(arm)
                load.append((along, -along, np.linalg.norm(f[h] - along * arm / np.linalg.norm(arm))))
            self.pull[i], self.push[i], self.shear[i] = np.max(load, 0)

    def obs(self):
        s, c = np.sin(self.th), np.cos(self.th)
        return np.concatenate([np.stack([s, c, 0.2 * self.w, self.zz, self.p[:, 0], self.p[:, 2],
                                         0.3 * self.v[:, 0], 0.3 * self.v[:, 2]], 1),
                               self.q - Q0, 0.1 * self.dq, self.cmd - Q0, self.head[:, None] - 2.8,
                               self.feet[:, None] - 2.8], 1).astype(np.float32)

    # ---- action ------------------------------------------------------------------------------------------
    def ctrl(self, act):
        self.prev[:], self.last[:] = self.last, np.clip(act, -3, 3)
        self.cmd += SMOOTH * (np.clip(Q0 + SCALE * self.last, self.lo, self.hi) - self.cmd)
        return self.cmd.copy()

    def step(self, act):
        q = self.ctrl(act)
        for i, d in enumerate(self.d):
            d.ctrl[:] = self.rest
            d.ctrl[self.act_id] = q[i] * SIGN
            if self.fast:                                            # the real grip drags on the bar
                load = 0.02 * max(self.pull[i], self.push[i], self.shear[i], 100)      # bar radius times grip load
                for b in self.palms:
                    d.xfrc_applied[b, 4] = -self.drag[i] * load * np.tanh(3 * d.cvel[b, 1])
            mujoco.mj_step(self.m, d, self.substeps)
            self.read(i)
        self.t += 1

    # ---- official reward ---------------------------------------------------------------------------------
    def official(self):
        up = tolerance(-self.zz, 0.9, np.inf, 1.9, "linear", 0)
        feet = (1 + tolerance(self.feet, 4.8, np.inf, 2.0, "linear", 0)) / 2
        small = tolerance(self.force, 0, 0, 10, "quadratic", 0).mean(1)
        return up * feet * (4 + small) / 5


class Train(Body):
    MIX = (0.5, 0.25)            # share of episodes from the hang, and from near the handstand; the rest mid-swing
    HOLD = (1100.0, 400.0, 250.0)    # newtons per hand (pull, push, shear) before the training reward charges for it

    def start(self, i, d):
        self.drag[i] = self.rng.uniform(0.2, 1.0)
        u = self.rng.random()
        if u < self.MIX[0]:
            return
        top = u < sum(self.MIX)
        a = np.pi + self.rng.normal(0, 0.15) if top else self.rng.uniform(-np.pi, np.pi)
        w = self.rng.normal(0, 0.5 if top else 2.5)
        quat, r = np.array([np.cos(a / 2), 0, np.sin(a / 2), 0]), np.zeros(3)
        mujoco.mju_rotVecQuat(r, d.qpos[:3] - bar.BAR, quat)
        out = np.zeros(4); mujoco.mju_mulQuat(out, quat, d.qpos[3:7])
        d.qpos[:3], d.qpos[3:7] = bar.BAR + r, out
        d.qvel[:3], d.qvel[4] = np.cross([0, w, 0], r), w

    def reward(self):
        off = self.official()
        jerk = ((self.last - self.prev) ** 2).mean(1)
        r = 2 * off + 0.15 * (self.com - 1.7) - 0.05 * jerk - 0.0005 * (self.dq ** 2).mean(1) \
            - sum(0.5 * np.clip(f / h - 1, 0, 2) for f, h in zip((self.pull, self.push, self.shear), self.HOLD)) - 0.5 * np.clip(self.side - 0.1, 0, 1)
        dead = (self.head < 2.0) | (self.side > 0.8)
        r = r - 5 * dead
        return r, dead, {"official": off, "above": (self.com > 3.4).astype(float), "pull": self.pull.copy(),
                         "push": self.push.copy(), "shear": self.shear.copy()}
