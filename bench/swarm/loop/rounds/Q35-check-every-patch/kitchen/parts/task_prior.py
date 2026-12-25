"""Where the fixture should be when the eye has not seen it.

Contract
  Inputs   self.spawn (`task_memory.py`); derived.rays, the ring of eight clearances (m); ANCHORS (`task_book.py`).
  Outputs  _prior(state): a Frame at the task's usual place behind the front ahead of the spawn.
           _survey(...): self.front (m from the spawn to the furniture ahead), self.far (m for each way of TURNS), self.turns (order to look in).
  When     On each tick of SEARCH without a sighting. The survey is made once per scene, after SETTLE // 2 quiet ticks.
  Failure  No usable ray (outside NEAREST..FARTHEST): the front is taken to be 0.48 m ahead.
  Used by  `task_approach.py` (_prior, far, turns), `task_sight.py` (front, turns).
  Numbers  0.48 (m); the priors in skill_*.py (m); NEAREST, FARTHEST, TURNS in `task_shared.py`; for the sink sweep `pickplace_find.guess`.
"""
from __future__ import annotations

import math

import pickplace
from robot_core import Frame
from skill_sink import SWEEP
from task_book import ANCHORS
from task_shared import FARTHEST, NEAREST, SETTLE, TURNS


class Prior:
    """Share of TaskRung: the anchor without eyes."""

    def _prior(self, state):
        """Anchor from the spawn pose and the forward ray alone."""
        sx, sy, yaw = self.spawn
        ux, uy = math.cos(yaw), math.sin(yaw)
        d, x, y = state["derived"], *state["body"]["pelvis_pos"][:2]
        if self.front is None and self.quiet > SETTLE // 2:     # once: a goal that follows a live ray never settles
            self._survey(d["rays"], x - sx, y - sy, yaw)
        front = self.front if self.front and NEAREST < self.front < FARTHEST else 0.48
        ax, ay, az = ANCHORS[self.name][2]
        if self.name == SWEEP:
            (ax, ay), self.scene = pickplace.guess(front, self.tried)
        f = Frame.facing(sx + front * ux, sy + front * uy, az, ux, uy)
        px, py, _ = f.out((ax, ay, 0.0))
        return Frame.facing(px, py, az, ux, uy)

    def _survey(self, rays, dx, dy, yaw):
        """Furniture around the spawn from one look at the ring. Where it is in reach is where a fixture can be: face that first."""
        far = {}
        for t in TURNS:
            ux, uy = math.cos(yaw + t), math.sin(yaw + t)
            clear = rays[round((yaw + t) / (math.pi / 4)) % 8] if len(rays) == 8 else 9.0     # straight: a slanted ray hits the side counters
            far[t] = clear + dx * ux + dy * uy
        self.front, self.far = far[0.0], far
        self.turns = (0.0, *sorted(TURNS[1:], key=lambda t: far[t] if NEAREST < far[t] < FARTHEST else 9.0))
