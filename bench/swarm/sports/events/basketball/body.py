"""h1-basketball: catch, carry, shoot. Three learned skills on one body; each bet says what the ball does next."""
import copy
import os
from pathlib import Path

import mujoco
import numpy as np

import event
import stages
from event import HOOP, miss
from ppo import Policy
from pick import Pick
from steer import AT, Steer

HERE = Path(__file__).parent
SHOOT_AT = 425          # holding on near the hoop pays about 0.8 a tick; a shot takes about 55 ticks, the episode ends at 500
LAST = 443              # shoot by now, whatever the rehearsal says
PICK_AT = int(os.environ.get("PICK_AT", 300))         # from here on, throw at the first moment that is good enough
REPEATS = 5             # how many disturbed repeats must also go in
REHEARSE = int(os.environ.get("REHEARSE", 0))      # throws tried in the body's own copy of the simulator, 0 for none


class Skills:
    def __init__(self, model, data):
        make = lambda cls, **kw: type(cls.__name__, (cls,), kw)(model=model, datas=[data], train=False)
        self.body = {"catch": make(event.Body, CADENCE=0), "carry": make(stages.CarryBody), "shoot": make(stages.ShootBody),
                     "land": make(stages.LandBody)}
        kit = HERE / "h1hand" if model.nu > 19 else HERE         # the body with hands has its own weights, same code
        self.pi = {k: Policy(kit / f"{k}.npz") for k in self.body if (kit / f"{k}.npz").exists()}
        self.steer = Steer(kit / "steer.npz") if not REHEARSE and (kit / "steer.npz").exists() else None
        self.pick = Pick(kit / "pick.npz") if self.steer and (kit / "pick.npz").exists() else None
        self.shoot_at, self.chance = PICK_AT if self.pick else SHOOT_AT, 0.0
        self.since = 0                                           # ticks since the ball left the arms
        self.settle = 60 if model.nu > 19 else 0                 # with hands, the carry only knows balls held this long
        for b in self.body.values():
            b.begin(0); b.read(0)
            b.side[0] = data.qpos[-6] < 0
        self.now, self.t, self.quiet, self.best = "catch", 0, 0, 9.0
        self.offset, self.sure, self.tried = np.zeros(20), False, 0
        self.mind = type("ShootBody", (stages.ShootBody,), {})(model=model, datas=[mujoco.MjData(model)], train=False)
        self.rng = np.random.default_rng(0)

    def rehearse(self):
        """Throw in the head: same start, a random constant offset on the policy's output, until one goes in and still
        goes in when it is repeated with small disturbances. A single lucky hit is not enough: rounding alone (1e-8 on
        the controls) can grow to a few centimetres when the ball leaves the arms or clips the ring."""
        most, self.sure = -1, False
        for k in range(REHEARSE):
            offset = np.zeros(20) if k == 0 else np.r_[self.rng.normal(0, 0.12, 19), 0]
            hits = 0
            while hits <= REPEATS and self.imagine(offset, 0.003 * (hits > 0)):
                hits += 1
            if hits > most:
                most, self.offset = hits, offset
            if hits > REPEATS:
                self.sure = True
                return

    def imagine(self, offset, shake):
        e, now, d = self.mind, self.body[self.now], self.body["catch"].d[0]
        # a full copy, not mj_forward on qpos and qvel: body positions lag one 2 ms substep after a step, and the
        # rehearsal has to read what the real throw will read
        e.d[0] = copy.copy(d)
        e.d[0].ncon = 0                                          # the copy's contact list is not copied: unset memory
        e.begin(0); e.read(0)
        e.held[:], e.contact[:] = now.held, now.contact
        e.side[0], e.last[:], e.prev[:], e.t[:], e.phase[:] = self.body["shoot"].side[0], now.last, now.last, 0, 0
        self.tried += 1
        flown, net = False, "shoot"
        for k in range(75):          # the throw topples the robot, and the episode ends if its pelvis sinks to 0.5 m first
            e.step(self.pi[net](e.obs()) + offset * (net == "shoot") + self.rng.normal(0, 1, 20) * shake)
            if np.linalg.norm(e.d[0].xpos[e.ball] - HOOP) < 0.047:       # what the referee reads, with 3 mm to spare
                return True
            if k < 25 and e.free[0] == 3 and not flown:
                flown = True
                if "land" in self.pi:
                    net, e.prev[:], e.t[:], e.phase[:] = "land", e.last, 0, 0
                gap, ok, _ = miss(e.bp[0], e.bv[0])
                if not ok or gap > 0.06:
                    return False
            if e.qpos[0, 2] < 0.52 or e.bp[0, 2] < 1.0 or e.hit_hoop[0] or (k >= 25 and not flown):
                return False
        return False

    def moment(self):
        """Is this a good moment to throw? The bar starts at the best 3% of standing states and drops as time runs out."""
        a, b = self.body[self.now], self.body["shoot"]
        b.last[:], b.prev[:], b.t[:], b.phase[:] = a.last, a.last, 0, 0
        self.chance = float(self.pick.chance(b.obs())[0])
        if np.linalg.norm(b.qvel[0, :2]) > 0.2:                    # still arriving: the chance was only learned standing still
            self.chance = 0.0
        self.sure = bool(self.chance >= self.pick.good[int(np.interp(self.t, [self.shoot_at, 400, LAST], [97, 85, 40]))])

    def facts(self):
        e = self.body["catch"]
        close = np.linalg.norm(e.rel[0, :2]) < 0.6 and e.rel[0, 2] > -0.2
        self.quiet = self.quiet + 1 if close and np.linalg.norm(e.relv[0]) < 0.8 else 0
        gap, ok, apex = miss(e.bp[0], e.bv[0])
        flying = e.touched[0] and e.free[0] >= 3 and not e.hit_hoop[0]
        if self.now in ("shoot", "land") and flying and ok and apex > HOOP[2] + 0.1:
            self.best = min(self.best, float(gap))
        self.since = self.since + 1 if self.now in ("shoot", "land") and (flying or self.since) else 0
        dist = float(np.hypot(HOOP[0] - e.qpos[0, 0], e.qpos[0, 1]))
        if REHEARSE and self.now == "carry" and self.t >= SHOOT_AT and (self.t - SHOOT_AT) % 3 == 0 and dist < 1.7:
            self.rehearse()
        if self.pick and self.now == "carry" and self.t >= self.shoot_at:
            self.moment()
        return {"up": bool(e.headz[0] > 1.3 and e.upright[0] > 0.7),
                "ball": "held" if self.quiet >= 5 and self.t >= self.settle else "loose" if e.touched[0] else "coming",
                "metre": int(np.ceil(dist)), "near": dist < 1.7, "late": self.t >= self.shoot_at, "chance": round(self.chance, 2),
                "sure": self.sure, "tried": self.tried,
                "away": self.since > 0,
                "aimed": self.best < 0.06, "landed": bool(self.since > 45 and e.qpos[0, 2] > 0.6), "dist": round(dist, 2), "gap": round(self.best, 3), "touched": bool(e.touched[0])}

    def propose(self, s):
        if s["away"]:                  # the ball is on its way: stay up until it arrives
            return {"land": {"act": "land" if "land" in self.pi else "shoot", "within": 60, "expect": {"landed": True, "aimed": True}}}
        if s["ball"] == "coming" or (self.now == "catch" and s["ball"] == "loose"):
            return {"catch": {"act": "catch", "within": 80, "expect": {"ball": "held", "up": True}}}
        if self.now == "shoot":
            return {"shoot": {"act": "shoot", "within": 30, "expect": {"away": True}}}
        if not s["near"]:
            return {"carry": {"act": "carry", "within": 120, "expect": {"metre": s["metre"] - 1, "ball": "held"} if s["metre"] > 2 else {"near": True, "ball": "held"}}}
        if not s["late"]:
            return {"wait": {"act": "carry", "within": self.shoot_at, "expect": {"late": True, "ball": "held", "up": True}}}
        if self.pick and not s["sure"] and self.t < LAST:
            return {"pick": {"act": "carry", "within": LAST - self.t, "expect": {"sure": True}}}
        if REHEARSE and not s["sure"] and self.t < LAST:
            return {"settle": {"act": "carry", "within": 3, "expect": {"sure": True}}}
        return {"shoot": {"act": "shoot", "within": 30, "expect": {"away": True}}}

    def act(self, command):
        new = command or self.now
        if new != self.now:
            a, b = self.body[self.now], self.body[new]
            b.last[:], b.prev[:], b.t[:], b.phase[:] = a.last, a.last, 0, 0
            self.now = new
        b = self.body[self.now]
        o = b.obs()
        if self.now == "shoot" and self.steer and b.t[0] in AT:          # correct the throw by where the ball would land
            self.offset[:19] = self.steer.solve(AT.index(b.t[0]), o)[0][0]
        q = b.ctrl(self.pi[self.now](o) + (self.offset if self.now == "shoot" else 0))[0]
        out = b.rest.copy()
        out[b.act_id] = q
        return out

    def after(self):
        self.t += 1
        for b in self.body.values():
            b.read(0)
            b.t += 1
