"""The grasp without touch for real object shapes: which hold for which thing. Uses grasp.py and fair_grasp.py as they are.

$GRASP_KIND=top|side|push forces one first skill, for tuning only.
"""
import math
import os

import grasp
import pickplace
import tasks
from robot_core import Frame
from grasp import APART, ASIDE, DIP, TRIES, TouchServo, _skills

FORCE = os.environ.get("GRASP_KIND", "")


drawn = [True]      # does the scene's depth come from a first go? Only then does the eye's module draw it toward the usual one


def fit(skill, scene, lang=""):
    """grasp.fit, but the thing is lowered until it is below the worktop, not by a fixed way: the eye's idea of where the basin is can be 35 cm off."""
    out = grasp.fit(skill, scene, lang)
    deeper = (scene["edge"] - 0.2 * pickplace.USUAL) / 0.8 - scene["edge"] if scene["seen"] and drawn[0] else 0.0    # what the eye measured, not drawn toward the usual depth: from here it sees near things right to 1 cm, not 3
    out["deeper"], edge = round(deeper, 3), scene["edge"] + deeper
    out["steps"] = [dict(x, by=[0, 0, -DIPS], v=0.11, feel=99.0, f=2.5, dip=1) if "over" in x else x for x in out["steps"]]
    k = next(k for k, x in enumerate(out["steps"]) if "dip" in x)
    go = out["steps"][k - 1]
    out["steps"][k - 1] = dict(go, t=round(SLOW * (0.4 + math.hypot(go["by"][0], min(max(edge, IN[0]), IN[1]) - edge) / 0.30), 2), by=[go["by"][0] - (0.02 if skill["side"] == "r" else -0.02), round(min(max(edge, IN[0]), IN[1]) - edge, 3), go["by"][2]])
    out["steps"][k + 2] = {"by": [0, 0, DIPS + 0.14], "t": 0.8}
    return out


# What the task's text calls the thing decides the first go. Tall things and what no hand closes on are pushed, all else is picked from above. Tall ones can be
# held from the side ($GRASP_KIND=side), but that landed no more of them than the push, and a bottle set down upright sticks out of the basin and does not count.
TALL = {"beer", "bottle", "bottled", "jar", "jug", "ketchup", "milk", "soap", "spray", "wine", "whisk", "brush", "juice", "pitcher", "blender", "drink",
        "cup", "glass", "mug", "yogurt", "condiment", "water", "salt", "teapot", "kettle"}
FLAT = {"pot", "pan", "saucepan", "lid", "bowl", "shrimp", "colander", "grater", "reamer", "steak", "peeler"}
BAR = {"bar"}       # of soap


def words(state):
    return set((state.get("task") or {}).get("lang", "").lower().replace(".", " ").replace("_", " ").split("from the")[0].split()) - {"pick", "the", "a", "of", "and"}


def kind_of(state, tried):
    if FORCE:
        return FORCE
    w = words(state)
    return "push" if w & FLAT or w & TALL and not w & BAR else "top"


DEEP = 0.312        # scene["edge"] of a first sighting (0.8 of what the eye measured + 0.044): behind this it may well be the decoy
STRAY = 0.15        # m
BASIN = 0.36, 0.885 # m: an "object" this close to the sink's middle and lower than this is part of the sink. In the free kitchens the four such picks stood at 0.82 to 0.87, true ones at 0.90 and up
PATIENCE = 5000     # ticks for that look at the other side


