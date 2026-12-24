"""Which of the things the eye found is the one to work on. The robot is laid down with its soles toward its fixture, a metre away.

    look = Look("OpenDrawer"); look.tick(state) every tick; look(state) -> (world place, heading of a body facing it) or None
"""
import json
import math
from pathlib import Path

import numpy as np

from eye import Eye, quat_mat

KIND = {"OpenDrawer": "drawer_handle", "CloseDrawer": "drawer_handle", "TurnOnSinkFaucet": "lever", "StartCoffeeMachine": "coffee_button"}


class Look:
    WIDE, VOTES = 0.45, 1.5                                        # a thing further to the side than this belongs to a neighbour

    def __init__(self, task):
        self.kind, self.eye, self.yaw = KIND[task], Eye(), None
        given = Path(__file__).with_name("given.json")             # STAND-IN: a place written down before the run, for things the eye cannot find yet
        self.given = json.loads(given.read_text()) if given.exists() else None

    def tick(self, s):
        if self.yaw is None:                                       # on its back: soles first, chest up
            R = quat_mat(s["body"]["pelvis_quat"]); d = R[:2, 0] - R[:2, 2]
            self.yaw = round(math.atan2(d[1], d[0]) / (math.pi / 2)) * math.pi / 2
            self.start = np.array(s["body"]["pelvis_pos"][:2])
        self.eye.tick(s)

    VIEWS = (-0.22, 0.0), (-0.15, 0.28), (-0.15, -0.28), (-0.45, 0.0), (0.0, 0.1), (0.0, -0.1)     # ahead and left of where it lay

    def view(self, k):
        c, n = math.cos(self.yaw), math.sin(self.yaw); a, l = self.VIEWS[k % len(self.VIEWS)]
        return self.start[0] + a * c - l * n, self.start[1] + a * n + l * c, self.yaw - 0.5 * l

    def __call__(self, s):
        if self.given: return np.array(self.given), self.yaw
        c, n, best = math.cos(self.yaw), math.sin(self.yaw), None
        for p, doubt, votes, last in self.eye.find(self.kind, self.VOTES):
            d = p[:2] - self.start; ahead, side = d @ (c, n), abs(d @ (-n, c))
            if 0.2 < ahead < 1.8 and side < self.WIDE and doubt < 0.05:
                cost = side + 0.5 * max(0.0, 0.85 - p[2]) + (0.1 if votes < 4 else 0)       # the top one of a stack
                if best is None or cost < best[0]: best = cost, p
        return best and (best[1], self.yaw)
