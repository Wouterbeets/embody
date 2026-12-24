"""After the release: the shared kit's running policy (kit/g1_run.npz), told to stay behind the line. It can take steps."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kit"))
import g1 as kit
from ppo import Policy


class Legs(kit.G1):
    CLOCK = True

    def __init__(self, g):                                  # one body, the thrower's own model and data
        n = kit.N
        self.g, self.k, self.m, self.ms, self.d = g, 1, g.m, [g.m], [g.d]
        ids = [g.m.joint(j).id for j in kit.JOINTS]
        self.qa, self.va = g.m.jnt_qposadr[ids], g.m.jnt_dofadr[ids]
        self.lo, self.hi = g.m.jnt_range[ids].T.copy()
        self.slot = self.va - g.v0
        self.foot_id = g.foot_body
        self.qpos, self.qvel, self.R, self.feet = np.zeros((1, g.m.nq)), np.zeros((1, g.m.nv)), np.zeros((1, 3, 3)), np.zeros((1, 2, 3))
        self.last, self.prev, self.phase, self.rate, self.cmd = np.zeros((1, n)), np.zeros((1, n)), np.zeros(1), np.ones(1), np.zeros((1, 3))
        kp, kd = g.kp.copy(), g.kd.copy()
        kp[self.slot], kd[self.slot] = kit.KP, kit.KD
        g.c.kp2[:], g.c.kd2[:] = kp, kd
        self.pi = Policy(kit.HERE / "g1_run.npz")
        self.home, self.gain, self.start = -.45, 1.0, 0.5                 # half a stride in: the back foot steps first

    def begin(self):
        self.last[:] = self.prev[:] = 0; self.phase[:] = self.start; self.rate[:] = 1
        self.hold = np.zeros(43)
        self.g.c.legs = 1

    def act(self):
        self.read(0)
        x, y, yaw = self.qpos[0, 0], self.qpos[0, 1], np.arctan2(self.R[0, 1, 0], self.R[0, 0, 0])
        v = np.clip(self.gain * np.array([self.home - x, -y]), -.8, .5)
        self.cmd[0] = v[0] * np.cos(yaw) + v[1] * np.sin(yaw), v[1] * np.cos(yaw) - v[0] * np.sin(yaw), np.clip(-1.5 * yaw, -.8, .8)
        rest = self.still()
        q = self.joints(self.pi(self.obs()))
        self.hold[self.slot] = q[0]
        self.g.c.hold[:] = self.hold
        self.phase = np.where(rest, self.phase, (self.phase + kit.DT * (1.1 + 0.28 * self.pace()) * self.rate) % 1.0)
