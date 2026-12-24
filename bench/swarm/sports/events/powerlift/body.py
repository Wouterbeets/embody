"""h1hand-powerlift. No lift yet: the standing skill of events/stand, and a bet that the bar leaves the floor, which it loses."""
import importlib.util
from pathlib import Path

from skill import Net

STAND = Path(__file__).parents[1] / "stand"
spec = importlib.util.spec_from_file_location("stand_event", STAND / "event.py")
stand = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stand)


class Skills:
    def __init__(self, model, data):
        self.net = Net(stand.Body, STAND / "policy.npz", model, data)
        self.ev, self.data, self.bar = self.net.ev, data, model.body("dumbbell").id

    def facts(self):
        e = self.ev
        return {"up": bool(e.headz[0] > 1.5 and e.upright[0] > 0.85), "second": int(e.t[0] // 50),
                "bar": round(float(self.data.xpos[self.bar, 2]), 2), "lifted": bool(self.data.xpos[self.bar, 2] > 0.5)}

    def propose(self, s):
        return {"lift": {"act": "stand", "within": 250, "want": 1, "expect": {"lifted": True}},
                "stand": {"act": "stand", "within": 51, "want": 0.6, "until": {"second": s["second"] + 1},
                          "expect": {"up": True, "second": s["second"] + 1}}}

    def act(self, command):
        return self.net.act()

    def after(self):
        self.net.after()
