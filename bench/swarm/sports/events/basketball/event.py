"""h1-basketball in three learned stages that share one observation: catch, carry, shoot.

A stage starts either from the official reset (catch) or from a bank of states in which the stage before it ended.
"""
from pathlib import Path

import mujoco
import numpy as np

from h1 import Event, tolerance

HERE = Path(__file__).parent
HOOP = np.array([5.9, 0, 2.25])
G = 9.81
RADIUS = 0.1193


def miss(p, v, z=HOOP[2]):
    """Horizontal distance from the hoop centre where a free ball falls through hoop height, and its height at the front rim."""
    h = p[..., 2] - z
    disc = v[..., 2] ** 2 + 2 * G * h
    ok = disc > 0
    t = (v[..., 2] + np.sqrt(np.maximum(disc, 0))) / G
    ok &= t > 0
    gap = np.hypot(p[..., 0] + v[..., 0] * t - HOOP[0], p[..., 1] + v[..., 1] * t)
    apex = p[..., 2] + np.maximum(v[..., 2], 0) ** 2 / (2 * G)
    return gap, ok, apex


class Body(Event):
    MODEL, EXTRA, STAGE = "h1_pos_basketball", 17, "catch"
    HORIZON = 120
    TOUCH = ("ankle", "torso", "shoulder", "elbow", "hand", "pelvis", "hip", "knee")

    def setup(self):
        k, m = self.k, self.m
        self.ball = m.body("basketball").id
        self.ball_geom = m.geom("basketball_collision").id
        self.hands = [m.site("left_hand").id, m.site("right_hand").id]
        self.side, self.touched, self.held = np.zeros(k, bool), np.zeros(k, bool), np.zeros(k, bool)
        self.rel, self.relv, self.bp, self.bv = (np.zeros((k, 3)) for _ in range(4))
        self.hand = np.zeros((k, 2, 3))
        self.free = np.zeros(k, int)
        self.hit_hoop = np.zeros(k, bool)

    def begin(self, i):
        super().begin(i)
        if hasattr(self, "touched"):
            self.touched[i] = self.hit_hoop[i] = False
            self.free[i] = 0

    def throw_in(self, i):
        """The official reset of the ball."""
        d = self.d[i]
        mujoco.mj_kinematics(self.m, d)
        a = self.rng.random() * 1.45 * self.rng.choice([1, -1])
        d.qvel[-6:-4] = -7.5 * np.cos(a), -7.5 * np.sin(a)
        d.qpos[-7:-4] = 1.5 * np.cos(a), 1.5 * np.sin(a), 0.3924 + d.site_xpos[self.hands[0], 2]

    def reset_state(self, i):
        self.throw_in(i)
        self.side[i] = self.d[i].qpos[-6] < 0

    def after_step(self, i):
        d = self.d[i]
        self.bp[i], self.bv[i] = d.qpos[-7:-4], d.qvel[-6:-3]
        self.hand[i] = d.site_xpos[self.hands]
        yaw = np.arctan2(self.R[i, 1, 0], self.R[i, 0, 0])
        c, s = np.cos(yaw), np.sin(yaw)
        W = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
        self.W = getattr(self, "W", np.zeros((self.k, 3, 3)))
        self.W[i] = W
        self.rel[i] = W @ (self.bp[i] - d.xpos[self.torso])
        self.relv[i] = W @ (self.bv[i] - d.qvel[:3])
        held = False
        for a, b in self.pairs:
            if self.ball_geom in (a, b):
                self.touched[i] = True
                other = b if a == self.ball_geom else a
                if self.robot_geom[other]:
                    held = True
                else:
                    self.hit_hoop[i] = True
        self.held[i] = held
        self.free[i] = 0 if held else self.free[i] + 1

    def flipped(self):
        return self.side

    def extra_obs(self):
        hoop = np.einsum("kij,kj->ki", self.W, HOOP - self.qpos[:, :3])
        hands = np.einsum("kij,khj->khi", self.W, self.hand - self.bp[:, None]).reshape(self.k, 6)
        return np.concatenate([3 * self.rel, 0.3 * self.relv, 0.4 * hoop, 3 * hands,
                               self.held[:, None], np.minimum(self.t, 50)[:, None] / 25], 1)

    def mirror_extra(self, e):
        s = np.array([1, -1, 1.0])
        return np.concatenate([e[:, :3] * s, e[:, 3:6] * s, e[:, 6:9] * s, e[:, 12:15] * s, e[:, 9:12] * s, e[:, 15:]], 1)

    # the official reward, without the 1000 for a basket
    def near(self):
        far = np.linalg.norm(self.hand - self.bp[:, None], axis=2).max(1)
        return tolerance(far, 0, 0.2, 1)

    def official(self):
        s, n = self.stand() * self.small_control(), self.near()
        self.gap3 = np.linalg.norm(self.bp - HOOP, axis=1)
        return np.where(self.touched, 0.15 * s + 0.05 * n + 0.8 * tolerance(self.gap3, 0, 0, 7, "linear"), 0.5 * (s + n))


class Train(Body):
    HOLD = (0.30, 0.0, 0.22)

    def speed_up(self):
        """4 ms physics with every contact kept. Without shoulder-torso contact the arms close further than they
        really can, and a catch learned that way drops every ball on the official physics."""
        self.m.opt.timestep, self.substeps = 0.004, 5

    def reward(self):
        off = self.official()
        gone = (self.bp[:, 2] < 0.75) | (np.linalg.norm(self.rel[:, :2], axis=1) > 2.2)
        dead = gone | (self.headz < 1.25) | (self.upright < 0.6)
        d = np.linalg.norm(self.rel - self.HOLD, axis=1)
        still = np.exp(-(self.relv ** 2).sum(1))
        yaw = self.heading()
        r = 0.5 + 1.0 * self.stand() + 1.0 * np.exp(-4 * d) + self.near() + self.touched * self.held * (0.5 + 0.5 * still) \
            - 0.05 * self.smooth() - 0.2 * np.minimum(yaw ** 2, 2) - 0.01 * (self.qvel[:, 3:6] ** 2).sum(1) \
            - 0.0005 * (self.qvel[:, self.va] ** 2).mean(1)
        return r, dead, {"official": off, "kept": ~gone * 1.0, "fell": (self.headz < 1.25) * 1.0, "held": self.held * 1.0}
