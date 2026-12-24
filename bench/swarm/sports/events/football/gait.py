"""The running policy of bench/kitchen42 (l1_run.py) for k robots at once, with room for event inputs behind its own 103."""
import pathlib

import numpy as np

import pitch  # noqa: F401  puts the kit on the path
from g1 import FLIP, HEAD_FLIP, KD, KP, MIRROR, Q0, SCALE  # noqa: F401

HERE = pathlib.Path(__file__).resolve().parent
BASE, CAD = 103, 0.3
DT = 0.02                            # one decision


# Two extra outputs move the swinging leg as a whole (in the mirrored frame that is the right leg), so that exploration reaches a real
# kick: hip flexion and knee flexion, radians per unit.
SWING = np.zeros((2, 29))
SWING[0, 6], SWING[1, 9] = -1.0, 1.0


class Gait:
    """Clock, memory and observation. The second half of each stride is the mirror image of the first."""

    def __init__(self, robot, swing=SWING, idle=False):
        """swing: what the outputs after the 30th move. idle: feet planted, no stride clock; phase only says which side is mirrored."""
        k, self.swing, self.idle = robot.k, swing, idle
        self.r, self.phase, self.rate, self.act, self.cmd = robot, np.zeros(k), np.ones(k), np.zeros((k, 29)), np.zeros((k, 3))
        self.was, self.fresh = np.zeros((k, 29)), np.ones(k, bool)

    def reset(self, i, phase=0.0):
        self.phase[i], self.rate[i], self.act[i], self.was[i], self.cmd[i], self.fresh[i] = phase, 1, 0, 0, 0, True

    def flipped(self):
        return self.phase >= 0.5

    def _look(self):
        r, yaw = self.r, self.r.yaw()
        c, s = np.cos(yaw), np.sin(yaw)
        vx, vy = r.v[:, 0] * c + r.v[:, 1] * s, r.v[:, 1] * c - r.v[:, 0] * s
        return vx, vy, np.hypot(vx, vy)

    def tick(self, cmd):
        """Once per decision, before obs(): advance the clock, then take the new command (forward, left, turn) in the heading frame."""
        speed = self._look()[2]
        pace = np.maximum(np.hypot(self.cmd[:, 0], self.cmd[:, 1]) + 0.3 * np.abs(self.cmd[:, 2]), speed)
        go = ~self.fresh & (not self.idle) & ~((np.abs(self.cmd).sum(1) < 0.05) & (speed < 0.4))
        self.phase = np.where(go, (self.phase + DT * (1.1 + 0.28 * pace) * self.rate) % 1.0, self.phase)
        self.cmd[:], self.fresh[:] = cmd, False

    def obs(self):
        r, cmd = self.r, self.cmd
        vx, vy, speed = self._look()
        rest = self.idle | (np.abs(cmd).sum(1) < 0.05) & (speed < 0.4)
        th, f = 2 * np.pi * self.phase, self.flipped()[:, None]
        R, z = r.R, np.zeros(r.k)
        head = np.stack([0.25 * r.w[:, 0], 0.25 * r.w[:, 1], 0.25 * r.w[:, 2], -R[:, 2, 0], -R[:, 2, 1], -R[:, 2, 2],
                         0.3 * cmd[:, 0], cmd[:, 1], 0.5 * cmd[:, 2], 0.3 * vx, vy, r.v[:, 2], 5 * (r.pos[:, 2] - 0.75),
                         np.where(rest, z, np.sin(th)), np.where(rest, z, np.cos(th)), rest.astype(float)], 1)
        parts = [r.q - Q0, 0.05 * r.dq, 0.5 * self.act]
        return np.concatenate([np.where(f, HEAD_FLIP * head, head), *(np.where(f, x[:, MIRROR] * FLIP, x) for x in parts)], 1)

    def targets(self, y):
        """Network output (k, 30 or more) in the mirrored frame -> joint targets."""
        a = y[:, :29] + (y[:, 30:] @ self.swing / SCALE if y.shape[1] > 30 else 0)
        a = np.clip(a, -12, 12)
        self.was[:] = self.act
        self.act[:] = np.where(self.flipped()[:, None], a[:, MIRROR] * FLIP, a)
        self.rate = 1 + CAD * np.clip(0.5 * y[:, 29], -1, 1)
        return np.clip(Q0 + SCALE * self.act, self.r.lo, self.r.hi)