def peek(rung):
    """The target is laid down in the front 40 cm, the decoy behind it, on either side of the sink. The eye does not know which is which. If the first
    thing it settles on stands deep, or it saw nothing but the decoy, the target may be on the other side: look there before walking up."""
    plain, look = rung._ground, rung._seen
    rung.peeked, rung.peek_at, rung.stay = None, None, None     # the spawn this was done for; (frame, tick it began, what we had); the place we came back to

    def seen(state):
        eye = rung.ctx.eye
        if rung.name == tasks.SWEEP and eye and not rung.tried:
            at, find = pickplace.counter(eye, rung.spawn, rung.spawn[2] + rung.turns[rung.turn]), eye.find
            inside = lambda t: at and t["z"] < BASIN[1] and abs(t["x"] * at[1] - t["y"] * at[0] - at[2][0]) < BASIN[0]
            eye.find = lambda cls, *a, **k: [t for t in find(cls, *a, **k) if cls != "object" or not inside(t)]
            try:
                got = look(state)
            finally:
                del eye.find
        else:
            got = look(state)
        if got and rung.stay and not rung.tried and rung.name == tasks.SWEEP and math.hypot(got[0].x - rung.stay.x, got[0].y - rung.stay.y) > STRAY:
            return None                                         # settled: the look at the other side showed nothing better
        return got

    def ground(state):
        if rung.peek_at and rung.name == tasks.SWEEP:
            frame, since, had = rung.peek_at
            rung.frame, bus, tick = frame, rung.ctx.bus, state.get("tick", 0)
            rung._publish("look9", tasks.LOOKS[0], "look", 0.08, 0.10)
            if bus.blocked or bus.aligned and rung.ctx.eye.look(False) or tick - since > PATIENCE:
                rung.peek_at, now = None, rung._seen(state)
                new = rung.sight if now else None
                if new and new["seen"] and new["gap"] * had[2]["gap"] < 0 and (new["edge"] < had[2]["edge"] - 0.03 or not had[2]["seen"]):
                    rung._take(now)
                else:
                    rung.frame, rung.doubt, rung.scene = had
                    rung.stay = rung.frame if had[2]["seen"] else None
                rung.look = 1
                t = pickplace.counter(rung.ctx.eye, rung.spawn, rung.spawn[2] + rung.turns[rung.turn])
                there = t and [[round(o["x"] * t[1] - o["y"] * t[0] - t[2][0], 2), round(o["x"] * t[0] + o["y"] * t[1] - t[3], 2), round(o["z"], 2), round(o["votes"], 1)] for o in rung.ctx.eye.find("object", votes=0.5)]
                rung._to("TRIANGULATE" if rung.doubt > tasks.MAX_DOUBT else "APPROACH")
                rung.events.append({"name": "task.peeked", "payload": {"scene": dict(rung.scene), "stay": bool(rung.stay), "tick": tick, "there": there, "waited": tick - since}})
            return
        plain(state)
        s = rung.scene
        if rung.name == tasks.SWEEP and rung.phase == "APPROACH" and s and not rung.tried and rung.ctx.eye and rung.peeked != rung.spawn:
            rung.peeked, rung.stay = rung.spawn, None
            if s["edge"] > DEEP or not s["seen"]:
                f = rung.frame
                dx, dy = f.turn_out(-2 * s["gap"], 0.0)
                rung.peek_at = Frame(f.x + dx, f.y + dy, f.z, f.yaw), state.get("tick", 0), (rung.frame, rung.doubt, dict(s))
                rung.choice = None
                rung.events.append({"name": "task.peek", "payload": {"scene": dict(s), "tick": state.get("tick", 0)}})
    rung._ground, rung._seen = ground, seen


MET = -0.013        # m: fingertips sent this far past each other before they stop have met one another, not a thing (real objects stopped them at -0.009 or before, but for one)
ACROSS = 0.022      # m: stopped further apart than this they hold a long thing by its ends, and it slips out as the hand lifts. All 7 of 7 such holds failed, all 17 that stopped at 0.018 or less were lifted, but for 2
AGAIN = 6000        # ticks
DIPS, SHORE, FARTHER = 0.19, 0.175, 2    # m the thing is lowered over the basin (it was lifted 0.13); stopped before that much it stands on the worktop; how often it is taken further
SLOW, HOLD = 1.35, 0.5           # the way over the sink takes this much longer than in grasp.py: things swung out of the fingertips on the way. N m at a finger's first joint: 0.7 pressed thin things out
WIDEST = 0.045      # m
IN = 0.25, 0.37      # m behind the counter front: over every basin of the free kitchens. A thing nearer or deeper is brought no further than that, for the arm hardly reaches
RAISE, ON = 0.04, 0.20 # m
REACH = 0.03        # m
HELD = 15           # ticks
TURN = 1.2          # rad the hand turns for its second go from above: a long thing may lie along the way the fingers close, and then a finger comes down on it


