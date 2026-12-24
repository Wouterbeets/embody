"""Run flat out in the direction the robot faces: the 100 m network. On its own track it is asked for 8.5 m/s. On this grass that
made it fall 4 times in 5, so here it is asked for 6.5 (practice: 40 m in 8.8 s, no fall in 5)."""
import numpy as np

from gait import Gait
from ppo import Policy

SPEED = 6.5


class Skill:
    def __init__(self, here, body):
        self.b, self.pi, self.speed = body, Policy(here / "sprint.npz"), SPEED

    def begin(self):
        r = self.b.r
        self.g, self.y, self.yaw = Gait(r), r.pos[0, 1], r.yaw()[0]
        self.g.reset(0)
        self.g.tick(self.command())

    def command(self):
        r = self.b.r
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        x, y = r.pos[0, 0] - self.b.start[0], r.pos[0, 1] - self.b.start[1]
        off, (vx, vy) = c * y - s * x, (c * r.v[0, 0] + s * r.v[0, 1], c * r.v[0, 1] - s * r.v[0, 0])
        turn = r.yaw()[0] - self.yaw
        err = -np.clip(0.4 * off, -0.5, 0.5) - np.arctan2(np.sin(turn), np.cos(turn))
        lim = 1.4 if abs(err) > 0.6 else 0.8
        return np.array([[min(self.speed, max(0, vx) + 5) * min(1, 1.35 * max(0, np.cos(err)) ** 3),
                          np.clip(-0.9 * off - 0.3 * vy, -0.2, 0.2), np.clip(4 * err, -lim, lim)]])

    def act(self):
        return self.g.targets(self.pi(self.g.obs().astype(np.float32)))

    def after(self):
        self.g.tick(self.command())
