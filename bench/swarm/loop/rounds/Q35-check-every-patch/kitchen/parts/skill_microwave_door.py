"""Kitchen skill OpenMicrowave.

Purpose    Pull the microwave door open by its handle and push it wide, about a hinge on its left.
Inputs     Anchor: tracks of class "mw_handle" from ctx.eye with "mw_start" and "mw_stop" within 0.35 m where those are seen; or the buttons alone,
           through `_stand_in`. Chosen in `task_sight.py`; else the prior in ANCHOR (m).
           Motions: skills.json, "OpenMicrowave" (mw_open, mw_far; mw_in after a miss of those; mw_finish after a miss of mw_in).
Outputs    `_stand_in(ux, uy, yaw)`: (Frame where the closed handle is, doubt in m) from the buttons, or None for a task without STANDIN or when
           no button is seen. `task_sight.py` takes it when it is less in doubt than the handle, or the handle is more than SWUNG away or turned.
Motion     Right hand: claw around the bar, probe, clamp, arc -40 degrees about the hinge, let go, reach behind the door edge, push on; then the
           left hand pushes the door wide. mw_in starts at the door edge, mw_finish with the left hand from inside.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`). The anchor of the first touch is kept (HINGED, `self.fixed`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`; and fingers that closed on nothing, judged halfway through the arc (`again`, `hand_steps.py`).
           An empty grip moves the anchor by `again` (m) for the next try, BESIDE times at most (`task_verdict.py`).
Relied on  `task_sight.py` calls `_stand_in` for every task.
Numbers    STANDIN: classes, handle minus buttons (right, in, up; m), extra doubt (m). SWUNG (m). In skills.json `arc` (hinge x, y; m), `deg`,
           `turn` (share of the angle the hand turns), `again` (m), `f_max` (N), `slack` (m), `t` (s).
"""
from __future__ import annotations

import math

from robot_core import Frame

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "OpenMicrowave": ("mw_handle", (("mw_start", 0.35), ("mw_stop", 0.35)), (0.21, 0.17, 1.614)),
}

STANDIN = {"OpenMicrowave": (("mw_start", "mw_stop"), (-0.10, -0.03, 0.13), 0.03)}     # an ajar door took the handle along: its closed place from the buttons, +-3 cm
SWUNG = 0.15                # a handle this far (m) from where its buttons put it has swung with its door


class MicrowaveDoor:
    """Share of TaskRung that only the microwave door uses."""

    def _stand_in(self, ux, uy, yaw):
        """The anchor from parts of the fixture that never move, for when the anchor itself is not where it belongs, or is only vaguely seen."""
        classes, (dx, dy, dz), more = STANDIN.get(self.name, ((), (0, 0, 0), 0))
        parts = []
        for cls in classes:
            near = [t for t in self.ctx.eye.find(cls, votes=3.0) if abs((t["y"] - self.spawn[1]) * ux - (t["x"] - self.spawn[0]) * uy) < 0.9
                    and 0.1 < (t["x"] - self.spawn[0]) * ux + (t["y"] - self.spawn[1]) * uy < 1.6]
            parts += [min(near, key=lambda t: t["doubt"])] if near else []
        if not parts:
            return None
        x, y, z = (sum(t[k] for t in parts) / len(parts) for k in "xyz")
        a = self._facing({k: sum(t[k] / t["doubt"] ** 2 for t in parts) / sum(1 / t["doubt"] ** 2 for t in parts) for k in ("nx", "ny")}, yaw)
        f = Frame.facing(x, y, z + dz, math.cos(a), math.sin(a))
        ox, oy = f.turn_out(dx, dy)
        return Frame(f.x + ox, f.y + oy, f.z, f.yaw), max(t["doubt"] for t in parts) + more
