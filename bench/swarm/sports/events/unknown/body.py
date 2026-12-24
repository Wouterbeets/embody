"""The body for poles and mazes it has never seen. Lidar -> map -> way -> line -> the walker of the obstacle course."""
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "course"), str(HERE.parents[2] / "sensors")]
import event
from guide import Map, Planner, corridor_line, limbs, smooth, weave_line
from skill import Net


class Steered(event.Walker):
    """The course walker with its line set from outside. EXTRA = 3 adds what the maze walker was trained to see."""

    def setup(self):
        super().setup()
        self.left, self.last_line = np.full(self.k, 2.0), np.zeros(self.k)

    def extra_obs(self):
        return self.v[:, None] if self.EXTRA == 1 else np.stack([self.v, np.clip(self.left, -1, 2), self.last_line], 1)


class Weaver(Steered):
    EXTRA = 1


class Router(Steered):
    EXTRA = 3


class Body:
    """look(points, pose steps ago) takes lidar frames; act() returns joint targets. goal is None in a pole lane."""
    CHAINS = [[f"{s}_{b}" for b in ("shoulder_pitch_link", "shoulder_yaw_link", "elbow_link")] for s in ("left", "right")] + \
             [[f"{s}_{b}" for b in ("hip_pitch_link", "knee_link", "ankle_link")] for s in ("left", "right")]
    REACH = [0.12, 0.12, 0.14, 0.14]
    EYE, TILT = np.array([0.05, 0.0, 0.68]), 0.05112                  # lidar in torso_link; upside down like the G1's

    def __init__(self, model, data, goal=None, policy=None):
        self.goal, self.hands = goal, model.nu > 19
        kind = "maze" if goal is not None else "pole"
        file = HERE / "policies" / f"{kind}.npz"
        file = policy or (file if file.exists() else HERE.parent / "course" / "policies" / f"h1-{kind}.npz")
        self.net = Net(Router if goal is not None else Weaver, file, model, data)
        self.ev, self.t = self.net.ev, 0
        self.map = Map()
        self.plan = Planner(0.42, 0.75) if goal is not None else Planner(0.36, 0.70, back=8.0, ramp=0.06)
        self.ids = [[model.body(n).id for n in c] for c in self.CHAINS]
        self.sites = [model.site(f"{s}_hand").id for s in ("left", "right")]
        self.path, self.speed = np.zeros((1, 2)), 0.0
        self.poses, self.slip = {}, np.zeros(2)             # slip: error of its own position, for the drift test

    # ---- seeing -------------------------------------------------------------------------------------------------
    def remember(self):
        """Its own pose now, from its joints: needed when the frame taken now is delivered later."""
        d = self.ev.d[0]
        chains = [d.xpos[i].copy() for i in self.ids]
        for k, s in enumerate(self.sites):
            tip = d.site_xpos[s] + 0.18 * (d.site_xpos[s] - d.xpos[self.ids[k][-1]]) / np.linalg.norm(d.site_xpos[s] - d.xpos[self.ids[k][-1]])
            chains[k] = np.vstack([chains[k], d.site_xpos[s], tip])
        self.poses[self.t] = chains
        self.poses.pop(self.t - 20, None)

    def look(self, frame):
        """frame: [(step it was taken, points in the world frame by the pose of that step)]"""
        for t, p in frame:
            if t in self.poses:
                self.map.add(p[~limbs(p, [c + np.r_[self.slip, 0.0] for c in self.poses[t]], self.REACH)])

    # ---- deciding -----------------------------------------------------------------------------------------------
    def decide(self):
        p = self.ev.qpos[0, :2] + self.slip
        if self.goal is None:
            corner, far = self.map.window((p[0] - 1.0, -4.0), (p[0] + 7.0, 4.0))
            end = p[0] + 6.0
            path = self.plan.way(corner, far, p, lambda X, Y: (np.abs(X - end) < 0.06) & (np.abs(Y) < 3), float(self.ev.heading()[0]))
        else:
            corner, far = self.map.window(np.minimum(p, self.goal) - 5, np.maximum(p, self.goal) + 5)
            path = self.plan.way(corner, far, p, lambda X, Y: np.hypot(X - self.goal[0], Y - self.goal[1]) < 0.08)
        self.path = smooth(path, 0.15 if self.goal is None else 0.25)

    def steer(self):
        ev, p = self.ev, self.ev.qpos[0, :2] + self.slip
        self.follow(ev, p)
        ev.org[0] -= self.slip

    def follow(self, ev, p):
        if self.goal is None:
            ev.org[0], ev.th[0] = weave_line(self.path, p)
            ev.v[0] = 0.9
            return
        gap = np.hypot(*(self.goal - p))
        if gap < 0.8:
            if not ev.last_line[0]:
                ev.last_line[0], ev.th[0] = 1.0, np.arctan2(*(self.goal - p)[::-1])
            ev.org[0] = self.goal
            left = np.array([np.cos(ev.th[0]), np.sin(ev.th[0])]) @ (self.goal - p)
            ev.left[0], ev.v[0] = left, np.clip(1.5 * left, 0, 1.6)
            return
        ev.last_line[0] = 0
        ev.org[0], ev.th[0], ev.left[0], ev.v[0] = corridor_line(self.path, p)

    def act(self):
        if self.t % 5 == 0:
            self.decide()
        self.steer()
        return self.net.act()

    def after(self):
        self.net.after()
        self.t += 1
