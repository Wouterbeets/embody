"""Practice for the walker: winding lines, corridor corners and sudden turn-backs, drawn at random. No layouts are used here.

    python kit/ppo.py events/unknown/practice.py:Weave --out /tmp/weave --hours 0.5 --init pole.pt --std 0.2
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "course"), str(HERE.parents[2] / "sensors")]
import numpy as np

from body import Router, Weaver
from guide import corridor_line, smooth, weave_line


class Follow:
    MODEL, HORIZON, SOLID, NUDGE = "h1_pos_walk", 700, True, 0.05
    CHANGE = 1 / 150                                       # chance per step that the plan changes under its feet

    def reset_state(self, i):
        d, r = self.d[i], self.rng
        yaw = r.normal(0, 0.15) if r.random() < 0.3 or isinstance(self, Weaver) else r.uniform(-np.pi, np.pi)
        d.qpos[3:7] = [np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]
        self.paths = getattr(self, "paths", [None] * self.k)
        self.new_path(i, d.qpos[:2].copy(), yaw)
        self.aim(i, d.qpos[:2])

    def step(self, act):
        super().step(act)
        yaw = self.heading()
        change = self.rng.random(self.k) < self.CHANGE
        for i in range(self.k):
            if change[i]:
                self.new_path(i, self.qpos[i, :2].copy(), yaw[i])
            if self.t[i] % 5 == 0 or change[i]:
                self.aim(i, self.qpos[i, :2])

    def common(self):
        _, lat, vs, vl, off = self.track()
        speed = np.clip(1 - np.abs(vs - self.v) / np.maximum(self.v, 0.6), 0, 1)
        good = self.small_control() * self.stand()
        r = good * (0.4 + 1.6 * speed) + 0.2 * np.exp(-(off / 0.4) ** 2) + 0.4 * np.exp(-(lat / 0.12) ** 2) \
            + 0.2 * self.gait() * (self.t > 25) - 0.05 * self.smooth() - 0.02 * (self.qvel[:, 3:5] ** 2).sum(1)
        dead = (self.headz < 1.1) | (self.upright < 0.4)
        return r, dead, good * speed, lat


class Weave(Follow, Weaver):
    """The way between poles: bends every 0.5 to 2 m, never more than 60 degrees off the lane. Arms and hands stay in."""
    HAND, WIDE = 0.13, 0.305

    def setup(self):
        super().setup()
        self.arm = [self.m.body(f"{s}_{b}_link").id for s in ("left", "right") for b in ("shoulder_roll", "shoulder_yaw", "elbow", "knee", "ankle")]
        self.sites = [self.m.site(s).id for s in ("left_hand", "right_hand")]
        self.width = np.zeros(self.k)

    def after_step(self, i):
        d, n = self.d[i], np.array([-np.sin(self.th[i]), np.cos(self.th[i])])
        side = lambda p: np.abs((p[:, :2] - self.org[i]) @ n).max()
        self.width[i] = max(side(d.xpos[self.arm]) + 0.055, side(d.site_xpos[self.sites]) + self.HAND)

    def new_path(self, i, p, yaw):
        r, out = self.rng, [p]
        while len(out) < 30:
            a = r.uniform(-1.05, 1.05) * r.choice([0.3, 1.0])
            out.append(out[-1] + r.uniform(0.5, 2.0) * np.array([np.cos(a), np.sin(a)]))
        self.paths[i] = smooth(np.array(out), 0.15)

    def aim(self, i, p):
        self.org[i], self.th[i] = weave_line(self.paths[i], p)
        self.v[i] = 0.9

    def reward(self):
        r, dead, q, lat = self.common()
        r = r - 5 * np.clip(self.width - self.WIDE, 0, 0.3) * (self.t > 50)
        return r, dead, {"official": q, "lat": np.abs(lat), "width": self.width.copy()}


class Corridors(Follow, Router):
    """Right-angle corners, turn-backs and a stop at the end. The plan can flip at any moment, as when a way proves closed."""

    def new_path(self, i, p, yaw):
        r = self.rng
        a = yaw + r.choice([0, 0, np.pi / 2, -np.pi / 2, np.pi, np.pi]) + r.normal(0, 0.15)
        out = [p + r.normal(0, 0.1, 2)]
        for _ in range(int(r.integers(1, 6))):
            out.append(out[-1] + r.choice([1.5, 3.0, 3.0, 6.0]) * np.array([np.cos(a), np.sin(a)]))
            a += r.choice([0, np.pi / 2, -np.pi / 2])
        self.paths[i] = smooth(np.array(out), 0.25)
        self.last_line[i] = 0

    def aim(self, i, p):
        end = self.paths[i][-1]
        if np.hypot(*(end - p)) < 0.8:
            if not self.last_line[i]:
                self.last_line[i], self.th[i] = 1.0, np.arctan2(*(end - p)[::-1])
            self.org[i] = end
            self.left[i] = np.cos(self.th[i]) * (end - p)[0] + np.sin(self.th[i]) * (end - p)[1]
            self.v[i] = np.clip(1.5 * self.left[i], 0, 1.6)
        else:
            self.last_line[i] = 0
            self.org[i], self.th[i], self.left[i], self.v[i] = corridor_line(self.paths[i], p)

    def reward(self):
        r, dead, q, lat = self.common()
        r = r + self.last_line * 0.6 * np.exp(-(self.left ** 2 + lat ** 2) / 0.03) - 0.5 * np.clip(np.abs(lat) - 0.25, 0, 0.5)
        return r, dead, {"official": q, "lat": np.abs(lat), "ends": self.last_line.copy()}
