"""Throws on the court: the champion body's own learned legs, the swing on top. Used by the search and to check the throw that comes out of it."""
import copy
import math
import os
import sys
from pathlib import Path

import mujoco
import numpy as np

import swing

HERE = Path(__file__).resolve().parent
BODY = Path(os.environ.get("BODY", HERE.parent.parent / "kitchen60/runs/2-unknown-k54/body"))
sys.path.append(str(BODY))
from loco_policy import PolicyRunner  # noqa: E402

RING_Z, GRIP = 1.5, (.10, .05, 0.)       # ring height; where the ball goes in the right hand, seen from the wrist


class Court:
    def __init__(self, path):
        self.m = m = mujoco.MjModel.from_binary_path(str(path)); self.d = mujoco.MjData(m)
        names = [m.joint(int(m.actuator_trnid[a, 0])).name for a in range(m.nu)]
        hand = lambda s: sorted((a for a, n in enumerate(names) if f"{s}_hand" in n), key=lambda a: m.actuator_trnid[a, 0])
        self.act = np.array([a for a, n in enumerate(names) if "hand" not in n] + hand("left") + hand("right"))
        j = m.actuator_trnid[self.act, 0]
        self.qa, self.va, self.lim = m.jnt_qposadr[j], m.jnt_dofadr[j], m.actuator_ctrlrange[self.act, 1]
        self.lo, self.hi = m.jnt_range[j].T
        self.root = int(m.jnt_qposadr[m.body("robot0_pelvis").jntadr[0]]); self.rv = int(m.jnt_dofadr[m.body("robot0_pelvis").jntadr[0]])
        self.bq, self.bv = int(m.joint("ball").qposadr[0]), int(m.joint("ball").dofadr[0])
        self.palm = m.body("robot0_right_wrist_yaw_link").id
        self.feet = [m.body(f"robot0_{s}_ankle_roll_link").id for s in ("left", "right")]
        self.run = PolicyRunner("loco_policy", self.lo, self.hi)
        self.net = self.run.net

    def state(self):
        d, f = self.d, [0., 0.]
        w = np.zeros(6)
        for i in range(d.ncon):
            for k, b in enumerate(self.feet):
                if b in (self.m.geom_bodyid[d.contact[i].geom1], self.m.geom_bodyid[d.contact[i].geom2]):
                    mujoco.mj_contactForce(self.m, d, i, w); f[k] += max(0., w[0])
        r, v = self.root, self.rv
        return {"body": {"pelvis_pos": d.qpos[r:r + 3].tolist(), "pelvis_quat": d.qpos[r + 3:r + 7].tolist(), "pelvis_vel": d.qvel[v:v + 3].tolist(),
                         "pelvis_angvel": d.qvel[v + 3:v + 6].tolist(), "foot_fn": f},
                "motors": {"q": d.qpos[self.qa].tolist(), "dq": d.qvel[self.va].tolist()}}

    def step(self, ten, opened, ball=False):
        """One 2 ms tick: learned legs, our waist, arms and right hand. ball=True: somebody's hand keeps the ball in the palm."""
        d, n = self.d, self.net
        st = self.state() if self.run.k % 10 == 0 else None
        up = [*ten[:3], *swing.LEFT, *ten[3:]]
        q = np.array(self.run.step(st, (0., 0., 0.), 0., up) + [0.] * 7 + list(swing.OPEN if opened else swing.CLOSE))
        kp, kd = np.array(n.kp), np.array(n.kd)
        kp[list(swing.JOINTS)], kd[list(swing.JOINTS)] = swing.KP, swing.KD
        kp[36:], kd[36:] = swing.FINGER
        if ball:
            R = d.xmat[self.palm].reshape(3, 3)
            d.qpos[self.bq:self.bq + 3] = d.xpos[self.palm] + R @ GRIP; d.qvel[self.bv:self.bv + 6] = 0
            d.qvel[self.bv:self.bv + 3] = self.d.qvel[self.rv:self.rv + 3]
        d.ctrl[self.act] = np.clip(kp * (q - d.qpos[self.qa]) - kd * d.qvel[self.va], -self.lim, self.lim)
        mujoco.mj_step(self.m, d)

    def ready(self, seed):
        """Standing, ball handed over, a moment of calm. Returns something `load` can start throws from."""
        m, d, r = self.m, self.d, np.random.default_rng(seed)
        mujoco.mj_resetData(m, d); self.run.reset()
        d.qpos[self.root:self.root + 7] = [0, 0, .78, 1, 0, 0, 0]
        d.qpos[self.qa[:29]] = np.array(self.net.q0) + r.normal(0, .03, 29)
        d.qpos[self.bq:self.bq + 3] = [0, 3, .04]
        start = [*self.net.q0[12:15], *self.net.q0[22:29]]
        for i in range(750 + int(r.integers(0, 100))):
            k = swing.smooth(i / 400)
            self.step([a + (b - a) * k for a, b in zip(start, swing.READY)], i < 500, 400 < i < 650)
        return d.qpos.copy(), d.qvel.copy(), copy.deepcopy({k: v for k, v in vars(self.run).items() if k in ("k", "prev", "tgt", "phase", "dh")})

    def load(self, s):
        mujoco.mj_resetData(self.m, self.d)
        self.d.qpos[:], self.d.qvel[:] = s[:2]; vars(self.run).update(copy.deepcopy(s[2])); mujoco.mj_forward(self.m, self.d)

    def throw(self, p, turn=0., after=.12, hook=None):
        """One throw. Where the ball comes down through ring height, seen from the stance (x ahead, y left), by ballistics from just after release."""
        d, i, t1 = self.d, 0, swing.release(p)
        at = d.qpos[self.root:self.root + 7].copy(); yaw = 2 * math.atan2(at[6], at[3])
        while i * .002 < t1 + after:
            q, opened = swing.targets(p, i * .002, turn)
            self.step(q, opened); i += 1
            if hook: hook(i * .002)
        x, v = d.qpos[self.bq:self.bq + 3] - [at[0], at[1], 0], d.qvel[self.bv:self.bv + 3].copy()
        held = np.linalg.norm(d.qpos[self.bq:self.bq + 3] - d.xpos[self.palm]) < .22
        disc = v[2] ** 2 - 2 * 9.81 * (RING_Z - x[2])
        T = (v[2] + math.sqrt(max(0., disc))) / 9.81
        h = x + v * T
        c, s = math.cos(yaw), math.sin(yaw)
        w = d.qpos[self.root + 3:self.root + 7]
        up = 1 - 2 * (w[1] ** 2 + w[2] ** 2)
        return dict(x=c * h[0] + s * h[1], y=c * h[1] - s * h[0], short=max(0., -disc), held=held, v=v, start=x, up=up, steep=math.atan2(math.sqrt(max(0, disc)), math.hypot(v[0], v[1])),
                    apex=x[2] + max(0, v[2]) ** 2 / 19.62, drift=float(np.linalg.norm(d.qvel[self.rv:self.rv + 3])))