class RealServo(TouchServo):
    """TouchServo without cells: knows an empty hand from above by where the fingertips stopped, and then turns the hand before it tries again."""
    mode = "blind"
    firm, loads = 0, []

    def _touching(self, q):
        """Fingers pressed on the worktop fall behind too: that is no thing between them yet (kitchens 1 and 10)."""
        return max(self.w_tip) < WIDEST and super()._touching(q) if self.from_above else super()._touching(q)

    def _next(self, state):
        super()._next(state)
        if "grip" in self.seg and self.from_above and not self.done:
            self.effort = dict.fromkeys(self.effort, HOLD)

    def start(self, skill, frame, state, kin=None):
        dx, dy = frame.turn_out(0.0, skill.get("deeper", 0.0))
        super().start(skill, Frame(frame.x + dx, frame.y + dy, frame.z, frame.yaw), state, kin)

    def _advance(self, state, meas):
        """A push counts as the worktop only once it lasts: on the first stretch down the arm may still be swinging in (kitchen 16)."""
        s = self.seg
        if "feel" in s and (self.from_above or "dip" in s):
            load = -sum(f * b for f, b in zip(self.force, s["by"])) / math.dist(s["by"], (0, 0, 0))
            if "dip" in s and self.t % 0.1 < 0.002:
                self.loads = (self.loads if self.t > 0.1 else []) + [round(load, 1)]
            hit = self.t > 0.3 and load > s["f"] and ("dip" not in s or s["v"] * self.t > (0.08 if s["dip"] == 1 else 0.04))
            self.firm = self.firm + 1 if hit else 0
            if self.firm < (HELD if s["v"] * self.t > 0.05 else 5 * HELD):
                self.seg = dict(s, f=99.0)
        i, n, hand = self.i, len(self.log), (self.closing, self.wide, self.goal) if "dip" in s else None
        super()._advance(state, meas)
        if self.i == i and self.seg.get("f") == 99.0:
            self.seg = s
        if "dip" in s and self.i != i and len(self.log) > n and self.log[n][0] == "pushed" and self.log[n][2] < -s["by"][2] - DIPS + SHORE and s["dip"] <= FARTHER:
            steps, up = self.skill["steps"], self.log[n][2]     # it stands on the worktop: the basin begins further on
            on = [{"by": [0, 0, RAISE], "t": 0.3, "carry": 1}, {"by": [-ON if self.side == "r" else ON, 0, 0], "t": 1.1, "carry": 1, "need": 0.04},
                  dict(s, dip=s["dip"] + 1, by=[0, 0, s["by"][2] + up - RAISE])]
            self.skill = dict(self.skill, steps=steps[:i + 1] + on + steps[i + 1:])
            self.log.append(("shore", i, round(up, 3)))
            self.i, (self.closing, self.wide, self.goal) = i, hand     # the step after the lowering lets go: take that back
            self._next(state)

    def _empty(self, state):
        return max(self.w_tip) <= MET or "grip" in self.seg and min(self.w_tip) >= ACROSS if self.from_above else super()._empty(state)

    def _grope(self, lifted=False):
        if not self.from_above:
            super()._grope(lifted)
            if not lifted:                                      # closed beside it: the eye judges depth worst, so first further in, then nearer
                steps, i = self.skill["steps"], self.i + 2
                x, _, z = steps[i]["to"]
                steps[i] = dict(steps[i], to=[x, REACH if self.groped == 1 else -REACH, z])
            return
        self.groped += 1
        steps, i, s = self.skill["steps"], self.i, 1 if self.side == "r" else -1
        last = i - 1 if lifted else i                                                   # the grip
        down = last - next(k for k, x in enumerate(reversed(steps[:last + 1])) if "feel" in x)
        turned = self.groped % 2
        self.aside = 0.0 if self.groped < 2 else ASIDE
        back = [{"by": [0, 0, 0.0 if lifted else 0.07], "t": 0.4, "pinch": APART},
                {"to": [0, self.aside, 0.09], "o": [s * TURN * turned, DIP, -s * 1.57], "t": 0.8, "wait": 1.2, "need": 0.015, "waist": 0.4}]
        self.skill = dict(self.skill, steps=steps[:i + 1] + back + steps[down:last + 1] + steps[i if lifted else i + 1:])
        self.log.append(("again" if lifted else "turn", self.groped))


def install(rung):
    task = "PickPlaceCounterToSink"
    plain, mine = rung.pool[task], _skills()
    servo = rung.servo = RealServo(rung.ctx.robot)
    see = rung.observe

    def observe(state):
        drawn[0] = not rung.tried
        kind = kind_of(state, rung.tried)
        pool = [k for k in mine if k["grasp"] == kind] + plain if rung.tried < TRIES and kind != "push" else plain
        if rung.acting is None and [k["id"] for k in pool] != [k["id"] for k in rung.pool[task]]:
            rung.pool[task] = pool
            if rung.choice and rung.choice["id"] not in [k["id"] for k in pool]:
                rung.choice = None
        see(state)
    rung.observe = observe
    peek(rung)
    bet = rung._bet

    def longer(state):
        b = bet(state)
        if rung.acting and rung.acting.startswith("grasp"):
            b["within"] += AGAIN                                # a second go is part of the same attempt; a jam or an idle hand still ends it at once
        return b
    rung._bet = longer
    judge = rung.on_result

    def on_result(r):
        if r.get("role") == "attempt":
            rung.events.append({"name": "grasp.trace", "payload": {"id": r["id"], "kept": r["kept"], "log": servo.log[:40], "loads": servo.loads, "want": [round(v, 3) for v in servo.p_ref], "is": [round(v, 3) for v in servo.meas]}})
        judge(r)
        if r["id"].startswith("grasp") and not r["kept"]:
            rung.last = None
    rung.on_result = on_result
