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


def fit(skill, scene, lang=""):
    """grasp.fit, but the thing is lowered until it is below the worktop, not by a fixed way: the eye's idea of where the basin is can be 35 cm off."""
    out = grasp.fit(skill, scene, lang)
    out["steps"] = [dict(x, by=[0, 0, -DIPS], v=0.16, feel=99.0, f=4.5, dip=1) if "over" in x else x for x in out["steps"]]
    k = next(k for k, x in enumerate(out["steps"]) if "dip" in x)
    out["steps"][k - 1] = dict(out["steps"][k - 1], t=round(SLOW * out["steps"][k - 1]["t"], 2))
    out["steps"][k + 2] = {"by": [0, 0, DIPS + 0.14], "t": 0.8}
    return out


# What the task's text calls the thing decides the first hold. Tall things from the side, what no hand closes on is pushed, all else from above.
TALL = {"beer", "bottle", "bottled", "can", "canned", "jar", "jug", "ketchup", "milk", "soap", "spray", "wine", "juice", "pitcher", "blender", "drink", "boxed", "shaker",
        "cup", "glass", "mug", "yogurt", "condiment", "water", "salt", "teapot", "kettle"}
FLAT = {"pot", "pan", "saucepan", "lid", "bowl", "shrimp", "colander", "grater", "reamer", "steak", "peeler"}
BAR = {"bar"}       # of soap


def words(state):
    return set((state.get("task") or {}).get("lang", "").lower().replace(".", " ").replace("_", " ").split("from the")[0].split()) - {"pick", "the", "a", "of", "and"}


def kind_of(state, tried):
    if FORCE:
        return FORCE
    w = words(state)
    if w & FLAT:
        return "push"
    return "side" if w & TALL and not w & BAR and not tried else "top"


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
AGAIN = 6000        # ticks
DIPS, SHORE, FARTHER = 0.19, 0.165, 3    # m the thing is lowered over the basin (it was lifted 0.13); stopped before that much it stands on the worktop; how often it is taken further
SLOW, HOLD = 1.35, 0.5           # the way over the sink takes this much longer than in grasp.py: things swung out of the fingertips on the way. N m at a finger's first joint: 0.7 pressed thin things out
REACH = 0.03        # m
HELD = 15           # ticks
TURN = 1.2          # rad the hand turns for its second go from above: a long thing may lie along the way the fingers close, and then a finger comes down on it


class RealServo(TouchServo):
    """TouchServo without cells: knows an empty hand from above by where the fingertips stopped, and then turns the hand before it tries again."""
    mode = "blind"
    firm, loads = 0, []

    def _next(self, state):
        super()._next(state)
        if "grip" in self.seg and self.from_above and not self.done:
            self.effort = dict.fromkeys(self.effort, HOLD)

    def _advance(self, state, meas):
        """A push counts as the worktop only once it lasts: on the first stretch down the arm may still be swinging in (kitchen 16)."""
        s = self.seg
        if "feel" in s and (self.from_above or "dip" in s):
            load = -sum(f * b for f, b in zip(self.force, s["by"])) / math.dist(s["by"], (0, 0, 0))
            if "dip" in s and self.t % 0.1 < 0.002:
                self.loads = (self.loads if self.t > 0.1 else []) + [round(load, 1)]
            hit = self.t > 0.3 and load > s["f"]
            self.firm = self.firm + 1 if hit else 0
            if self.firm < (HELD if s["v"] * self.t > 0.05 else 5 * HELD):
                self.seg = dict(s, f=99.0)
        i, n = self.i, len(self.log)
        super()._advance(state, meas)
        if self.i == i and self.seg.get("f") == 99.0:
            self.seg = s
        if "dip" in s and self.i != i and len(self.log) > n and self.log[n][0] == "pushed" and self.log[n][2] < SHORE and s["dip"] <= FARTHER:
            steps, up = self.skill["steps"], self.log[n][2]     # it stands on the worktop: the basin begins further on
            on = [{"by": [0, 0, up], "t": 0.4, "carry": 1}, {"by": [-0.14 if self.side == "r" else 0.14, 0, 0], "t": 0.6, "carry": 1, "need": 0.04}, dict(s, dip=s["dip"] + 1)]
            self.skill = dict(self.skill, steps=steps[:i + 1] + on + steps[i + 1:])
            self.log.append(("shore", i, round(up, 3)))
            self.i = i
            self._next(state)

    def _empty(self, state):
        return max(self.w_tip) <= MET if self.from_above else super()._empty(state)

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
