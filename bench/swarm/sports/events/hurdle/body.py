"""h1-hurdle. One learned skill, `hurdle`, that knows where the bars are. Each bet says the next bar is behind it
in time, with the robot still up; after the tenth bar the bets are five-metre splits.
"""
from pathlib import Path

from event import BARS, GAP, Body
from skill import Net

HERE = Path(__file__).parent


class Skills:
    def __init__(self, model, data):
        self.hurdle = Net(Body, HERE / "policy.npz", model, data)
        self.ev = self.hurdle.ev
        self.cleared = self.hit = 0
        self.dirty = False
        self.look()

    def look(self):
        """Count a bar once pelvis and both feet are past it; a bar that was touched on the way is also a hit."""
        e = self.ev
        self.dirty |= bool(e.touch[0])
        rear = min(e.qpos[0, 0], *e.feet[0, :, 0])
        while self.cleared < BARS and rear > GAP * (self.cleared + 1) + 0.1 and e.headz[0] > 1.1:
            self.cleared += 1
            self.hit += self.dirty
            self.dirty = False

    def facts(self):
        e, x = self.ev, self.ev.qpos[0, 0]
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.6), "bars": self.cleared, "touched": self.hit,
                "split": int(max(x - GAP * BARS, 0) // 5), "x": round(float(x), 2), "y": round(float(e.qpos[0, 1]), 2),
                "speed": round(float(e.com_v[0, 0]), 2)}

    def propose(self, s):
        if s["bars"] < BARS:
            name, late = ("bar", 100) if s["bars"] else ("first bar", 150)
            return {name: {"act": "hurdle", "within": late, "want": 1, "expect": {"bars": s["bars"] + 1, "up": True}}}
        return {"flat": {"act": "hurdle", "within": 75, "want": 1, "expect": {"split": s["split"] + 1, "up": True}}}

    def act(self, command):
        return self.hurdle.act()

    def after(self):
        self.hurdle.after()
        self.look()
