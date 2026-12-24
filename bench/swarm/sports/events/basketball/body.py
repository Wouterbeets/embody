"""h1-basketball: catch, carry, shoot. Three learned skills on one body; each bet says what the ball does next."""
from pathlib import Path

import numpy as np

import event
import stages
from event import HOOP, miss
from ppo import Policy

HERE = Path(__file__).parent
SHOOT_AT = 400          # tick at which holding on near the hoop stops paying; a shot takes about 40 ticks


class Skills:
    def __init__(self, model, data):
        make = lambda cls, **kw: type(cls.__name__, (cls,), kw)(model=model, datas=[data], train=False)
        self.body = {"catch": make(event.Body, CADENCE=0), "carry": make(stages.CarryBody), "shoot": make(stages.ShootBody)}
        self.pi = {k: Policy(HERE / f"{k}.npz") for k in self.body if (HERE / f"{k}.npz").exists()}
        for b in self.body.values():
            b.begin(0); b.read(0)
            b.side[0] = data.qpos[-6] < 0
        self.now, self.t, self.quiet, self.best = "catch", 0, 0, 9.0
        self.mark = 0

    def facts(self):
        e = self.body["catch"]
        close = np.linalg.norm(e.rel[0, :2]) < 0.6 and e.rel[0, 2] > -0.2
        self.quiet = self.quiet + 1 if close and np.linalg.norm(e.relv[0]) < 0.8 else 0
        gap, ok, apex = miss(e.bp[0], e.bv[0])
        flying = e.touched[0] and e.free[0] >= 3 and not e.hit_hoop[0]
        if self.now == "shoot" and flying and ok and apex > HOOP[2] + 0.1:
            self.best = min(self.best, float(gap))
        dist = float(np.hypot(HOOP[0] - e.qpos[0, 0], e.qpos[0, 1]))
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.7),
                "ball": "held" if self.quiet >= 5 else "loose" if e.touched[0] else "coming",
                "metre": int(np.ceil(dist)), "near": dist < stages.CarryBody.SPOT + 0.2, "late": self.t >= SHOOT_AT,
                "aimed": self.best < 0.05, "dist": round(dist, 2), "gap": round(self.best, 3), "touched": bool(e.touched[0])}

    def propose(self, s):
        if s["ball"] == "coming" or (self.now == "catch" and s["ball"] == "loose"):
            return {"catch": {"act": "catch", "within": 60, "expect": {"ball": "held", "up": True}}}
        if self.now == "shoot":
            return {"shoot": {"act": "shoot", "within": 60, "expect": {"aimed": True}}}
        if not s["near"]:
            return {"carry": {"act": "carry", "within": 120, "expect": {"metre": s["metre"] - 1, "ball": "held"}}}
        if not s["late"]:
            return {"wait": {"act": "carry", "within": SHOOT_AT, "expect": {"late": True, "ball": "held", "up": True}}}
        return {"shoot": {"act": "shoot", "within": 60, "expect": {"aimed": True}}}

    def act(self, command):
        new = command or self.now
        if new not in self.pi:
            new = "catch"
        if new != self.now:
            a, b = self.body[self.now], self.body[new]
            b.last[:], b.prev[:], b.t[:], b.phase[:] = a.last, a.last, 0, 0
            self.now = new
        b = self.body[self.now]
        q = b.ctrl(self.pi[self.now](b.obs()))[0]
        out = b.rest.copy()
        out[b.act_id] = q
        return out

    def after(self):
        self.t += 1
        for b in self.body.values():
            b.read(0)
            b.t += 1
