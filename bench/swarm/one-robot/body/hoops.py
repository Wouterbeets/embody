"""Shooting: stand on the spot, take the ball that is handed over, lob it underarm, watch where it goes, aim better next time.

The swing is throw.json (learned by ../learn_throw.py, charted by ../chart_throw.py); the legs stay with the learned balance throughout.
"""
import json
import math
from pathlib import Path

import swing
from bus import NavGoal
from robot_core import wrap

THROW = Path(__file__).with_name("throw.json")
CALM = 200                      # ticks of quiet standing before asking for the ball
RAISE, SHUT, HANDED = 400, 500, 800     # ticks after asking: arm up and hand open; fingers close; the ball is ours
NEAR = .25                      # m from the hand's root: still holding it
FREE = .45                      # m from the hand: flying on its own
WATCH = 1000                    # ticks after the throw before giving up on seeing it land
LEARN, TRUST = .6, .2           # share of a miss that the next aim takes over, and the most (m) one miss may count for: a slip is no lesson
VEER = .13                      # rad the body turns to the right, away from its heading, when the arm goes out for the ball: seen in practice, then relearned
TIER = 2.5                      # as for any hand at work: above walking, below getting up


class Hoops:
    def __init__(self, ctx):
        self.ctx = ctx
        self.p = json.loads(THROW.read_text())
        self.events, self.bias = [], [0., 0.]           # what the last misses taught outlives a fall or a walk
        self.veer = VEER
        self.reset()

    def reset(self, *_):
        self.phase, self.t, self.quiet, self.flight = "walk", 0, 0, []
        self.stance = None

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def _to(self, phase):
        self.phase, self.t = phase, 0
        if phase == "walk":
            self.stance = None

    def _aim(self, state):
        """Stretch and waist turn for the ring as seen from where we really stand."""
        (x, y), yaw = state["body"]["pelvis_pos"][:2], state["derived"]["yaw"]
        hx, hy = self.ctx.director.step["hoop"]
        dx, dy, c, s = hx - x, hy - y, math.cos(yaw), math.sin(yaw)
        self.origin, self.want = (x, y, yaw), (c * dx + s * dy, c * dy - s * dx)
        x0, y0 = self.p["chart"]["x"][0], self.p["chart"]["y"][0]
        off = math.atan2(self.want[1], self.want[0]) - math.atan2(y0, x0)
        self.veer = max(-.3, min(.3, self.veer + .5 * off))       # stand so that the ring is dead ahead next time: a twisted waist aims badly
        ds, self.turn = swing.aim(self.p["chart"], *(w - b for w, b in zip(self.want, self.bias)))
        self.shot = dict(self.p, stretch=self.p["stretch"] + ds)
        self.start = list(state["motors"]["q"])

    def _watch(self, state):
        """Two sightings of the ball in free flight tell where it comes down through the ring's height."""
        p, h = state["ball"]["pos"], state["body"]["r_hand"]
        if math.dist(p, h) > FREE and len(self.flight) < 21:
            self.flight.append(p)
        if len(self.flight) == 21:
            self.flight.append(None)
            a, b, T = self.flight[0], self.flight[20], .04
            v = [(q - r) / T for q, r in zip(b, a)]
            v[2] -= 9.81 * T / 2
            up = v[2] ** 2 - 19.62 * (self.p["ring"] - b[2])
            t = (v[2] + math.sqrt(max(0., up))) / 9.81
            x, y, yaw = self.origin
            dx, dy, c, s = b[0] + v[0] * t - x, b[1] + v[1] * t - y, math.cos(yaw), math.sin(yaw)
            land = c * dx + s * dy, c * dy - s * dx
            self.miss = [g - w for g, w in zip(land, self.want)]
            self.bias = [o + LEARN * max(-TRUST, min(TRUST, e)) for o, e in zip(self.bias, self.miss)]

    def observe(self, state):
        if state["task"]["name"] != "Shoot":
            return
        d, bus, step = state["derived"], self.ctx.bus, self.ctx.director.step
        self.t += 1
        self.quiet = 0 if d["down"] or d["upright"] < .97 or d["min_fn"] < 40 else self.quiet + 1
        if d["down"] and self.phase != "walk":
            self._to("walk")
        if self.phase == "walk":
            x, y, yaw = step["at"]
            if bus.blocked:
                self.events.append({"name": "hoops.blocked", "payload": {"tick": state["tick"]}})
            if self.stance is None:                     # one heading per walk, or the goal would never hold still
                self.stance = NavGoal(f"hoops/spot{state['tick']}", x, y, round(wrap(yaw + self.veer), 3), .05, .04, "stance")
            bus.publish(self.stance)
            if bus.aligned and self.quiet > CALM:
                self._to("take")
                self.start = list(state["motors"]["q"])
        elif self.phase == "take":
            if self.t >= HANDED:
                if math.dist(state["ball"]["pos"], state["body"]["r_hand"]) < NEAR:
                    self._aim(state)
                    self.flight, self.miss, self.made = [], None, state["ball"]["made"]
                    self._to("throw")
                else:
                    self._to("walk")
        elif self.phase == "throw":
            if self.t * .002 > swing.release(self.shot):
                self._watch(state)
            if self.t * .002 >= swing.end(self.shot):
                self._to("watch")
        elif self.phase == "watch":
            self._watch(state)
            low = state["ball"]["pos"][2] < .3
            if state["ball"]["made"] > self.made or low or self.t > WATCH:
                self.events.append({"name": "hoops.shot", "payload": {
                    "tick": state["tick"], "in": state["ball"]["made"] > self.made, "miss_cm": self.miss and [round(100 * e, 1) for e in self.miss],
                    "stretch": round(self.shot["stretch"], 3), "turn": round(self.turn, 3), "want": [round(w, 3) for w in self.want], "veer": round(self.veer, 3)}})
                self._to("walk")

        d["ball_held"] = self.phase == "throw"

    def _act(self, state, ten, opened, left=None):
        """Our waist, arms and right hand on the learned legs."""
        body = self.ctx.balance
        body._enter(state)
        up = [*ten[:3], *(left or swing.LEFT), *ten[3:]]
        body.cmd, body.upper = [0., 0., 0.], up
        q, kp, kd = body._out(body.run.step(state, body.cmd, 0., up))
        kp, kd = list(kp) + list(body.run.net.kp[29:]), list(kd) + list(body.run.net.kd[29:])
        for j, p, v in zip(swing.JOINTS, swing.KP, swing.KD):
            kp[j], kd[j] = p, v
        kp[36:], kd[36:] = [swing.FINGER[0]] * 7, [swing.FINGER[1]] * 7
        return self.ctx.robot.act(list(q) + [0.] * 7 + list(swing.OPEN if opened else swing.CLOSE), kp, kd)

    def propose(self, state):
        if state["task"]["name"] != "Shoot" or self.phase == "walk" or self.ctx.balance is None or not self.ctx.balance.free(state):
            return None
        base = {"fail": {"derived.down": True}, "tier": TIER, "role": "attempt", "want": .9}
        if self.phase == "take":
            k = swing.smooth(self.t / RAISE)
            mix = lambda a, b: a + (b - a) * k
            ten = [mix(self.start[j], r) for j, r in zip(swing.JOINTS, swing.READY)]
            left = [mix(self.start[15 + i], v) for i, v in enumerate(swing.LEFT)]
            return {"take_ball": {**base, "act": self._act(state, ten, self.t < SHUT, left), "expect": {"derived.ball_held": True}, "within": HANDED + 5}}
        t = self.t * .002 if self.phase == "throw" else 1e3
        ten, opened = swing.targets(self.shot, t, self.turn)
        return {"throw": {**base, "act": self._act(state, ten, opened),
                          "expect": {"ball.made": {"delta_ge": 1}}, "within": int(500 * swing.end(self.shot)) + WATCH + 5}}
