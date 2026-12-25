"""Task rung: SEARCH -> TRIANGULATE -> APPROACH -> ACT -> JUDGE over the skills in skills.json.

Perception goes through ctx.eye. Without it (or before it has seen anything) the anchor comes from the spawn
prior: the robot is laid down facing its fixture, so the fixture is straight ahead of where the feet were, its
front is where the forward ray says, and the height is a guess the hand then corrects by touch or a rescan.
Every skill is a bet, so embody trust ranks strategies; a fall or a jam settles it as a miss at once.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pickplace
from feel import Feeler
from bus import NavGoal
from manip import SHUT, ManipServo, mirrored
from outcome import Ledger
from rethink import Rethink, base
from robot_core import DT, Frame, heading, quat_mat, wrap

SKILLS = Path(__file__).with_name("skills.json")
KEYS = {"park", "torso", "to", "by", "probe", "arc", "hold", "t", "o", "hand", "ap", "w", "tool", "waist", "lean", "h",
        "stiff", "need", "wait", "fail", "f", "v", "at", "press", "deg", "turn", "dz", "must", "f_max", "along", "i", "sweep", "side", "dodge", "again", "lag", "slack", "lip", "bar", "hop", "bow", "tall", "keep", "tries", "grip", "top", "drag", "over", "near", "deep", "mark", "since", "back", "haul", "push", "then"}
VERBS = {"park", "to", "by", "probe", "arc", "hold", "sweep", "drag"}

# task -> (eye class, companions that must be near it, prior (x, behind the front, z), needs a closer look above this z)
ANCHORS = {
    "OpenDrawer": ("drawer", (), (0.0, -0.04, 0.785)),
    "CloseDrawer": ("drawer", (), (0.0, -0.04, 0.785)),
    "TurnOnSinkFaucet": ("faucet", (("spout", 0.55), ("sink", 0.55)), (0.15, 0.55, 1.02)),
    "StartCoffeeMachine": ("coffee", (), (-0.10, 0.26, 1.146)),
    "OpenMicrowave": ("mw_handle", (("mw_start", 0.35), ("mw_stop", 0.35)), (0.21, 0.17, 1.614)),
    "TurnOnMicrowave": ("mw_start", (("mw_handle", 0.40),), (0.28, 0.20, 1.464)),
    "OpenCabinet": ("door", (), (0.0, 0.22, 1.58)),
    "PickPlaceCounterToSink": ("object", (("sink", 1.1),), (0.0, 0.20, 0.95)),
}
SWEEP = "PickPlaceCounterToSink"
BUTTON, DOOR = "TurnOnMicrowave", "OpenMicrowave"
LIE_BACK = 0.45             # the pelvis is laid this far behind the standing spawn
MAX_DOUBT = 0.045           # metres of position uncertainty we are willing to reach with
RIVAL = (0.05, 0.8)         # a sighting this far (m) from the one we walk to is another thing, unless its doubt is under this share of ours
OVERHEAD = 1.25             # above this the head camera cannot see the anchor from the stance
LEAN_BACK = 1.10            # above this it sits at the top edge of the picture from a look's distance: lean back to see it
HOLD = 495                  # valid true ticks in a row before letting go (the world advances at 500)
FREEZE = 150                # valid true ticks before the arm stops moving, so the motion gains some margin first
REACHING = 2.5              # above navigation (2), below recovery (3): walking must not interrupt a hand in contact
TWIST, STALLED = 0.4, 0.005  # rad the feet have spun while the hand moved less than this (m) in a second: pushing a post, a fall is next (a skill's `spin` allows more: a stiff lever starts late)
TIPPING = (-0.04, 15)       # capture point this far (m) outside the feet for so many ticks: planted legs cannot save it, stepping can
SAVED = 200                 # valid true ticks after which a hold outlasts a fall that starts now (a fall takes 300+): finish it
FAULTS = 3                  # telemetry faults (physics rollbacks, a few ticks each) one attempt survives; more is a miss
SETTLE = 150                # ticks of quiet standing before a hand moves
LOOKS = ((0.0, -1.00, 0.0), (0.30, -0.98, 0.29), (-0.30, -0.98, -0.29))  # viewpoints relative to the anchor
LOOK_TICKS = 700
HANDLE = 0.045              # handle to the free edge of its door: the cabinet skills are laid out from that edge
HINGED = ("OpenMicrowave", "OpenCabinet")   # the first touch carries the handle away: the anchor from before it is kept, across installs too
STANDIN = {"OpenMicrowave": (("mw_start", "mw_stop"), (-0.10, -0.03, 0.13), 0.03)}     # an ajar door took the handle along: its closed place from the buttons, +-3 cm
BESIDE = 2                  # empty grips answered by a step sideways before looking again; a grip forgives 2.5 cm, the eye was up to 5.3 off
SWUNG = 0.15                # a handle this far (m) from where its buttons put it has swung with its door
ASKEW = 1.15                # rad a front must seem turned from the way we face before it counts as standing on another wall
VIEW_SLACK = (0.15, 0.3)    # m, rad an anchor estimate may move its viewpoint before it is worth walking again: a look needs no precision
SINGLE, PAIR = 0.12, 0.16   # handle farther than this from the cabinet's middle: a one-door cabinet; two handles closer than this: a pair
WIDEST = 0.32               # a one-door cabinet's handle sits at most this far from its middle
OUT = 0.05                  # an open drawer's handle stands at least this far (m) in front of the other handles on its wall
CLEAR = 0.45                # m to step back from the spawn when turning to look for an open drawer
NEAREST, FARTHEST = 0.2, 1.5  # furniture this far from the spawn is what the task is about; beyond is open floor
DIP = "rim_sweep"           # the stroke that tips what leans on the basin wall after a sweep
OWN = 0.70                  # m a cabinet's handle may sit beside the spawn's middle line (K2 s49: laid down .55 off, handles at .50 and .59); the next cabinet's were seen at .79
VOID = 0.2                  # sightings this close (m) to where the probes searched in vain go with it
BUDGED = 0.06               # m past its handle a push must get, or that drawer was shut already
ROOM = 0.40                 # m from the pelvis to furniture behind when stepping back to look
HEIGHTS = {"TurnOnMicrowave": (0.90, 1.70)}      # m a fixture's anchor may stand at, where +-0.45 around its usual height is wrong: microwaves also stand on worktops (K13: 0.999, refused by 15 mm)
FEELS = 9                   # touches one attempt spends on finding the button
JUTS, ELBOW = 0.08, 0.32    # m something beside a high button must stand out before the worktop, and how far to its right it may be, to be in the way of the elbow (fridges in K16, K34, K40)
EARLY = 0.04                # m before its place a microwave's front was felt: not believed the next time (the eye is within 2 cm)
ASIDE = (0.015, 0.0, 0.0)   # m to the right then, so that the bar goes between thumb and fingers
SLIP = 0.06                 # m the rays may move a microwave's handle sideways; more is another thing
SIDESTEP = 0.18             # m a door's stance may give way to a neighbour on the right
FOLDED = ({"park": [1.2, -0.15, 0.0, -1.04, 0.0, 0.0, 0.0], "t": 0.8}, {"park": [0.3, -0.12, -0.1, -1.04, 0.0, 0.0, 0.0], "t": 0.6},
          {"park": [-0.5, -0.1, -0.25, -1.0, 0.0, 0.0, 0.0], "t": 0.7})         # the right arm comes up folded, close to the body
ARM_ROOM, PLAIN = 0.31, -0.14    # m from the pelvis to the outside of the right arm; where the button skill stands when nothing is in the way
ASTRAY = 0.012              # m a touch may land from where it was aimed; two in a row further off end the attempt
TIPTOE = 1.40               # m: above this a button needs the skill's `stretch` (K44: at 1.53 the finger was 24 mm low without it)
BACK_OFF = 0.035            # m the finger leaves the front between touches; the start counts only with the hand 15 cm from the button
TURNS = (0.0, math.pi / 2, -math.pi / 2, math.pi)     # some kitchens lay the robot down turned away from its fixture


def check(skills):
    """Fail at load, not mid-reach."""
    for task, pool in skills.items():
        ids = [s["id"] for s in pool]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{task}: duplicate skill ids")
        for s in pool:
            for k, step in enumerate(s["steps"]):
                if set(step) - KEYS or len(VERBS & set(step)) != 1:
                    raise ValueError(f"{s['id']} step {k}: unknown keys {set(step) - KEYS} or not exactly one verb")
    return skills


def load(path=SKILLS):
    out, raw = {}, json.loads(path.read_text())
    for pool in raw.values():               # "like": the motion of another skill, from another stance
        pool[:] = [{**next(o for o in pool if o["id"] == s["like"]), **s} if "like" in s else s for s in pool]
    for task, pool in check(raw).items():
        out[task] = [m for s in pool for m in ((s, dict(mirrored(s), want=s["want"] * 0.97)) if s.get("mirror") else (s,))]
    return out


class TaskRung:
    def __init__(self, ctx):
        self.ctx = ctx
        self.pool = load()
        self.servo = ManipServo(ctx.robot)
        self.events = []
        self.ledger, self.think = Ledger(), Rethink()
        self.born = None                    # {"ep", "task", "spawn"}: where this scene laid us down, kept across installs
        self.out = None                     # how a hand was reaching when the process before this one was replaced
        self.reset("episode")

    # ------------------------------------------------------------ lifecycle
    def reset(self, reason="episode"):
        if reason != "episode" and self.acting:     # a rollback puts the body back where it was: carry on from there
            self.faults += 1
            self.servo.jam = self.servo.jam or self.faults > FAULTS     # the motion itself upsets the physics: let another strategy try
            self.events.append({"name": "task.resume", "payload": {"id": self.acting, "seg": self.servo.i, "faults": self.faults}})
            self.tip = self.held = 0
            return
        self.acting = None                  # id of the skill now moving the arms
        self.tip = 0
        self.faults = 0                     # telemetry faults this attempt has lived through
        self.quiet = 0
        self.held = 0
        if reason != "episode":
            return
        self.ledger.reset()
        self.think.reset("")
        self.leaving = None                 # after a miss: 'due', then the withdraw skill now taking the hand back to the body
        self.toppling = False               # that miss was the body tipping over
        self.spawn = None                   # (x, y, heading) of the implied standing spawn
        self.centred = False                # the spawn was latched lying down, so it marks the middle of the fixture
        self.frame, self.doubt = None, 9.0  # grounded anchor, and how unsure the sighting behind it was (9: only a prior)
        self.beside = 0                     # `again` steps the anchor now stands from where it was seen
        self.held_it = False                # an attempt here got hold of something, or needed no grip
        self.fixed, self.door = None, None  # cabinet: the anchor from before the first touch, and which doors it has
        self.phase, self.look, self.look_t = "SEARCH", 0, 0
        self.near = False                   # SEARCH has stepped up to the expected stance
        self.turn, self.turns = 0, TURNS    # which way SEARCH is facing, and the order to try them in
        self.settle_for = False             # looked every way for an open drawer in vain: a nearly shut one will do
        self.front, self.far = None, {}     # metres from the spawn to the furniture ahead of it, and each way it can turn, measured once
        self.wary = False                   # probes never met it: the next anchor needs a look from both sides first
        self.retry = False                  # the last attempt missed: take a fresh sighting even while standing at the stance
        self.tried, self.touch = 0, 0.0     # attempts since the last look, learned depth correction
        self.choice, self.blocked = None, {}
        self.half = None                    # cabinet: the door the last hand may have left hanging halfway
        self.beside_us = None               # m of room to the right of a microwave's handle, once something tall was seen there
        self.missed, self.done = {}, set()  # how often each motion failed here (cabinet, microwave); cabinet: which doors of a pair a hand has pushed wide
        self.top = None                     # worktop height a sweep has felt (pick and place only)
        self.home = 0                       # side of the sink (+1 right, -1 left) the target was laid down on (pick and place only)
        self.dips = 0                       # strokes into the basin since the last sweep (pick and place only)
        self.last = None                    # the skill that just missed here: some only make sense right after another
        self.shut = []                      # places (x, y) of drawers that did not give way to a push: not the open one
        self.feeler, self.faced, self.feels = None, None, 0   # what the finger has felt of the microwave's front, and touches left in this attempt
        self.scene = None                   # where the sink is from the object (pick and place only)

    def on_result(self, r):
        if r.get("role") != "attempt" or not self._is_mine(r["id"]):
            return
        off = self.servo.offset
        self.acting = None
        if r["kept"]:
            return
        dipped = "dip" in self.skill
        self.dips = self.dips + 1 if dipped else 0
        self.tried += not dipped            # a dip says nothing about where things stand on the worktop
        if self.scene and self.scene["seen"] and not self.home:
            self.home = 1 if self.scene["gap"] > 0 else -1     # what stood nearest the front, where the target is laid down
        self.leaving, self.toppling = "due", self.tip >= TIPPING[1]
        came = self.think.miss(self.ledger.judge(r, self.servo, self.toppling, self.tick), self.frame)
        if self.think.on:
            self.events.append({"name": "task.trace", "payload": {"id": r["id"], "trace": self.ledger.trace}})
        self.choice, self.last = None, r["id"]
        if "after" in self.skill:
            self.blocked = {}                   # the second step did not do it either: the first ones get another walk
        if self.name in (BUTTON, DOOR):
            self.missed[r["id"]] = self.missed.get(r["id"], 0) + 1
            if self.name == DOOR and "after" not in self.skill and not self._drew():
                self.last = None                # the door is still shut: the second steps reach behind a door that hangs open
        self.held_it = self.held_it or not self.servo.empty
        if self.name == "OpenCabinet":
            self.missed[r["id"]] = self.missed.get(r["id"], 0) + 1
            self.done |= set(self.servo.marks)
            half = self.servo.ajar
            self.half = half if half not in self.done else None
            if any(e and e[0] == "no edge" for e in self.servo.log):        # nothing to press on under these doors: no motion that needs it will do
                for s in self.pool[self.name]:
                    if any("drag" in x for x in s["steps"]):
                        self.missed[s["id"]] = self.missed.get(s["id"], 0) + 2
            if self.door == "both" and len(self.done) > 1 or self.door != "both":
                self.done = set()                               # all pushed, yet not open: start over
        dry = self.servo.empty and not self.held_it     # no hand has had this handle yet, so it is not where we think: look again
        if self.born:
            self.born.update(last=r["id"], tried=self.tried, held=self.held_it, home=self.home)     # an install must not send us back to the first step
        felt = [e[0] for e in self.servo.log if e and e[0] in ("touch", "missed")]
        void = bool(felt) and ("touch" not in felt or len(felt) >= 3)      # only air, or pressed all around it in vain: it is not where we aimed
        if void and self.ctx.eye and self.frame:
            self.wary = True
            here = (self.frame.x, self.frame.y, self.frame.z)
            for t in self.ctx.eye.find(ANCHORS[self.name][0], near=here):
                if math.dist((t["x"], t["y"], t["z"]), here) < VOID:
                    self.ctx.eye.forget(t["id"])
        firm = self.name == "CloseDrawer" and self.toppling and self.frame and self.servo.meas[1] < BUDGED     # leaned on it and only pushed ourselves over
        if firm:
            self.shut.append((self.frame.x, self.frame.y))
        if self.name == SWEEP and not dipped:
            self.top = next((self.frame.z + e[2][2] for e in self.servo.log if e[0] == "touch"), self.top)
        if self.name == SWEEP and hasattr(self.ctx.eye, "things_moved"):
            self.ctx.eye.things_moved()
        if self.name == "OpenCabinet" and self.held_it and hasattr(self.ctx.eye, "doors_moved") and self.frame:
            self.ctx.eye.doors_moved((self.frame.x, self.frame.y, self.frame.z))
            void = void or "after" in self.skill or self.door == "both"     # a finish only fits a door left open: see how they stand first
            void = void and not self.done       # the handles have swung away with their doors: a new look finds the neighbour's
        again = next((x["again"] for x in self.skill["steps"] if "again" in x), None) if dry and self.fixed else None
        if again and self.name == DOOR and off[1] < -EARLY:
            again = ASIDE                       # a fingertip landed on the bar instead of beside it (K40): the hand stood too far left
        self.beside = (self.beside + 1) % (BESIDE + 1) if again else 0
        if self.beside:                         # the eye takes a bright door edge for the bar beside it, on every look: feel toward the bar
            f = self.frame
            dx, dy = f.turn_out(again[0], again[1])
            self.fixed = Frame(f.x + dx, f.y + dy, f.z + again[2], f.yaw)
            dry = void = False
            self.last = None                    # nothing was opened, so there is nothing for a second step to finish
            if self.born:
                self.born.update(fixed=[f.x + dx, f.y + dy, f.z + again[2], f.yaw], last=None)
        if self.tried % 3 == 0 and not self._ours() or dry:     # three misses speak against the anchor itself: forget it here and in the record
            self.fixed = None
            (self.born or {}).pop("fixed", None)
        self.events.append({"name": "task.miss", "payload": {
            "id": r["id"], "failed": r.get("failed", False), "tipping": self.tip >= TIPPING[1], "seg": self.servo.i, "log": self.servo.log[-6:],
            "offset": [round(c, 4) for c in off], "frame": self._frame_list()}})
        if self.think.on and self.name == "OpenDrawer" and not came and (base(r["id"]) == "drawer_rim" or not self.think.first):
            void = self.wary = True             # the hand came down on it or beside it and may have moved it, or it has been given up: look
        if came:                                # reach for it where the hand lost it; hundreds of old sightings of the shut drawer would say otherwise
            if self.think.out(came) > 0.02 and hasattr(self.ctx.eye, "drawer_moved"):
                self.ctx.eye.drawer_moved((self.frame.x, self.frame.y, self.frame.z))
            self.frame, self.doubt, void, dry, self.wary, self.tried = came, 0.03, False, False, False, 1
        if self.think.on and self.name == "OpenDrawer":
            self.touch = 0.0                    # each motion feels for the front itself; the finger of one says nothing about the grip of another
        elif "touch" in felt:
            self.touch = max(-0.08, min(0.08, off[1]))      # what the hand learned outlives the attempt
            if self.name == DOOR and off[1] < -EARLY:       # the eye is not that wrong about depth: the arm met something on its way
                self.touch = 0.0
        self.settle_for = False
        self.retry = not self.touch         # nothing felt: aim the next try at what the eye has learned since
        self._to("SEARCH" if self.tried % 3 == 0 or dry or void or firm or self.scene else "APPROACH")      # every third miss: look again first

    def _drew(self):
        """Did the hand that just missed get as far as pulling, with something between its fingers?"""
        pulls = [i for i, t in enumerate(self.skill["steps"]) if "arc" in t]
        late = next((e[2] for e in reversed(self.servo.log) if e and e[0] == "pull"), None)
        return bool(pulls) and self.servo.i >= pulls[0] and (late is None or late >= SHUT)

    def _ours(self):
        """A cabinet anchor a hand has held, before whose middle we were laid down. Its handles have swung away with their doors since,
        so forgetting it makes the eye take the neighbour's."""
        return bool(self.name == "OpenCabinet" and self.fixed and self.held_it and self.centred
                    and abs(self.fixed.into((*self.spawn[:2], self.fixed.z))[0]) <= WIDEST)

    def pop_events(self):
        out, self.events = self.events + self.think.pop_events(), []
        for e in out:
            if e["name"] == "task.stuck":
                e["payload"].update(self._plight())
        return out

    def _plight(self):
        """Everything a mind needs to suggest one change: the attempts, what the eye reports around, and what the body can do."""
        f = self.think.first or self.frame
        rel = lambda p: [round(v, 3) for v in f.into(p)]
        return {"tick": self.tick, "lang": self.lang, "aim_world": [round(v, 3) for v in (f.x, f.y, f.z)], "yaw": round(f.yaw, 3), "tries": [{k: v for k, v in t.items() if k not in ("was", "log", "words", "touch0")} for t in self.think.tries],
                "straight_ahead": rel(self._straight()), "seen": [[t["cls"], *rel((t["x"], t["y"], t["z"])), round(t["votes"], 1), t["doubt"]] for t in (self.ctx.eye.find(("drawer", "door", "faucet", "spout", "sink"), votes=2.0) if self.ctx.eye else ())
                                                                    if math.dist((t["x"], t["y"], t["z"]), (f.x, f.y, f.z)) < 1.3],
                "struck": self.think.struck, "motions": [s["id"] for s in self.pool[self.name]], "aim": self.think.aim, "stance": self.think.stance, "crouch": self.think.low}

    def _straight(self):
        """The point the spawn faces, at this task's usual height."""
        x, y, yaw = self.spawn
        far = (self.front or 0.48) + ANCHORS[self.name][2][1]
        return x + far * math.cos(yaw), y + far * math.sin(yaw), ANCHORS[self.name][2][2]

    # ------------------------------------------------------------ grounding
    def _to(self, phase):
        if phase != self.phase:
            self.events.append({"name": "task.phase", "payload": {"from": self.phase, "to": phase, "frame": self._frame_list(), **({"scene": self.scene} if self.scene else {})}})
        self.phase, self.look_t = phase, 0

    def _frame_list(self):
        f = self.frame
        return None if f is None else [round(v, 3) for v in (f.x, f.y, f.z, f.yaw)]

    def snapshot(self):
        """While a hand is out, also the way it took: a restart must bring it back that way, not straight down through a door."""
        busy = self.acting or self.leaving not in (None, "due")
        return {**self.born, "out": self.servo.reach()} if self.born and busy else self.born

    def restore(self, born):
        self.born = {k: v for k, v in born.items() if k != "out"}
        self.out = born.get("out")

    def hear(self, event):
        """task.spawn: the Mind restores a spawn that was lost; everything grounded from the wrong one goes."""
        if event["name"] == "task.spawn":
            self.born = event["payload"]
            self.reset("episode")
        if event["name"] == "task.advice" and self.think.on and event["payload"].get("request") == self.think.wish:
            self.think.advice(event["payload"], self.pool[self.name])
            if self.acting is None:
                self.choice = None
                if self.leaving is None:
                    self._to("SEARCH")

    def _latch_spawn(self, state):
        key = {"ep": state.get("ep"), "task": self.name}
        if not self.born or any(self.born.get(k) != v for k, v in key.items()):
            self.out = None                 # another scene: that hand is long home
        if self.born and all(self.born.get(k) == v for k, v in key.items()):
            self.spawn, self.centred, self.last = tuple(self.born["spawn"]), True, self.born.get("last")
            self.tried, self.held_it = self.born.get("tried", 0), self.born.get("held", False)
            self.home = self.born.get("home", 0)
            if self.born.get("fixed") and "tried" in self.born:
                self.fixed, self.door = Frame(*self.born["fixed"]), self.born.get("door")
            return
        b = state["body"]
        R = quat_mat(b["pelvis_quat"])
        yaw = heading(R)
        yaw = round(yaw / (math.pi / 2)) * (math.pi / 2)    # kitchens are Manhattan
        lying = self.centred = R[2][2] < 0.6
        k = LIE_BACK if lying else 0.0
        x, y, _ = b["pelvis_pos"]
        self.spawn = (x + k * math.cos(yaw), y + k * math.sin(yaw), yaw)
        if lying:                           # standing somewhere says nothing about where the scene began
            self.born = {**key, "spawn": [round(v, 4) for v in self.spawn]}

    def _prior(self, state):
        """Anchor from the spawn pose and the forward ray alone."""
        sx, sy, yaw = self.spawn
        ux, uy = math.cos(yaw), math.sin(yaw)
        d, x, y = state["derived"], *state["body"]["pelvis_pos"][:2]
        if self.front is None and self.quiet > SETTLE // 2:     # once: a goal that follows a live ray never settles
            self._survey(d["rays"], x - sx, y - sy, yaw)
        front = self.front if self.front and NEAREST < self.front < FARTHEST else 0.48
        ax, ay, az = ANCHORS[self.name][2]
        if self.name == SWEEP:
            (ax, ay), self.scene = pickplace.guess(front, self.tried)
        f = Frame.facing(sx + front * ux, sy + front * uy, az, ux, uy)
        px, py, _ = f.out((ax, ay, 0.0))
        return Frame.facing(px, py, az, ux, uy)

    def _survey(self, rays, dx, dy, yaw):
        """Furniture around the spawn from one look at the ring. Where it is in reach is where a fixture can be: face that first."""
        far = {}
        for t in TURNS:
            ux, uy = math.cos(yaw + t), math.sin(yaw + t)
            clear = rays[round((yaw + t) / (math.pi / 4)) % 8] if len(rays) == 8 else 9.0     # straight: a slanted ray hits the side counters
            far[t] = clear + dx * ux + dy * uy
        self.front, self.far = far[0.0], far
        self.turns = (0.0, *sorted(TURNS[1:], key=lambda t: far[t] if NEAREST < far[t] < FARTHEST else 9.0))

    def _seen(self, state):
        """Best detection of this task's anchor as (Frame, doubt), or None."""
        eye = self.ctx.eye
        if eye is None:
            return None
        if self.name == SWEEP:
            yaw = self.spawn[2] + self.turns[self.turn]
            got = pickplace.seen(eye, self.spawn, yaw, self.tried)
            side = self._dip_side(got)
            left = self.tried and self.home and pickplace.again(eye, self.spawn, yaw, self.tried, self.home, state["task"].get("lang", ""))
            if left:                                        # sightings start afresh after every stroke: it is where it stands now
                got = left
            elif side:
                got = pickplace.dip(eye, self.spawn, yaw, side, self.top) or got
            self.sight = got and got[2]
            return got and got[:2]
        if self.fixed:                                      # doors carry their handles away once a hand has been at them
            return self.fixed, 0.0
        cls, mates, (_, _, height) = ANCHORS[self.name]
        sx, sy, yaw = self.spawn
        yaw += self.turns[self.turn]
        ux, uy = math.cos(yaw), math.sin(yaw)
        reach = 0.25 if self.name == "CloseDrawer" else 0.7     # an open drawer sticks out toward the robot
        wide = OWN if self.name == "OpenCabinet" and self.centred and not self.turn else 0.9
        closing = self.name == "CloseDrawer"
        nearest = -0.2 if closing else 0.1                      # ... in a corner (K7) even past the spawn, beside the feet
        best, cost = None, 1e9
        if self.think.goal:
            return self.think.goal, 0.03
        spun = self.name == "OpenCabinet" and self.centred and not self.turn
        for t in eye.find(cls, votes=3.0):
            dx, dy = t["x"] - sx, t["y"] - sy
            ahead, side = dx * ux + dy * uy, dy * ux - dx * uy
            a = self._facing(t, yaw) if spun else yaw
            if abs(wrap(a - yaw)) > 0.8:                    # on another wall than the one ahead
                if self.front is None:
                    continue                                # not before we know whether there is anything ahead
                if not NEAREST < self.front < FARTHEST:     # open floor: laid down turned away from the cabinet, whose middle is still beside us (K12)
                    ahead, side = dx * math.cos(a) + dy * math.sin(a), dy * math.cos(a) - dx * math.sin(a)
            dz = abs(t["z"] - height)
            low, high = HEIGHTS.get(self.name, (height - 0.45, height + 0.45))
            again = self.think.on and self.think.gone               # the one ahead was not it: we are always laid down close by, whichever way we face
            if again and dz <= 0.45 and abs(t["z"] - self.think.gone[0][2]) < 0.1 and math.hypot(dx, dy) < 1.5 and not self.think.refused(t):
                c = math.hypot(dx, dy) + 2.0 * min(t["doubt"], 0.2) + 3.0 * (self.think.same(t) is False)
                if c < cost:
                    best, cost = t, c
                continue
            if again or not nearest < ahead < 1.6 or abs(side) > wide or not low <= t["z"] <= high:
                continue                                    # e.g. a base-cabinet door is never the wall cabinet
            if any(math.dist((t["x"], t["y"]), p) < VOID / 2 for p in self.shut):
                continue
            if any(eye.find(c) and not any(math.hypot(m["x"] - t["x"], m["y"] - t["y"]) < r for m in eye.find(c)) for c, r in mates):
                continue                                    # companions exist, but not beside this one
            if closing and not self.settle_for and self._shut(t, yaw):
                continue
            if self.think.gone and self.think.refused(t):
                continue                                    # a hand has been there in vain
            if spun and not self.near and abs(side) > WIDEST + 0.05 and not self._partner(t):
                continue                                    # too far from our middle for a single door, and no pair either: the neighbour's handle
            c = abs(side) + 0.3 * abs(ahead - reach) + 2.0 * min(t["doubt"], 0.2) + 1.5 * max(0.0, dz - 0.05)
            c += 3.0 * (self.think.same(t) is False)        # stay with what we were working on, wherever it stands now
            if c < cost:
                best, cost = t, c
        if self.think.on and self.think.gripped and self.think.first and (best is None or self.think.same(best) is False):
            return self.think.place, 0.05                   # a hand has had hold of it: a neighbour in view is no reason to go there
        stand = self._stand_in(ux, uy, yaw)
        if best is None:
            return stand
        a = self._facing(best, yaw)
        if stand and (stand[1] < best["doubt"] or math.hypot(best["x"] - stand[0].x, best["y"] - stand[0].y) > SWUNG
                      or abs(wrap(a - math.pi / 2 - stand[0].yaw)) > 0.8):
            return stand
        f = Frame.facing(best["x"], best["y"], best["z"], math.cos(a), math.sin(a))
        if self.name == "OpenCabinet":
            self.door, side = self.hinge(f)
            dx, dy = f.turn_out({"l": HANDLE, "r": -HANDLE, None: 0.0}[side], 0.0)
            f = Frame(f.x + dx, f.y + dy, f.z, f.yaw)
        if self.name == BUTTON:
            return self._button(f) or (f, best["doubt"])
        if self.name == DOOR:
            return self._bar(f), best["doubt"]
        return f, best["doubt"]

    def _bar(self, f):
        """The microwave's handle: sideways from the directions it was seen in (panel.py), depth and height as the eye has them."""
        a = f.yaw + math.pi / 2
        at = self.ctx.eye.panel(math.cos(a), math.sin(a)).place("mw_handle")
        if at is None:
            return f
        x = f.into(at[:3])[0]
        if abs(x) > SLIP:
            return f
        dx, dy = f.turn_out(x, 0.0)
        return Frame(f.x + dx, f.y + dy, f.z, f.yaw)

    def _button(self, f, deep=None):
        """The start button from the directions it was seen in (panel.py), on the wall that `f` faces -> (Frame, doubt of its depth) or None"""
        a = f.yaw + math.pi / 2
        panel = self.ctx.eye.panel(math.cos(a), math.sin(a))
        at = panel.place("mw_start", deep)
        return at and (Frame(at[0], at[1], at[2], f.yaw), panel.sharp)

    def _crowded(self):
        """How far right of the button something tall stands out, where the right elbow and hand come up (m), or None. From the waist-high ring."""
        beside, before = [], []
        ux, uy = self.frame.turn_out(0.0, 1.0)
        for x, y, c, s in self.ctx.eye.front.hits if self.ctx.eye else ():
            if c * ux + s * uy > 0.65:
                a, d, _ = self.frame.into((x, y, 0.0))
                if 0.0 < a < ELBOW:
                    beside.append((a, d))
                elif -0.5 < a < -0.05:
                    before.append(d)
        if len(before) < 5:
            return None
        front = sorted(before)[len(before) // 2]
        out = sorted(a for a, d in beside if d < front - JUTS)
        return out[1] if len(out) >= 5 else None            # the nearest but one: a single stray ray does not count

    @staticmethod
    def _squeeze(s, edge):
        """A `narrow` skill's stance is for a neighbour right at the button. With more room, stand and point less askew: `edge` m of room."""
        x, y, a = s["stance"]
        to = min(PLAIN, max(x, edge - ARM_ROOM))
        k = (PLAIN - to) / (PLAIN - x)
        steps = [dict(t, o=[t["o"][0] * k, *t["o"][1:]]) if "o" in t else t for t in s["steps"]]
        return dict(s, stance=[to, y, a * k], steps=steps)

    @staticmethod
    def _shy(s, edge, high):
        """A right-handed reach for a door with something tall beside it: stand so that the arm passes, and bring it up folded, or it catches (K19, K40)."""
        if s["side"] != "r" or [t.get("park") for t in s["steps"][:2]] != ["lift", "high"]:
            return s
        x, y, a = s["stance"]
        first, second = s["steps"][:2]
        rise = [dict(t, **{k: v for k, v in o.items() if k not in ("park", "t")}) for t, o in zip(FOLDED, (first, second, second))]
        steps = [*rise, *(dict(t, f=9.0, f_max=12) if "probe" in t else t for t in s["steps"][2:])]      # the forearm leans on the neighbour a little
        down = next((i for i in range(3, len(steps) - 1) if [t.get("park") for t in steps[i:i + 2]] == ["high", "lift"]), None)
        if down:                            # and it goes down the way it came
            steps[down:down + 2] = [dict(FOLDED[2], hand="tucked"), FOLDED[1], FOLDED[0]]
        if high:                            # stretch for the reach, or the hand ends centimetres low; let go of it when the pull begins
            n = next(i for i, t in enumerate(steps) if "arc" in t)
            steps = [dict(t, tall=0.4, lean=[0, 0.04]) if i < n and "park" not in t else dict(t, lean=[0, 0]) if i == n else t for i, t in enumerate(steps)]
        return dict(s, stance=[max(x - SIDESTEP, min(x, edge - ARM_ROOM)), y, a], steps=steps)

    def _feel(self):
        """After a touch: steps to the next place worth pressing, none once the oven runs. The hand is BACK_OFF away from the front, so a start would show."""
        f, log = self.servo.frame, self.servo.log
        hit = next((e for e in reversed(log) if e[0] in ("touch", "missed")), None)
        if self.held or self.feels <= 0 or hit is None or hit[0] == "missed":
            self.events.append({"name": "task.feel", "payload": {"at": hit and hit[2:], "started": bool(self.held), "left": self.feels}})
            return []
        self.feels -= 1
        self.astray = self.astray + 1 if math.dist(hit[2][::2], self.aim) > ASTRAY else 0
        if self.astray > 1:                 # something holds the hand off: another stance must do it (K40: the wall beside the oven)
            return []
        ux, uy = f.turn_out(0.0, 1.0)
        x, y, z = f.out(hit[2])
        self.feeler.touched(x * uy - y * ux, z, x * ux + y * uy)
        to = self.feeler.next()
        if to is None:
            return []
        deep = self.feeler.deep
        x, _, z = f.into((to[0] * uy + deep * ux, deep * uy - to[0] * ux, to[1]))
        y, self.aim = hit[2][1] - BACK_OFF, (x, z)
        self.events.append({"name": "task.feel", "payload": {"at": hit[2], "next": [round(x, 3), round(z, 3)], "left": self.feels}})
        return [{"to": [x, y, z], "t": 0.4, "need": 0.008}, {"probe": [0, 0.08, 0], "v": 0.06, "f": 5.0},
                {"by": [0, -BACK_OFF, 0], "t": 0.3, "need": 0.01, "then": True}]
    def _partner(self, t):
        """Is there a second handle right beside this one, as in the middle of a two-door cabinet?"""
        return any(0.05 < math.hypot(o["x"] - t["x"], o["y"] - t["y"]) < PAIR and abs(o["z"] - t["z"]) < 0.08 for o in self.ctx.eye.find("door", votes=3.0))

    def _dip_side(self, got):
        """Which rim of the basin to sweep again now (+1 right, -1 left, 0 none): first where the last sweep went over the rim, then the other
        one, unless the eye sees a target on the worktop. Two dips at most between sweeps."""
        if not self.last or self.dips > 1 or self.blocked.get(DIP, 0) + self.blocked.get(DIP + "_m", 0) > 1 or got and got[2]["seen"] and self.tried % 2:
            return 0
        side = -1 if self.last.endswith("_m") else 1
        return -side if self.last.startswith(DIP) else side

    def _shut(self, t, yaw):
        """Is this drawer's handle level with the deepest other handle on the same wall? Without another one to compare, nobody knows: no."""
        a = self._facing(t, yaw)
        ux, uy = math.cos(a), math.sin(a)
        deeper = [(o["x"] - t["x"]) * ux + (o["y"] - t["y"]) * uy for o in self.ctx.eye.find(("drawer", "door"), votes=3.0)
                  if o["z"] < OVERHEAD and abs(wrap(self._facing(o, yaw) - a)) < 0.1
                  and 0.15 < math.dist((o["x"], o["y"], o["z"]), (t["x"], t["y"], t["z"])) < 1.2]
        return bool(deeper) and max(deeper) < OUT

    @staticmethod
    def _facing(t, yaw):
        """The way we look when facing this sighting: against its outward normal, snapped to the room's axes. A front seen from the
        side looks turned by up to half a right angle, so it takes more than that to believe in another wall than the one we face."""
        if math.hypot(t["nx"], t["ny"]) < 0.5:
            return yaw
        a = math.atan2(-t["ny"], -t["nx"])
        return yaw if abs(wrap(a - yaw)) < ASKEW else round(a / (math.pi / 2)) * (math.pi / 2)

    def _stand_in(self, ux, uy, yaw):
        """The anchor from parts of the fixture that never move, for when the anchor itself is not where it belongs, or is only vaguely seen."""
        classes, (dx, dy, dz), more = STANDIN.get(self.name, ((), (0, 0, 0), 0))
        parts = []
        for cls in classes:
            near = [t for t in self.ctx.eye.find(cls, votes=3.0) if abs((t["y"] - self.spawn[1]) * ux - (t["x"] - self.spawn[0]) * uy) < 0.9
                    and 0.1 < (t["x"] - self.spawn[0]) * ux + (t["y"] - self.spawn[1]) * uy < 1.6]
            parts += [min(near, key=lambda t: t["doubt"])] if near else []
        if not parts:
            return None
        x, y, z = (sum(t[k] for t in parts) / len(parts) for k in "xyz")
        a = self._facing({k: sum(t[k] / t["doubt"] ** 2 for t in parts) / sum(1 / t["doubt"] ** 2 for t in parts) for k in ("nx", "ny")}, yaw)
        f = Frame.facing(x, y, z + dz, math.cos(a), math.sin(a))
        ox, oy = f.turn_out(dx, dy)
        return Frame(f.x + ox, f.y + oy, f.z, f.yaw), max(t["doubt"] for t in parts) + more

    def _take(self, seen):
        """Adopt a sighting. The sweep's scene belongs to the very sighting its frame came from."""
        self.frame, self.doubt = seen
        if self.name == SWEEP:
            self.scene = self.sight
        return self.doubt

    def _rival(self, seen):
        """The eye now prefers something else nearby (a tap's pillar for its lever). Walk on to what we chose with more certainty."""
        f, doubt = seen
        return math.hypot(f.x - self.frame.x, f.y - self.frame.y) > RIVAL[0] and doubt > RIVAL[1] * self.doubt

    # ------------------------------------------------------------ tick
    def _is_mine(self, sid):
        return any(s["id"] == sid for s in self.pool.get(getattr(self, "name", ""), ()))

    def observe(self, state):
        self.name = (state.get("task") or {}).get("name", "")
        self.tick, self.lang = state.get("tick", 0), (state.get("task") or {}).get("lang", "")
        if self.think.task != self.name:
            self.think.reset(self.name)
        if self.name not in self.pool:
            return
        if self.spawn is None:
            self._latch_spawn(state)
        d = state["derived"]
        if self.out and not d["down"]:
            self.servo.resume(self.out, state, self.ctx.senses.kin)
            self.leaving = "due"
            self.events.append({"name": "task.hand_out", "payload": {"side": self.servo.side, "way": len(self.servo.trail), "tick": state.get("tick", 0)}})
        self.out = None
        self.quiet = 0 if d["down"] or d["upright"] < 0.92 or d["min_fn"] < 40 or not self.acting and d["margin"] < 0 else self.quiet + 1
        self.held = self.held + 1 if state["task"].get("success") and state["body"].get("valid", True) else 0
        twisted = self.acting and self._hand_stalled() and abs(wrap(d["yaw"] - self.yaw0)) > self.skill.get("spin", TWIST)
        self.tip = self.tip + 1 if self.acting and self.held < SAVED and d["margin"] < TIPPING[0] else 0
        gave = self.acting and self.think.on and not self.held and self.ledger.slipped      # the hand comes back alone: no use finishing the motion
        d["task_jam"] = bool(gave or self.tip >= TIPPING[1] or self.acting and not self.held and (self.servo.jam or twisted or self.servo.done and self.after > 750))
        d["task_held"] = self.held >= HOLD      # first-true is not a hold: keep the body until the world advances
        d["task_clear"] = self.leaving is None or self.leaving != "due" and self.servo.done
        if d["down"]:
            self.acting = self.leaving = None
            return
        if self.leaving and d["task_clear"]:
            self.leaving = None
        if self.leaving:                    # the hand is still out there: no new goal, or the legs' clock runs against it
            return
        if self.acting is None and self.phase == "ACT":
            self._to("APPROACH")            # a telemetry fault dropped the attempt without a verdict: go again
        if self.acting is None and self.held == 0:
            self._ground(state)

    def _hand_stalled(self):
        """Has the tool stood still in the fixture frame over the last second? A stiff lever still creeps; a post does not."""
        self.pace.append(tuple(self.servo.meas))
        if len(self.pace) > 500:
            self.stalled = math.dist(self.pace[0], self.pace[-1]) < STALLED
            self.pace = self.pace[250:]
        return self.stalled

    def _ground(self, state):
        """Drive the perception half of the machine and publish the matching navigation goal."""
        bus, name = self.ctx.bus, self.name
        seen = self._seen(state)
        if self.phase == "SEARCH":
            if seen:
                doubt = self._take(seen)
                overhead = self.frame.z > OVERHEAD
                self._to("TRIANGULATE" if doubt > MAX_DOUBT or overhead or self.wary else "APPROACH")
                self.look = 1
            else:
                if self.quiet > SETTLE // 2 and (not (self.turn or self.near) or bus.aligned or bus.blocked):
                    self.look_t += 1                        # time only counts once we face the new way
                    high = ANCHORS[self.name][2][2] > OVERHEAD
                    shown = self.ctx.eye.look(ANCHORS[self.name][2][2] > LEAN_BACK) if self.ctx.eye and (high or self.near) else None
                else:
                    shown = None
                self.frame, self.doubt = self._prior(state), 9.0
                if shown or shown is None and self.look_t > (LOOK_TICKS if self.ctx.eye else 1):
                    self.look_t = 0
                    ahead = self.front is None or NEAREST < self.front < FARTHEST
                    if self.near and self.think.gone:           # nothing else in sight: the ones given up deserve another try
                        self.think.none_left()
                        self.near = False
                        return
                    if self.ctx.eye and not self.near and ahead and self.name != SWEEP:     # its sink may be off to the side: turn first
                        self.near = True                    # step up to where it should be before doubting the heading
                    elif self.ctx.eye and self.turn + 1 < len(self.turns):
                        self.near = self.near or not ahead  # open floor ahead: there is nothing to step up to
                        self.turn += 1                      # nothing this way: turn on the spot and look again
                    else:
                        self.turn, self.near, self.settle_for = 0, False, True
                        if self.shut and not self._seen(state):
                            self.shut = []              # every drawer in sight has been pushed in vain: one of them deserves another try
                        self._to("APPROACH")                # nothing anywhere: trust the prior, let the hand find it
                        return
                if self.turn:
                    self._search_goal()
                elif self.near:
                    high = self.frame.z > OVERHEAD      # the camera looks down: overhead things show from further back
                    self._publish("search0", LOOKS[0] if high else self._choose()["stance"], "look", 0.08, 0.12)
                return
        elif self.phase == "TRIANGULATE":
            if seen:
                doubt = self._take(seen)
                if doubt <= MAX_DOUBT and not self.wary and (self.look > 1 or self.frame.z <= OVERHEAD):
                    self._to("APPROACH")
            if self.phase == "TRIANGULATE":
                if self.look >= len(LOOKS):
                    self.wary = False
                    self._to("APPROACH")
                elif state.get("tick", 0) % 25 == 0 and not bus.aligned and self._walled(state, self.look) \
                        and any(not self._walled(state, k) for k in range(self.look + 1, len(LOOKS))):
                    self.events.append({"name": "task.look_walled", "payload": {"look": self.look, "tick": state.get("tick", 0)}})
                    self.look, self.look_t = self.look + 1, 0       # a counter stands there: do not lean on it, look from the other side
                else:
                    self._publish(f"look{self.look}", LOOKS[self.look], "look", 0.08, 0.10)
                    shown = bus.aligned and self.ctx.eye.look(self.frame.z > LEAN_BACK)
                    if bus.blocked or shown:
                        self.look, self.look_t = self.look + 1, 0
                return
        if self.phase == "APPROACH":
            if seen and (self.retry or not bus.aligned) and seen[1] <= max(MAX_DOUBT, self.doubt) and not self._rival(seen):
                f = seen[0]
                if math.hypot(f.x - self.frame.x, f.y - self.frame.y) > 0.015 or abs(f.z - self.frame.z) > 0.015:
                    self._take(seen)                        # steer on the freshest view until the stance is reached
            self.retry = self.retry and not seen
            s = self.choice = self._choose()
            if self.scene:                                  # sized for the counter as seen right now
                s = pickplace.fit(next(p for p in self.pool[name] if p["id"] == s["id"]), self.scene)
                self.choice = s
            n = self.blocked.get(s["id"], 0)
            # furniture that stopped us once will again: ask for less, the arm plans from where the body really is
            (sx, sy, sa), (ox, oy) = s["stance"], self.think.stance
            self._publish(f"{s['id']}#{n}" + (f"/{ox},{oy}" if ox or oy else ""), (sx + ox, sy + oy, sa), "stance", min(0.03 * (1 + n), 0.07), 0.06, s.get("beside", 0.0))
            if bus.blocked:
                x, y, _ = self.frame.into((*state["body"]["pelvis_pos"][:2], self.frame.z))
                beside = abs(s["stance"][0] - x) > abs(s["stance"][1] - y)      # stopped by something at the side: standing further back does not help
                for p in self.pool[name]:                   # a fresh goal id makes navigation try again
                    (px, py, pa), (qx, qy, qa) = p["stance"], s["stance"]
                    if p["id"] == s["id"] or (beside or py >= qy) and abs(px - qx) < 0.1 and abs(pa - qa) < 0.1:     # nor for another motion there, nor further in
                        self.blocked[p["id"]] = self.blocked.get(p["id"], 0) + 1
                self.choice = None
                if not self._choose().get("corner"):        # a corner stance is right where we were stopped
                    self._to("BACKOFF")                     # pushing on the same spot never frees a caught limb
        if self.phase == "BACKOFF":
            n = sum(self.blocked.values())
            self._publish(f"back{n}", LOOKS[(n - 1) % len(LOOKS)], "look", 0.10, 0.15)
            if bus.aligned or bus.blocked:
                self._to("APPROACH")

    def _walled(self, state, k):
        """Is viewpoint k known to be inside furniture, or behind it?"""
        obs = self.ctx.obstacles
        return obs is not None and obs.walled(state["body"]["pelvis_pos"][:2], self.frame.pose_out(LOOKS[k])[:2])

    def _search_goal(self):
        x, y, yaw = self.spawn
        t = self.turns[self.turn]
        a, back = wrap(yaw + t), 0.0
        overhead = ANCHORS[self.name][2][2] > OVERHEAD
        if self.far and (overhead or self.name == "CloseDrawer"):   # the camera looks down: overhead things show from a look's distance only
            room = next(d for u, d in self.far.items() if abs(wrap(u - t - math.pi)) < 0.1) - ROOM
            back = max(0.0, min(-LOOKS[0][1] - ANCHORS[self.name][2][1] - self.far[t] if overhead else CLEAR, room))    # an open drawer fills the spot we would turn on
        self.ctx.bus.publish(NavGoal(f"{self.name}/search{self.turn}", round(x - back * math.cos(a), 3), round(y - back * math.sin(a), 3),
                                     round(a, 4), 0.15 if back < 0.15 else 0.08, 0.15, "look"))

    def hinge(self, f):
        """(which doors there are: 'l' or 'r' for a single one hinged there, 'both', or None when nothing tells; the hinge side of
        the door whose handle sits at `f`). A handle sits opposite its hinge, so in a pair the two meet in the middle."""
        mid = f.into((*self.spawn[:2], f.z))[0] if self.centred else None   # we are laid down before the middle of the cabinet (+ = right of the handle)
        if mid is None or abs(mid) > WIDEST or abs(mid) <= SINGLE:      # or beside it: no single door is that wide, so ask for the partner
            for t in self.ctx.eye.find("door", votes=3.0) if self.ctx.eye else ():
                x, y, z = f.into((t["x"], t["y"], t["z"]))
                if 0.05 < abs(x) < PAIR and abs(y) < 0.08 and abs(z) < 0.08:
                    return "both", "lr"[x < 0]              # the partner's handle is on the side away from the hinge
        if mid is None:
            return None, None
        side = "lr"[(mid > 0) == (abs(mid) > SINGLE)]
        return (side if abs(mid) > SINGLE else "both"), side

    def _choose(self):
        """The strategy worth walking to. Hysteresis comes from keeping the current choice until it fails."""
        if self.choice is not None and (not self.scene or self.choice["side"] == pickplace.hand(self.scene) and all((k in self.choice) == (k in self.scene) for k in ("dip", "drag"))):
            return self.choice
        trust, pool = self.ctx.loop.trust, self.think.allowed(self.pool[self.name], self.frame)
        if self.scene:                                      # the hand pushes toward the sink
            pool = [s for s in pool if s["side"] == pickplace.hand(self.scene) and all((k in s) == (k in self.scene) for k in ("dip", "drag"))] \
                or [s for s in pool if s["side"] == pickplace.hand(self.scene) and "dip" not in s and "drag" not in s] or pool
        edge = self._crowded() if self.name in (BUTTON, DOOR) else None
        if self.name == DOOR:                               # the ring does not show it from everywhere: once seen, it stays
            edge = self.beside_us = self.beside_us if edge is None else edge
        if edge is not None and self.name == DOOR:
            pool = [self._shy(s, edge, self.frame.z > TIPTOE) for s in pool]
        elif edge is not None:
            pool = [self._squeeze(s, edge) for s in pool if s.get("narrow")] or pool
        if self.name == "OpenCabinet":
            doors = self.ctx.eye.leaves(self.frame, HANDLE) if self.ctx.eye and hasattr(self.ctx.eye, "leaves") else {}
            here = {"l", "r"} if self.door == "both" else {self.door} if self.door else {"l", "r"}
            ajar = {x for x in here if doors.get(x) == "open" or x == self.half and doors.get(x) != "shut"} - self.done
            if ajar and self.last:                          # a door left hanging halfway wants only the push from inside; a hand that let go may have left it so
                pool = [s for s in pool if s.get("ajar") in ajar and self.missed.get(s["id"], 0) < 2] or [s for s in pool if "ajar" not in s]
            else:
                pool = [s for s in pool if "ajar" not in s]
            if self.done and self.door == "both":           # one of the pair stands open: the other door's own motions
                return max([s for s in pool if s["hinge"] in "lr" and s["hinge"] not in self.done] or pool, key=self._worth)
            if not all("ajar" in s for s in pool):
                pool = [s for s in pool if s["hinge"] == self.door] or pool     # a door only opens about its own hinge
        # a cabinet in a corner leaves no room straight before a handle on its corner side: a stance toward the hinge ("corner") is only
        # for when every straight one was blocked, and only when the door tells which way that is; blocked too, the two take turns
        plain = [s for s in pool if not s.get("corner")]
        corner = [s for s in pool if s.get("corner") and s["hinge"] == self.door]
        stuck = lambda some: min((self.blocked.get(s["id"], 0) for s in some), default=0)
        pool = corner if corner and (not plain or stuck(plain) > 0 and stuck(corner) <= stuck(plain)) else plain
        # a second step ("after": ids) follows the miss of a first step, or takes over when none of them can be walked to
        # (an oven door hanging open where they stand); it is never tried cold, whatever its trust says
        pool = [s for s in pool if "after" in s and (self.last in s["after"] or all(map(self.blocked.get, s["after"]))) and self.blocked.get(s["id"], 0) < 2] \
            or [s for s in pool if "after" not in s] or pool
        # the motion that just missed here would meet the same thing in the same place: any other one goes first
        return max(pool, key=self._worth)

    def _worth(self, s):
        return s["want"] * self.ctx.loop.trust(s["id"]) * 0.5 ** (self.blocked.get(s["id"], 0) + 2 * (s["id"] == self.last) + self.missed.get(s["id"], 0))

    def _publish(self, tag, stance, mode, pos_tol, yaw_tol, slack=0.0):
        x, y, yaw = self.frame.pose_out(stance)
        g = self.ctx.bus.goal
        near, turn = VIEW_SLACK if tag.startswith("look") else (0.012, 0.03)
        if g is not None and g.goal_id == f"{self.name}/{tag}" and math.hypot(g.x - x, g.y - y) < near \
                and abs(wrap(g.yaw - yaw)) < turn:
            return                                          # percept jitter must not restart the walk
        self.ctx.bus.publish(NavGoal(f"{self.name}/{tag}", round(x, 3), round(y, 3), round(yaw, 4), pos_tol, yaw_tol, mode, slack))

    def propose(self, state):
        if self.name not in self.pool or state["derived"]["down"] or self.ctx.balance is None:
            return None
        s = self.choice
        if self.leaving:
            return {"withdraw": self._withdraw(state)}
        if self.acting is None:
            if self.phase != "APPROACH" or s is None or not self.ctx.bus.aligned or self.quiet < SETTLE:
                return None
            self._begin(s, state)
        return {self.acting: self._bet(state)}

    def _begin(self, s, state):
        f = self.frame
        if self.think.on:
            self.think.begin(f)
        dx, dy = f.turn_out(0.0, self.touch)
        self.frame = Frame(f.x + dx, f.y + dy, f.z, f.yaw)
        self.touch = 0.0
        if self.name == BUTTON and self.ctx.eye:
            if self.frame.z > TIPTOE:       # stretch before reaching, or the finger ends centimetres low
                s = dict(s, steps=[dict(t, **s["stretch"]) if "o" in t else t for t in s["steps"]])
            f, self.feels, self.astray, self.aim = self.frame, FEELS, 0, (0.0, 0.0)
            now = self._button(f)
            if now and math.hypot(now[0].x - f.x, now[0].y - f.y) < RIVAL[0]:      # the walk here showed it from more sides
                f = self.frame = now[0]
            ux, uy = f.turn_out(0.0, 1.0)
            if self.feeler is None or self.faced != f.yaw:     # what was felt holds for one front only
                self.faced = f.yaw

                def eye_place(deep, eye=self.ctx.eye):
                    p = eye.panel(ux, uy).place("mw_start", deep)
                    return p and (p[0] * uy - p[1] * ux, p[2], p[3])
                self.feeler = Feeler(eye_place)
        self.fixed = self.frame if self.name in HINGED else None
        if self.fixed and self.born:
            f = self.frame
            self.born = {**self.born, "fixed": [f.x, f.y, f.z, f.yaw], "door": self.door, "tried": self.tried}
        self.acting, self.after, self.skill, self.yaw0 = s["id"], 0, s, state["derived"]["yaw"]
        self.pace, self.stalled, self.faults = [], False, 0
        self.servo.then = self._feel if self.feeler else None
        self.servo.start(self.think.eased(s), self.think.nudged(self.frame, "out" in s) if self.think.on else self.frame, state, self.ctx.senses.kin)
        self.ledger.begin(s, self.frame, self.tick)
        self._to("ACT")

    def _withdraw(self, state):
        """A missed reach ends with the arm folded, on feet that stay put. Tipping, the learned legs may step to catch it."""
        if self.leaving == "due":
            self.leaving = self.servo.way_out()
            self.servo.start(self.leaving, self.servo.frame, state, self.ctx.senses.kin)
        if self.held >= FREEZE:
            self.servo.freeze(state)
        cmd = self.servo.step(state, self.ctx.senses.kin)
        secs = sum(x["t"] + x.get("wait", 0.0) for x in self.leaving["steps"])
        return {"act": self._with_legs(state, cmd, steps=self.toppling), "expect": {"derived.task_clear": True}, "fail": {"derived.down": True},
                "within": int((secs + 2.0) / DT), "want": 0.9, "tier": REACHING, "role": "withdraw"}

    def _bet(self, state):
        if self.held >= FREEZE:
            self.servo.freeze(state)
        elif self.held == 0:
            self.servo.thaw()               # it slipped back: finish the motion instead of guarding a loss
        cmd = self.servo.step(state, self.ctx.senses.kin)
        self.ledger.tick(self.servo)
        self.after = self.after + 1 if self.servo.done else 0
        act = self._with_legs(state, cmd)
        secs = sum(x.get("t", x.get("hold", 0.0)) + x.get("wait", 0.6)
                   + (math.dist(x["probe"], (0, 0, 0)) / x.get("v", 0.06) if "probe" in x else 0.0)
                   + ((x.get("tries", 0) + 1) * (x["t"] + 6.0) if "drag" in x else 0.0) for x in self.skill["steps"])
        return {"act": act, "expect": {"derived.task_held": True}, "fail": {"derived.down": True, "derived.task_jam": True},
                "within": max(800, int((secs + 3.0 + self.skill.get("extra", 0.0)) / DT) + 2 * HOLD), "want": self.skill["want"], "tier": REACHING, "role": "attempt"}

    def _with_legs(self, state, cmd, steps=False):
        """Legs from the balance module around our upper body; joint targets stay limit-safe."""
        up, dh, plant = cmd["q"][12:29], self.servo.h - 0.76, None if steps else self.ctx.plant
        q, kp, kd = plant.stand(state, up, dh, self.servo.lean[1], self.servo.bow, self.servo.tall, -self.servo.lean[0]) if plant else self.ctx.balance.stand(state, up, dh)
        for j in range(12):
            cmd["q"][j], cmd["kp"][j], cmd["kd"][j] = q[j], kp[j], kd[j]
        m = state["motors"]
        act = self.ctx.robot.act(cmd["q"], cmd["kp"], cmd["kd"], m["q"], m["dq"])
        act["tau"] = [round(t, 3) for t in cmd["tau"]]
        return act
