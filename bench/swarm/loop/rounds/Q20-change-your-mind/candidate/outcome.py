"""What came of an attempt, in words the next choice can use. Read from the hand, the joints and the eye; it never moves anything.

A miss used to be only a miss. Here it is one of:
  tipped   the body had to save itself
  air      the hand met nothing where the thing should be
  early    it met something well before the thing should start: an edge, a bar's end, another front
  slipped  it met the thing and came back alone
  wrong    something came along, and the task is still not done: that was another thing
  short    the right kind of push or pull that ended before the task was done
"""
from __future__ import annotations

import math

CAME = 0.06         # m a handle must stand out from where it was to count as moved
PULL = -0.15        # m toward us a step must ask for to be a pull


class Ledger:
    def __init__(self, eye=lambda: None):
        self.eye, self.past, self.now = eye, [], None

    def reset(self):
        self.past, self.now = [], None

    def begin(self, skill, frame, tick):
        self.now = {"id": skill["id"], "at": [round(v, 3) for v in (frame.x, frame.y, frame.z)], "tick": tick, "drag": [], "path": None, "work": 0.0}
        self.frame = frame
        self.before = self._handles()

    def _handles(self):
        eye = self.eye()
        return [dict(t) for t in eye.find(("drawer", "door", "faucet"), votes=2.0)] if eye else []

    def tick(self, servo):
        """Once per tick of the reach: how the hand fares while it is meant to take something along."""
        n, s = self.now, getattr(servo, "seg", None)
        if n is None or not s or servo.done:
            return
        d = s.get("by") or (0, 0, 0)
        pulling, pushing = d[1] <= PULL, bool(s.get("along"))
        if not (pulling or pushing):
            return
        axis = 1 if pulling else 0
        if n["path"] is None or n["path"][0] != servo.i:
            n["path"] = [servo.i, servo.meas[axis], servo.meas[axis]]
            n["drag"].append([servo.i, 0.0, 0.0, 0])        # step, sum and peak of the load along the way, ticks
        n["path"][2] = servo.meas[axis]
        load, g = servo.force[axis] * (1 if d[axis] < 0 else -1), n["drag"][-1]
        g[1] += load
        g[2] = max(g[2], load)
        g[3] += 1
        n.setdefault("went", {})[servo.i] = round(servo.meas[axis] - n["path"][1], 3)

    def judge(self, result, servo, toppled, tick):
        """The attempt is over and was a miss: what the hand knows at once."""
        n, self.now = self.now, None
        if n is None:
            return None
        log = [e for e in servo.log if e]
        words = [e[0] for e in log]
        n.update(end=tick, went=n.get("went", {}), load=[[i, round(s / max(1, c), 1), round(p, 1)] for i, s, p, c in n["drag"]],
                 touch=next((e[2] for e in log if e[0] == "touch"), None), words=[w for w in words if isinstance(w, str)], empty=bool(servo.empty), log=log[-6:])
        for k in ("drag", "path", "work"):
            n.pop(k)
        n["word"] = "tipped" if toppled else "early" if "lip" in words else "air" if "missed" in words and "touch" not in words else "met"
        self.past.append(n)
        return n

    def look_back(self):
        """Later, when the hand is home and the eye has looked again: what stands elsewhere than before? Adds `came` to the last entry."""
        n = self.past[-1] if self.past else None
        if n is None or "came" in n:
            return n
        f, out = self.frame, []
        for t in self._handles():
            x, y, z = f.into((t["x"], t["y"], t["z"]))
            if abs(x) < 0.9 and abs(z) < 0.35 and y < 0.1:
                out.append([t["cls"], round(x, 3), round(y, 3), round(z, 3), t["votes"], t["doubt"], t["age"]])
        n["came"] = sorted(out, key=lambda t: t[2])[:6]
        n["was"] = sorted(([t["cls"], *[round(v, 3) for v in f.into((t["x"], t["y"], t["z"]))]] for t in self.before if math.dist((t["x"], t["y"], t["z"]), (f.x, f.y, f.z)) < 0.9), key=lambda t: t[2])[:6]
        return n
