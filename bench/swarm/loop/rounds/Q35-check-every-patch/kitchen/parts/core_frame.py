"""The fixture frame: the coordinates that skills are written in.

Contract
  Inputs   Frame(x, y, z, yaw): the anchor in world (m, rad); or Frame.facing(x, y, z, fx, fy) with the direction one looks in when facing the fixture.
  Outputs  into(p): world to fixture; out(p): fixture to world; turn_in, turn_out: directions only; pose_out(stance): a stance (x, y, yaw) as a world pose.
           +y goes into the fixture, +x to the right when facing it, +z up; stance yaw 0 is square to the fixture.
  Failure  none. A Frame is immutable.
  Used by  task_*.py, skill_*.py, pickplace_*.py, hand_*.py, `manip.py`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from core_math import wrap


@dataclass(frozen=True)
class Frame:
    """Fixture frame: +y into the fixture, +x to the right when facing it, +z up."""
    x: float
    y: float
    z: float
    yaw: float

    @classmethod
    def facing(cls, x, y, z, fx, fy):
        return cls(x, y, z, wrap(math.atan2(fy, fx) - math.pi / 2))

    def turn_in(self, vx, vy):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return c * vx + s * vy, c * vy - s * vx

    def turn_out(self, vx, vy):
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        return c * vx - s * vy, s * vx + c * vy

    def into(self, p):
        x, y = self.turn_in(p[0] - self.x, p[1] - self.y)
        return x, y, p[2] - self.z

    def out(self, p):
        x, y = self.turn_out(p[0], p[1])
        return x + self.x, y + self.y, p[2] + self.z

    def pose_out(self, stance):
        """Stance (x, y, yaw), yaw 0 meaning square to the fixture, as a world pose."""
        x, y = self.turn_out(stance[0], stance[1])
        return x + self.x, y + self.y, wrap(self.yaw + math.pi / 2 + stance[2])
