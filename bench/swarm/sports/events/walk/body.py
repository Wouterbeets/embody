"""h1-walk. One learned skill; each bet says the next metre goes by in time and upright."""
from pathlib import Path

from event import Body
from skill import Net

HERE = Path(__file__).parent


class Skills:
    def __init__(self, model, data):
        self.net = Net(Body, HERE / "policy.npz", model, data)
        self.ev = self.net.ev

    def facts(self):
        e = self.ev
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.7), "metre": int(e.qpos[0, 0] // 1),
                "speed": round(float(e.com_v[0, 0]), 2)}

    def propose(self, s):
        return {"walk": {"act": "walk", "within": 75, "expect": {"metre": s["metre"] + 1, "up": True}}}

    def act(self, command):
        return self.net.act()

    def after(self):
        self.net.after()
