"""h1strong-highbar_hard. One learned skill; the bets say each swing goes higher, then that the handstand lasts."""
from pathlib import Path

import numpy as np

import bar
from event import FIST, SIGN, TIGHT, Body
from ppo import Policy

HERE = Path(__file__).parent


class Skills:
    def __init__(self, model, data):
        self.ev = Body(model=model, datas=[data], train=False)
        self.pi = Policy(HERE / "policy.npz")
        self.ev.begin(0); self.ev.read(0)
        self.high = self.held = self.up_for = 0

    def facts(self):
        e, d = self.ev, self.ev.d[0]
        grip = [float(np.hypot(*(d.xpos[b, [0, 2]] - bar.BAR[[0, 2]]))) for b in e.palms]
        lean = float(np.degrees(np.arctan2(e.p[0, 0], e.p[0, 2])))           # pelvis seen from the bar: 0 is straight above
        return {"grip": bool(max(grip) < 0.14), "above": bool(e.com[0] > 3.4 and e.zz[0] < -0.9),
                "high": self.high, "held": self.held, "lean": round(lean, 1),
                "spin": round(float(e.w[0]), 2), "feet": round(float(e.feet[0]), 2)}

    def propose(self, s):
        if s["above"]:
            return {"hold": {"act": "swing", "within": 60, "want": 1, "expect": {"held": s["held"] + 1, "grip": True}}}
        return {"pump": {"act": "swing", "within": 150, "want": 1, "expect": {"high": s["high"] + 1, "grip": True}},
                "top": {"act": "swing", "within": 150, "want": 0.9, "expect": {"above": True, "grip": True}}}

    def act(self, command):
        q = self.ev.ctrl(self.pi(self.ev.obs()))[0]
        out = self.ev.rest.copy()
        if self.ev.t[0] >= 100:
            out[out == FIST] = TIGHT
        out[self.ev.act_id] = q * SIGN
        return out

    def camera(self, cam):
        cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = (0.31, 0, 2.95), 6.6, 115, -3

    def after(self):
        e = self.ev
        e.read(0); e.t += 1
        angle = np.degrees(np.arctan2(abs(e.p[0, 0]), -e.p[0, 2]))           # 0 hanging, 180 above the bar
        self.high = max(self.high, int(angle // 30))
        self.up_for = self.up_for + 1 if e.com[0] > 3.4 and e.zz[0] < -0.9 else 0
        self.held += self.up_for > 0 and self.up_for % 50 == 0
