"""Kitchen skill OpenCabinet.

Purpose    Open the wall cabinet: one door, or both of a pair, about their own hinges.
Inputs     Anchor: tracks of class "door" from ctx.eye, chosen in `task_sight.py`; else the prior in ANCHOR (m). The spawn, which marks the middle of the
           cabinet when `self.centred`. `eye.leaves` (`eye_answers.py`): which doors of a pair stand open.
           Motions: skills.json, "OpenCabinet" (cab_pair, cab_pair_in, cab_pair_rest, cab_single, cab_corner, cab_one, cab_claw), each with its `hinge`.
Outputs    `hinge(f)`: (doors: 'l', 'r', 'both' or None; hinge side of the door whose handle is at f).
           `_door_edge(f)`: f moved by HANDLE to the free edge of its door; sets `self.door`. The motions are laid out from that edge.
           `_door_skills(pool, trust)`: (skills whose `hinge` fits `self.door`, and that fit what `leaves` saw; one to take at once, or None).
           `_ours()`: True for an anchor before our own spawn that a hand has already held.
Motion     Pull a door by its handle through an arc, let go, reach behind its edge, push it wide; for a pair the other hand then does the other door.
           cab_pair_rest starts at that second part.
Start      When the feet stand at the skill's `stance` before the anchor (`task_act.py`). The anchor of the first touch is kept (HINGED, `self.fixed`).
End        Kept once the task's success flag has held for HOLD ticks (`task_tick.py`).
Failure    The common signs in `task_tick.py`; and, where an arc starts with the fingers in shape "clamp", fingers that closed on nothing (`hand_steps.py`).
Relied on  `task_sight.py` (`_door_edge`, OWN), `task_choice.py` (`_door_skills`), `task_verdict.py` (`_ours`).
Numbers    HANDLE, SINGLE, PAIR, WIDEST, OWN (m). In skills.json `arc` (hinge x, y; m), `deg`, `turn`, `f_max` (N), `f` (N), `grip` (finger stiffness factor), `t` (s).
"""
from __future__ import annotations

from robot_core import Frame

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHOR = {
    "OpenCabinet": ("door", (), (0.0, 0.22, 1.58)),
}

HANDLE = 0.045              # handle to the free edge of its door: the cabinet skills are laid out from that edge
SINGLE, PAIR = 0.12, 0.16   # handle farther than this from the cabinet's middle: a one-door cabinet; two handles closer than this: a pair
WIDEST = 0.32               # a one-door cabinet's handle sits at most this far from its middle
OWN = 0.70                  # m a cabinet's handle may sit beside the spawn's middle line (K2 s49: laid down .55 off, handles at .50 and .59); the next cabinet's were seen at .79


class Cabinet:
    """Share of TaskRung that only the cabinet uses."""

    def hinge(self, f):
        """(which doors there are: 'l' or 'r' for a single one hinged there, 'both', or None when nothing tells; the hinge side of
        the door whose handle sits at `f`). A handle sits opposite its hinge, so in a pair the two meet in the middle."""
        mid = f.into((*self.spawn[:2], f.z))[0] if self.centred else None   # we are laid down before the middle of the cabinet (+ = right of the handle)
        if mid is None or abs(mid) > WIDEST:                # or beside it: no single door is that wide, so ask for the partner
            for t in self.ctx.eye.find("door", votes=3.0) if self.ctx.eye else ():
                x, y, z = f.into((t["x"], t["y"], t["z"]))
                if 0.05 < abs(x) < PAIR and abs(y) < 0.08 and abs(z) < 0.08:
                    return "both", "lr"[x < 0]              # the partner's handle is on the side away from the hinge
        if mid is None:
            return None, None
        side = "lr"[(mid > 0) == (abs(mid) > SINGLE)]
        return (side if abs(mid) > SINGLE else "both"), side

    def _door_edge(self, f):
        """From the handle seen at f to the free edge of its door; notes in self.door which doors there are."""
        self.door, side = self.hinge(f)
        dx, dy = f.turn_out({"l": HANDLE, "r": -HANDLE, None: 0.0}[side], 0.0)
        return Frame(f.x + dx, f.y + dy, f.z, f.yaw)

    def _door_skills(self, pool, trust):
        """-> (the cabinet skills that fit the doors there are, the one to take at once or None)"""
        pool = [s for s in pool if s["hinge"] == self.door] or pool     # a door only opens about its own hinge
        if self.door == "both" and self.ctx.eye and hasattr(self.ctx.eye, "leaves"):        # what the eye saw beats what the last miss suggests
            doors = self.ctx.eye.leaves(self.frame, HANDLE)
            if "open" in doors.values() or set(doors.values()) == {"shut"}:
                # a second step carries on from its first step's door: the one the hand of that side pulls open
                pool = [s for s in pool if ("after" in s) == (doors[s.get("ajar", "r")] == "open")] or pool
                if pool and all("after" in s and self.blocked.get(s["id"], 0) < 2 for s in pool):
                    return pool, max(pool, key=lambda s: s["want"] * trust(s["id"]))
        return pool, None

    def _ours(self):
        """A cabinet anchor a hand has held, before whose middle we were laid down. Its handles have swung away with their doors since,
        so forgetting it makes the eye take the neighbour's."""
        return bool(self.name == "OpenCabinet" and self.fixed and self.held_it and self.centred
                    and abs(self.fixed.into((*self.spawn[:2], self.fixed.z))[0]) <= WIDEST)
