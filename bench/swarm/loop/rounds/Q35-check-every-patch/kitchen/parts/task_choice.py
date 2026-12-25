"""Which skill of the task to walk to.

Contract
  Inputs   self.pool[task] (`task_book.py`); trust of each skill from ctx.loop (`bet_loop.py`); self.scene, door, last, blocked.
  Outputs  _choose(): one skill dict. It stays the same while self.choice stands (and still fits the scene of a sink sweep).
  When     On every tick of APPROACH, and after a blocked walk (`task_approach.py`).
  Rules    Sink sweep: the hand on the object's side, `dip` and `drag` as the scene says. Cabinet: `skill_cabinet._door_skills`. `corner` skills when the
           straight ones were blocked. `after` skills when one of those named there was the last miss, or all of them were blocked.
           Among the rest the highest want * trust * 0.5 ** (blocked + 2 if it was the last miss).
  Failure  none: a filter that would leave nothing is skipped.
  Used by  `task_approach.py`.
  Numbers  `want` (0..1), `after`, `corner`, `hinge` in skills.json; the factor 0.5 and the 2 in the last line.
"""
from __future__ import annotations

import pickplace


class Choice:
    """Share of TaskRung: which skill to walk to."""

    def _choose(self):
        """The strategy worth walking to. Hysteresis comes from keeping the current choice until it fails."""
        if self.choice is not None and (not self.scene or self.choice["side"] == pickplace.hand(self.scene) and all((k in self.choice) == (k in self.scene) for k in ("dip", "drag"))):
            return self.choice
        trust, pool = self.ctx.loop.trust, self.pool[self.name]
        if self.scene:                                      # the hand pushes toward the sink
            pool = [s for s in pool if s["side"] == pickplace.hand(self.scene) and all((k in s) == (k in self.scene) for k in ("dip", "drag"))] \
                or [s for s in pool if s["side"] == pickplace.hand(self.scene) and "dip" not in s and "drag" not in s] or pool
        if self.name == "OpenCabinet":
            pool, now = self._door_skills(pool, trust)
            if now:
                return now
        # a cabinet in a corner leaves no room straight before a handle on its corner side: a stance toward the hinge ("corner") is only
        # for when every straight one was blocked, and only when the door tells which way that is; blocked too, the two take turns
        plain = [s for s in pool if not s.get("corner")]
        corner = [s for s in pool if s.get("corner") and s["hinge"] == self.door]
        stuck = lambda some: min((self.blocked.get(s["id"], 0) for s in some), default=0)
        pool = corner if corner and (not plain or stuck(plain) > 0 and stuck(corner) <= stuck(plain)) else plain
        # a second step ("after": ids) follows the miss of a first step, or takes over when none of them can be walked to
        # (an oven door hanging open where they stand); it is never tried cold, whatever its trust says
        pool = [s for s in pool if "after" in s and (self.last in s["after"] or all(map(self.blocked.get, s["after"]))) and self.blocked.get(s["id"], 0) < 2] \
            or [s for s in pool if "after" not in s] or pool
        # the motion that just missed here would meet the same thing in the same place: any other one goes first
        return max(pool, key=lambda s: s["want"] * trust(s["id"]) * 0.5 ** (self.blocked.get(s["id"], 0) + 2 * (s["id"] == self.last)))
