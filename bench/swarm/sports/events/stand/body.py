"""h1-stand. One learned skill; each bet says the body is still upright and in place a second from now."""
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
        near = abs(e.qpos[0, 0]) < 0.3 and abs(e.qpos[0, 1]) < 0.3
        return {"steady": bool(e.headz[0] > 1.5 and e.upright[0] > 0.85 and near), "second": int(e.t[0] // 50)}

    def propose(self, s):
        return {"stand": {"act": "stand", "within": 51, "until": {"second": s["second"] + 1},
                          "expect": {"steady": True, "second": s["second"] + 1}}}

    def act(self, command):
        return self.net.act()

    def after(self):
        self.net.after()
