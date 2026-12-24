"""h1-run. One learned skill; each bet says the next five metres go by in time and upright."""
from pathlib import Path

from event import Body
from skill import Net

HERE = Path(__file__).parent


class Skills:
    def __init__(self, model, data):
        self.run = Net(Body, HERE / "policy.npz", model, data)
        self.ev = self.run.ev

    def facts(self):
        e = self.ev
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.7), "mark": int(e.qpos[0, 0] // 5),
                "speed": round(float(e.com_v[0, 0]), 2), "in_lane": bool(abs(e.qpos[0, 1]) < 2)}

    def propose(self, s):
        slow = s["speed"] < 4
        return {"start" if slow else "sprint": {"act": "run", "within": 150 if slow else 60, "want": 1,
                                                 "expect": {"mark": s["mark"] + 1, "up": True}}}

    def act(self, command):
        return self.run.act()

    def after(self):
        self.run.after()
