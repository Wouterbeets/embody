"""h1-basketball: catch, carry, shoot. Three learned skills on one body; each bet says what the ball does next."""
import os
from pathlib import Path

import mujoco
import numpy as np

import event
import stages
from event import HOOP, miss
from ppo import Policy

HERE = Path(__file__).parent
SHOOT_AT = 425          # holding on near the hoop pays about 0.8 a tick; a shot takes about 55 ticks, the episode ends at 500
LAST = 442              # shoot by now, whatever the rehearsal says
REHEARSE = int(os.environ.get("REHEARSE", 48))      # throws tried in the body's own copy of the simulator, 0 for none


class Skills:
    def __init__(self, model, data):
        make = lambda cls, **kw: type(cls.__name__, (cls,), kw)(model=model, datas=[data], train=False)
        self.body = {"catch": make(event.Body, CADENCE=0), "carry": make(stages.CarryBody), "shoot": make(stages.ShootBody)}
        self.pi = {k: Policy(HERE / f"{k}.npz") for k in self.body if (HERE / f"{k}.npz").exists()}
        for b in self.body.values():
            b.begin(0); b.read(0)
            b.side[0] = data.qpos[-6] < 0
        self.now, self.t, self.quiet, self.best = "catch", 0, 0, 9.0
        self.offset, self.sure, self.tried = np.zeros(20), False, 0
        self.head = mujoco.MjData(model)
        self.mind = type("ShootBody", (stages.ShootBody,), {})(model=model, datas=[self.head], train=False)
        self.rng = np.random.default_rng(0)

    def rehearse(self):
        """Throw in the head: same start, a random constant offset on the policy's output, until one goes in."""
        e, now = self.mind, self.body[self.now]
        d = self.body["catch"].d[0]
        self.sure = False
        for k in range(REHEARSE):
            offset = np.zeros(20) if k == 0 else np.r_[self.rng.normal(0, 0.12, 19), 0]
            mujoco.mj_resetData(e.m, self.head)
            self.head.qpos[:], self.head.qvel[:], self.head.qacc_warmstart[:] = d.qpos, d.qvel, d.qacc_warmstart
            mujoco.mj_forward(e.m, self.head)
            e.begin(0); e.read(0)
            e.side[0], e.last[:], e.prev[:], e.t[:], e.phase[:] = self.body["shoot"].side[0], now.last, now.last, 0, 0
            self.tried += 1
            flown = False
            for _ in range(75):
                e.step(self.pi["shoot"](e.obs()) + offset)
                if np.linalg.norm(e.bp[0] - HOOP) < 0.045:
                    self.offset, self.sure = offset, True
                    return
                if e.t[0] < 25 and e.free[0] == 3 and not flown:
                    flown = True
                    gap, ok, apex = miss(e.bp[0], e.bv[0])
                    if not ok or gap > 0.12:
                        break
                if e.bp[0, 2] < 1.0 or (e.t[0] >= 25 and not flown):
                    break

    def facts(self):
        e = self.body["catch"]
        close = np.linalg.norm(e.rel[0, :2]) < 0.6 and e.rel[0, 2] > -0.2
        self.quiet = self.quiet + 1 if close and np.linalg.norm(e.relv[0]) < 0.8 else 0
        gap, ok, apex = miss(e.bp[0], e.bv[0])
        flying = e.touched[0] and e.free[0] >= 3 and not e.hit_hoop[0]
        if self.now == "shoot" and flying and ok and apex > HOOP[2] + 0.1:
            self.best = min(self.best, float(gap))
        dist = float(np.hypot(HOOP[0] - e.qpos[0, 0], e.qpos[0, 1]))
        if REHEARSE and self.now == "carry" and self.t >= SHOOT_AT and (self.t - SHOOT_AT) % 3 == 0 and dist < 1.7:
            self.rehearse()
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.7),
                "ball": "held" if self.quiet >= 5 else "loose" if e.touched[0] else "coming",
                "metre": int(np.ceil(dist)), "near": dist < 1.7, "late": self.t >= SHOOT_AT,
                "sure": self.sure, "tried": self.tried,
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
        if REHEARSE and not s["sure"] and self.t < LAST:
            return {"settle": {"act": "carry", "within": 3, "expect": {"sure": True}}}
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
        q = b.ctrl(self.pi[self.now](b.obs()) + (self.offset if self.now == "shoot" else 0))[0]
        out = b.rest.copy()
        out[b.act_id] = q
        return out

    def after(self):
        self.t += 1
        for b in self.body.values():
            b.read(0)
            b.t += 1
