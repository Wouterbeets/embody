"""The two-handed cook for the harder setting (rand-full), where the one fixed camera has been moved and an arm often hides the food from it.

One reflex is new, everything else is body_pixels.py as frozen: before each grasp the right hand holds its own wrist camera over the
food, and only looks taken from there say where to grasp.
  enters  door wide, food loose, fewer than ENOUGH close looks since the food was last touched
  leaves  ENOUGH close looks, or the time is up (then the other viewpoint)
"""
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent))
from body import FLAT, X, Z, pose  # noqa: E402
from body_pixels import Body as Remembering  # noqa: E402

EYE, AXIS = np.array([-.14, -.03, .04]), np.array([.866, 0, .5])   # the wrist camera and where it points, hand axes (from the robot's drawing)
CONE, FAR = np.radians(22), .65             # radians, metres: food this near the middle of the wrist picture is in full view (it sees 30 degrees)
SETTLE = 6                                  # ticks in view before a look counts; a look arrives 4 ticks after it is taken
ENOUGH = 3                                  # close looks before a grasp
SLOPE = np.radians(30)                      # fingers this far down, so that the wrist camera looks 60 degrees down
OVER = {'look': (-.05, -.03, .33), 'look_again': (-.09, -.03, .38)}     # metres: hand from the food's middle, height from the table


class Body(Remembering):
    def reset(self, obs, world):
        super().reset(obs, world)
        self.viewed, self.close = 0, False      # ticks the wrist camera has had the food in view; whether the looks kept are close ones

    def in_view(self, hand):
        """Is the believed place of the food well inside the wrist camera's picture?"""
        r = Rotation.from_quat(hand['quat'], scalar_first=True)
        gap = self.food - hand['pos'] - r.apply(EYE)
        far = np.linalg.norm(gap)
        return far < FAR and gap @ r.apply(AXIS) > far * np.cos(CONE)

    def eye(self, obs):
        self.viewed = self.viewed + 1 if self.food is not None and self.in_view(obs['R']) else 0
        if self.viewed >= SETTLE and not self.close:
            self.close = True
            self.sights.clear()                 # a close look outranks everything seen from afar
        elif self.close and self.viewed < SETTLE:
            self.deaf = max(self.deaf, 2)       # and is not mixed with it afterwards
        super().eye(obs)
        if self.deaf > 2:                       # touched: it may have moved, so start over
            self.close = False

    def sense(self, obs):
        return dict(super().sense(obs), sure=self.close and len(self.sights) >= ENOUGH)

    def start(self, name):
        if name in OVER:
            x, y, z = OVER[name]
            down = pose(np.cos(SLOPE) * X - np.sin(SLOPE) * Z, -np.sin(SLOPE) * X - np.cos(SLOPE) * Z)
            self.path, self.running = [('R', np.array([self.food[0] + x, self.food[1] + y, self.table + z]), down, FLAT, .6, 75)], name
            return
        super().start(name)
