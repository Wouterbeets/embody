"""Kitchen skills OpenDrawer and CloseDrawer.

Purpose    Open a drawer (hook or pinch its handle and pull), or push an open one shut.
Inputs     Anchor: tracks of class "drawer" from ctx.eye, chosen in `task_sight.py`; else the prior in ANCHOR (m).
           Motions: skills.json, "OpenDrawer" (drawer_hook, drawer_pinch) and "CloseDrawer" (drawer_push), each with a mirrored copy "_m".
Outputs    `_shut(track, yaw)`: True when this handle stands less than OUT in front of the deepest other handle on its wall.
Motion     drawer_hook: hooked fingers over the handle, a probe into the front, down behind the handle, pull 0.36 m, hold.
           drawer_pinch: open claw around the handle, probe, clamp, pull 0.36 m, hold.   drawer_push: fist on the front, push 0.42 m, back off.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`. Also, drawer_hook: its probe stops more than `lip` (m) early (`hand_probe.py`).
           CloseDrawer: a push that ended in tipping less than BUDGED past the handle puts the drawer on the list `self.shut` (`task_verdict.py`).
Relied on  `task_sight.py` skips shut drawers through `_shut`; `task_approach.py` steps CLEAR back from the spawn to look for an open one.
Numbers    ANCHOR prior (m), OUT, CLEAR, BUDGED (m); in skills.json `stance` (m, m, rad), `h` (pelvis height, m), `to`/`by`/`probe` (m), `f` (N), `t` (s).
"""
from __future__ import annotations

import math

from robot_core import wrap
from task_shared import OVERHEAD

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "OpenDrawer": ("drawer", (), (0.0, -0.04, 0.785)),
    "CloseDrawer": ("drawer", (), (0.0, -0.04, 0.785)),
}

OUT = 0.05                  # an open drawer's handle stands at least this far (m) in front of the other handles on its wall
CLEAR = 0.45                # m to step back from the spawn when turning to look for an open drawer
BUDGED = 0.06               # m past its handle a push must get, or that drawer was shut already


class Drawer:
    """Share of TaskRung that only the drawer tasks use."""

    def _shut(self, t, yaw):
        """Is this drawer's handle level with the deepest other handle on the same wall? Without another one to compare, nobody knows: no."""
        a = self._facing(t, yaw)
        ux, uy = math.cos(a), math.sin(a)
        deeper = [(o["x"] - t["x"]) * ux + (o["y"] - t["y"]) * uy for o in self.ctx.eye.find(("drawer", "door"), votes=3.0)
                  if o["z"] < OVERHEAD and abs(wrap(self._facing(o, yaw) - a)) < 0.1
                  and 0.15 < math.dist((o["x"], o["y"], o["z"]), (t["x"], t["y"], t["z"])) < 1.2]
        return bool(deeper) and max(deeper) < OUT
