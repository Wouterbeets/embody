"""What the eye tells the others: the published tracks, and the questions about them.

Contract
  Inputs   self.tracks, taps, things, glimpses, as `eye_sightings.py` leaves them.
  Outputs  view(tick): the list for derived.tracks; the parts of one microwave share their depth, voted parts take the vote's place.
           find(cls, near, votes, doubt): tracks of one or several classes, nearest or most trusted first.
           leaves(frame, half): {'l', 'r'} -> 'shut', 'open' or None, for the two doors of a cabinet pair.
           things_moved, doors_moved, forget: drop what a hand has made out of date.
  When     view once per finished frame; the rest whenever a rung asks.
  Failure  find: an empty list. leaves: None where too few views had the place in sight.
  Used by  `task_sight.py`, `task_verdict.py`, `skill_*.py`, `pickplace_find.py`.
  Numbers  VIEWS, BARE (views), ON_IT (px), PROUD (m each part stands out); in view 0.30 and 0.15 m for parts of one microwave, 0.35 m for rivals of a vote.
"""
import math

from eye_camera import H, W
from eye_tap import Tap


class Answers:
    """Share of Eye: the published tracks and the questions others ask."""
    VIEWS, BARE, ON_IT = 8, 5, 10.0     # latest views of a closed handle's place that count, how many in a row without it mean its door is open, px a sighting may be off
    PROUD = {"mw_handle": 0.027, "mw_start": 0.0, "mw_stop": 0.0}      # how far each stands out of a microwave's front (m)

    def view(self, tick):
        """Published tracks. Handle and buttons of one microwave share a flat front, so they pool what they know of its depth;
        their depth errors have different signs. The doubt stays each track's own: pooling must not end the looking early."""
        out = [t.dump(tick) for t in self.tracks if t.votes >= 1.0]
        seen = [(t, t["x"], t["y"], t["z"], self.PROUD[t["cls"]]) for t in out if t["cls"] in self.PROUD and t["votes"] >= 3.0]
        for a, x, y, z, proud in seen:
            nx, ny, sw, s = a["nx"], a["ny"], 0.0, 0.0
            for b, bx, by, bz, other in seen:
                side = (by - y) * nx - (bx - x) * ny
                off = (bx - x) * nx + (by - y) * ny + proud - other      # where b says a should be, along a's normal
                if abs(side) < 0.30 and abs(bz - z) < 0.30 and abs(off) < 0.15:
                    w = 1.0 / b["doubt"] ** 2
                    sw, s = sw + w, s + w * off
            a["x"], a["y"] = round(x + nx * s / sw, 4), round(y + ny * s / sw, 4)
        told = []                   # one badly ranged sighting founds a second vote on the same thing: the one with more rays speaks for both
        for tap in sorted(self.taps, key=lambda t: -len(t.rays)):
            if any(cls == tap.cls and math.dist(tap.at[:2], q[:2]) < Tap.NEAR for cls, q in told):
                continue
            p = tap.answer()
            if tap.cls == "coffee" and not tap.sure():      # its track may be a point between two buttons, however sure it looks
                for t in out:
                    if t["cls"] == tap.cls and math.dist((t["x"], t["y"]), tap.at[:2]) < Tap.NEAR:
                        t["doubt"] = max(t["doubt"], Tap.VAGUE)
            if p is None:
                continue
            told.append((tap.cls, p))
            rivals = [t for t in out if t["cls"] == tap.cls and math.dist((t["x"], t["y"]), p[:2]) < 0.35]
            if rivals:                              # the tracks say how sure the looking was, the vote says where
                t = max(rivals, key=lambda t: t["votes"])
                t["x"], t["y"], t["z"] = (round(v, 4) for v in p)
                out = [o for o in out if o is t or o not in rivals]
        return out + self.things.dump(tick)

    def find(self, cls, near=None, votes=1.0, doubt=None):
        """Tracks (the plain dicts of derived["tracks"]) of one class or several, nearest or else most trusted first."""
        kinds = (cls,) if isinstance(cls, str) else cls
        L = [t for t in self.out if t["cls"] in kinds and t["votes"] >= votes and (doubt is None or t["doubt"] <= doubt)]
        return sorted(L, key=(lambda t: math.dist((t["x"], t["y"], t["z"])[:len(near)], near)) if near else (lambda t: -t["votes"]))

    def leaves(self, frame, half):
        """Which doors of a pair stand open: ('l', 'r') -> 'shut' | 'open' | None (not enough seen). `frame` sits between the two closed handles,
        each `half` m from it. The net shows a closed handle in nearly every picture that has its place in view (longest gap 3 frames in 8
        recordings), so a place that stayed bare through the last few views has lost its handle to an opening door."""
        spots, seen = {k: frame.out((x, 0.0, 0.0)) for k, x in (("l", -half), ("r", half))}, {"l": [], "r": []}
        for cam, dots, own in reversed(self.glimpses):
            at = {k: cam.project(p) for k, p in spots.items()}
            for k, s in at.items():
                if len(seen[k]) < self.VIEWS and s and 20 < s[0] < W - 20 and 4 < s[1] < H - 20 and s[2] < 1.8 and not self.hides(s[0], s[1], own):
                    o = at["r" if k == "l" else "l"]            # a dot belongs to the nearer of the two places
                    seen[k].append(any(math.dist(d, s[:2]) < self.ON_IT and not (o and math.dist(d, o[:2]) < math.dist(d, s[:2])) for d in dots))
        return {k: "shut" if sum(v) >= 2 else "open" if len(v) >= self.BARE and not any(v[:self.BARE]) else None for k, v in seen.items()}

    def things_moved(self):
        """A hand has swept the worktop: where loose objects stood before says nothing now."""
        self.things.forget()
        self.out = [t for t in self.out if t["cls"] != "object"]

    def doors_moved(self, near, reach=0.3):
        """A hand has been at the doors within `reach` m of `near`: what was seen of their handles is out of date."""
        self.glimpses.clear()
        self.tracks = [t for t in self.tracks if t.cls != "door" or math.dist(t.pos, near) > reach]
        self.out = [t for t in self.out if t["cls"] != "door" or math.dist((t["x"], t["y"], t["z"]), near) > reach]

    def forget(self, id):
        """a sighting the hand has disproved: the track goes, and so do the votes that placed it"""
        for t in (t for t in self.out if t["id"] == id):
            self.taps = [p for p in self.taps if p.cls != t["cls"] or math.dist(p.at[:2], (t["x"], t["y"])) > Tap.NEAR]
        self.things.forget(id)
        self.tracks = [t for t in self.tracks if t.id != id]
        self.out = [t for t in self.out if t["id"] != id]
