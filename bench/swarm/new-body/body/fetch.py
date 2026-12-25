"""Pick a loose thing up from a worktop and let it go somewhere else, on planted legs. Its shape need not be known.

    f = Fetch(fixture, place, bin_at, top, side, spec)  # places as (right, depth) in the fixture frame, metres; place may be 4 cm wrong
    command = f.tick(ctx)                               # every tick while f.status == "busy"; then "done" or "failed", see f.why
    f.at                                                # where the thing was seen last, same frame, or None

Entry: planted feet, standing still at stance(place, bin_at), pelvis about 0.25 m before the edge, arms anywhere in front of or beside the body.
Exit, also after a failure: standing on the same feet, balanced, both arms hanging, hands empty and open. home() asks for that exit early.
It is handed a place; it never asks the eye or the scene. Its only own sense is the wrist camera of the working hand, and touch.
After a drop or an empty grip the hand goes up and looks again, wider, and the new place is used. Without the camera the told place counts.
arms.py and hands.py work in their own frame: x into the fixture, y left, floor below the worktop's front edge.
"""
import math

import numpy as np

import robot_core as core
from arms import ARM, DT, FOLD, SIGN, Arms, Tree
from hands import PAD, REACH, TILT, WIDEST, Hand, Thing, drop, grip_point, jaw, top_down
from measure import level, measure

# ---- the contract of each phase, in the words of contract.py. Ticks of 2 ms. soft: the errand repairs it itself, by looking and trying again
PHASES = {
    "out":   {"expect": {"clear": True}, "within": 3000},                                               # the hand is up and over the edge
    "look":  {"expect": {"seen": True, "fits": True, "near": True}, "within": 7000, "soft": True},
    "hover": {"expect": {"beside": True}, "within": 3500, "soft": True},
    "down":  {"expect": {"there": True, "low": True}, "within": 3500, "soft": True},
    "close": {"expect": {"held": True}, "within": 2500, "soft": True},
    "carry": {"expect": {"let_go": True}, "until": {"lost": True}, "within": 4500, "soft": True},
    "home":  {"expect": {"hangs": True}, "within": 4000},
}
VOID = {"down": True}        # a fall says nothing about any phase
for _p in PHASES.values():
    _p["void"] = VOID
# fact -> (number it is judged by, at least or at most, limit)
LIMITS = {
    "seen": ("points", ">=", 14),            # points of the thing in the cloud
    "fits": ("width", "<=", 0.085),          # m; wider does not go between the jaws
    "near": ("strain", "<=", 0.45),          # m the arm must stretch; grasps up to 0.39 are good, beyond 0.45 none came near
    "beside": ("off", "<=", 0.060),          # m from the place above the thing before going down; the rest is made up on the way
    "there": ("off", "<=", 0.035),           # m beside the goal at the bottom
    "low": ("above", "<=", 0.025),           # m above it; more, and the hand stands on the thing
    "held": ("grip", ">=", 1),               # hands.py: pressure on both sides, or jaws held apart
}
PATIENCE = 60                # ticks the hand must feel empty on the way before the thing counts as lost
TRIES = 3                                               # grasps in one errand, each after a new look

# ---- numbers
SPEED = {"up": 0.30, "over": 0.90, "low": 0.35}      # m/s on the way. Quick on purpose: a held thing creeps out of the grip, and squeezing harder does not stop it
OUT = {"r": np.array((1.05, -0.30, 0.0, -0.95, 0.0, -0.6, 0.0)), "l": np.array((1.05, 0.30, 0.0, -0.95, 0.0, -0.6, 0.0))}      # elbow behind: past the edge
# Between the worktop and FOLD the elbow goes round the side, lifted: straight back, the upper arm hit the counter's front
AROUND = {"r": np.array((0.0, -1.1, 0.0, -1.0, 0.0, -0.6, 0.0)), "l": np.array((0.0, 1.1, 0.0, -1.0, 0.0, -0.6, 0.0))}
# From OUT the forearm is let down behind the hip first; straight to HANG the hand scraped the counter's front and stuck
BEHIND = {"r": np.array((1.05, -0.45, 0.0, 0.90, 0.0, 0.0, 0.0)), "l": np.array((1.05, 0.45, 0.0, 0.90, 0.0, 0.0, 0.0))}
HANG = {"r": np.array((0.45, -0.26, 0.0, 1.15, 0.0, 0.0, 0.0)), "l": np.array((0.45, 0.26, 0.0, 1.15, 0.0, 0.0, 0.0))}
BESIDE = 0.24                # rad off the middle of the picture, to the palm's side: the own thumb and fingers fill the other half
FIRST = (0.30, 0.95, 0.0), (0.36, 0.80, 0.35), (0.36, 1.1, -0.35)      # views: metres away, rad steep, rad turned inward
AGAIN = (0.36, 1.0, 0.0), (0.40, 0.8, 0.4), (0.40, 0.9, -0.4)
OVER = 0.30, 0.95, 0.40      # the second look at a thing that was found, because one side hides the other
NEAR, WIDE = 0.09, 0.20      # m round the told place that is searched: at first, and after it was touched
CARRY, LOW = 0.09, 0.03      # m between the thing's foot and the worktop on the way, and when it is let go
DEEP = 0.010                 # m the grip point ends above the worktop with a low thing. Held at 15 mm or more, most crept out on the way
FAR = 0.42                   # deeper than this no grasp from above works
OUTWARD = (0.15, 0.22, 0.32), (0.26, 0.22, 0.12)        # a thing this deep is best this far outside the robot's middle
TURN = (0.0, 0.10, 0.30), (-1.0, -0.2, 0.9)             # m across the body -> least heading of the hand there. No more than needed: long things turn out of the grip
DEEPER = 0.30, 0.03          # things deeper than this get the body this much forward over its feet
BACK = -0.01                 # m, how far the body leans back while the arm comes home past the counter
LEAN = 0.05                  # m the weight stays inside the middle of either foot when the body shifts sideways
LEAN_MOST = 0.07             # m; with 0.12 it fell once
ACROSS_MOST, CLEAR = 0.42, 0.16      # a bin further across than this is out of reach; a thing put down on the way goes this far beside it, clear of the rim
ACROSS = 0.33                # the hand gets this far across the body with a thing in it


def stance(thing, bin_at):
    """Where the robot's middle should be, to the right along the front edge, and the arm to use (1 right, 0 left)."""
    away = thing[0] - bin_at[0]
    return thing[0] - math.copysign(outward(thing[1], abs(away)), away), int(away > 0)


def outward(depth, away):
    """How far outside the robot's middle a thing should be: deep ones less, as the arm is short; but the bin, `away` further in, must stay in reach."""
    return min(max(float(np.interp(depth, *OUTWARD)), away - ACROSS - LEAN_MOST), OUTWARD[1][0])     # on the way over the body leans along


def reachable(thing):
    return 0.03 < thing[1] < FAR


def tree(spec):
    """The body's own link table in the form arms.py wants, so that both speak of the same robot."""
    axes, links = np.eye(3), []
    for i, (parent, pos, rot, axis, mass, com) in enumerate(core.TREE):
        links.append({"parent": parent - 1, "pos": pos, "rot": np.reshape(rot or np.eye(3), (3, 3)).tolist(), "axis": axes[axis].tolist(), "mass": mass, "com": com,
                      "range": [0, 0] if i == 0 else [float(spec.q_min[i - 1]), float(spec.q_max[i - 1])]})
    return Tree(table={"pelvis": {"mass": links[0]["mass"], "com": links[0]["com"]}, "links": links[1:]})


class Fetch(Hand):
    def __init__(self, fixture, place, bin_at, top, side, spec, nav=None, others=()):
        super().__init__(Arms(tree(spec), far=True), "r" if side else "l")
        self.fix, self.nav, self.arm, self.told_of = fixture, nav, side, 0
        self.told, self.bin, self.base = self.into(place), self.into(bin_at), float(top)
        self.avoid = [self.into(o) for o in others]             # places of other loose things
        self.known, self.measured = {}, {}
        self.other, self.why, self.at, self.stage, self.began = "l" if side else "r", "", None, "out", None
        self.short = False                                   # it was put down on the worktop on purpose
        self.dropped_in = False                              # it was let go over the bin
        self.tilt, self.point, self.harder, self.lift = TILT, tuple(grip_point(TILT)), 1.0, 0.0
        self.a.worktop = self.base
        self.status, self.plan = "busy", self._errand()

    @staticmethod
    def into(p):
        return np.array((p[1], -p[0]), float)

    @staticmethod
    def back(p):
        return [round(float(-p[1]), 3), round(float(p[0]), 3)]

    # ---- the contract
    def facts(self):
        return self.known

    def numbers(self):
        return self.measured

    @property
    def phase(self):
        return self.stage

    def _enter(self, stage):
        self.stage, self.began, self.known, self.measured = stage, self.t, {}, {}

    def _ends(self, **numbers):
        """A phase is over: judge its numbers against LIMITS. A breach is one log line with the phase and all of them. Leaves the facts standing for a tick."""
        self.measured = numbers
        rules = {f: LIMITS[f] for f in PHASES[self.stage]["expect"] if f in LIMITS}
        self.known = {f: numbers[n] >= v if sign == ">=" else numbers[n] <= v for f, (n, sign, v) in rules.items()}
        bad = [f"{n} {numbers[n]:.3g}, not {sign} {v}" for f, (n, sign, v) in rules.items() if not self.known[f]]
        if bad:
            self._breach(bad[0], **numbers)
        yield
        return not bad

    def _breach(self, what, **numbers):
        self.why = f"{self.stage}: {what}"
        self.say("breach", phase=self.stage, why=what, **numbers)

    # ---- one tick: the state goes into the fixture's frame, the command needs no change
    def tick(self, ctx):
        s, c, n = ctx.s, math.cos(self.fix.yaw), math.sin(self.fix.yaw)
        dx, dy = s.pos[0] - self.fix.x, s.pos[1] - self.fix.y
        w, x, y, z = s.quat
        h, k = math.cos(-0.5 * self.fix.yaw), math.sin(-0.5 * self.fix.yaw)
        b = ctx.state["body"]
        state = {"tick": s.tick, "motors": ctx.state["motors"], "senses": ctx.state.get("senses", {}),
                 "body": {"pelvis_pos": (c * dx + n * dy, c * dy - n * dx, s.pos[2]), "pelvis_quat": (h * w - k * z, h * x - k * y, h * y + k * x, h * z + k * w),
                          "pelvis_vel": (c * s.vel[0] + n * s.vel[1], c * s.vel[1] - n * s.vel[0], s.vel[2]), "foot_fn": b["foot_fn"]}}
        if self.began is not None and self.status == "busy" and s.tick - self.began >= PHASES[self.stage]["within"]:
            self._breach("time", off=float(np.linalg.norm(self.a.lag(self.side))))
            if self.stage == "home":                         # the arm is stuck on the way: leave it to whoever stands next
                self.status, self.plan = "failed", None
            else:
                self.plan = self._home()
        super().tick(state)
        for e in self.log[self.told_of:]:
            ctx.tell("fetch." + e["what"].replace(" ", "_"), **{k: v for k, v in e.items() if k not in ("what", "t")})
        self.told_of = len(self.log)
        if self.nav:                                         # whoever stands next starts from the feet and arms as they are
            self.nav.last_stand, self.nav.last_arms = s.tick, None
            self.nav.stance.reset()
        return self.a.tick(state)

    # ---- the face of tasks.Hand
    @property
    def todo(self):
        return [] if self.done else [self.stage]

    @property
    def done(self):
        return self.status != "busy"

    @property
    def failed(self):
        return self.why if self.status == "failed" else ""

    @property
    def nearer(self):
        """It lies at least 15 cm nearer the bin than before, by its last known place: fetching again from a new stance is worth it."""
        return self.at is not None and abs(self.into(self.at)[1] - self.bin[1]) < abs(self.told[1] - self.bin[1]) - 0.15

    def home(self, s):
        """Give up whatever it is and come home. Done when the arm hangs again."""
        if self.stage != "home":
            self.status, self.why, self.plan = "busy", self.why or "called home", self._home()
        return self

    # ---- looking
    def _view(self, near, high, far, steep, turn=0.0):
        """Hand pose that has the point `high` metres over `near` in the middle of the picture, `far` metres away, `steep` radians above."""
        shoulder = np.array((self.a.meas.p[0], self.a.meas.p[1] - 0.20 * self.s))
        az = math.atan2(*(near - shoulder)[::-1]) + turn * self.s
        d = np.array((math.cos(steep) * math.cos(az), math.cos(steep) * math.sin(az), -math.sin(steep)))
        x = np.cross((0.0, 0.0, 1.0), -d)
        x /= np.linalg.norm(x)
        c, n = math.cos(BESIDE), -self.s * math.sin(BESIDE)
        R = np.stack((x, np.cross(-d, x), -d), 1) @ np.array(((c, 0, n), (0, 1, 0), (-n, 0, c))) @ self.eye.R.T
        return np.array((*near, self.base + high)) - far * d - R @ self.eye.p, R

    def _shoot(self, near, high, view):
        """Go there, take two pictures. -> points without the own fingers."""
        p, R = self._view(near, high, *view)
        self.point = (0.0, 0.0, 0.0)
        self.shape(np.zeros(7))
        self._go(p, R, speed=0.5)
        yield from self._arrive(3.0, 0.02)
        yield from self._wait(0.1)
        clouds, self.looking = [], True
        for _ in range(int(0.7 / DT)):
            c = self.eye.cloud(self.senses, self.past)
            if c is not None:
                H = c[1] * (1, self.s, 1)
                clouds.append(c[0][~((H[:, 0] < 0.23) & (H[:, 2] > -0.045))])
            if len(clouds) >= 2:
                break
            yield
        self.looking = False
        P = np.concatenate(clouds) if clouds else np.zeros((0, 3))
        return P[np.hypot(P[:, 0] - near[0], P[:, 1] - near[1]) < 0.35]

    def _find(self, near, radius, views):
        """Look from a few places until the thing is seen, then once more from above. -> Thing or None. Corrects the worktop's height."""
        for view in views:
            P = yield from self._shoot(near, 0.03, view)
            base = level(P, self.base)
            t = measure(P, near, base, self.side, radius, self.a.meas.p, self.avoid)
            if t is None:
                self.say("not seen", points=len(P), near=self.back(near))
                continue
            self.base = self.a.worktop = base
            Q = yield from self._shoot(t.xy, 2 * t.half, OVER)
            t = measure(np.concatenate((P, Q)), t.xy, base, self.side, 0.08, self.a.meas.p, self.avoid) or t
            self.at = self.back(t.xy)
            self.say("found", at=self.at, moved=np.linalg.norm(t.xy - near), width=t.width, long=2 * t.parts[0][1][1], high=2 * t.half, deep=t.deep, yaw=t.yaw,
                     strain=t.strain, pelvis=self.back(self.a.meas.p), points=t.points, base=base)
            return t
        return None

    # ---- the whole errand
    def _errand(self):
        a = self.a
        while a.meas is None:
            yield
        a.pose(self.other, HANG[self.other])
        self._enter("out")
        self.shape(np.zeros(7))
        ready = {self.side: FOLD[self.side] + (0.40, 0, 0, 0, 0, 0, 0)}
        yield from self._poses(BEHIND, OUT, ready)           # elbow kept back: by FOLD, 18 cm before the edge, a finger caught under the counter and it fell, twice
        self._lean(self.told)                                # only now: see _fold
        self.known = {"clear": True}
        yield
        near, radius, views = self.told, NEAR, FIRST
        for n in range(TRIES):
            self._enter("look")
            self.slips, self.gone = 0, 0
            self.say("try", n=n)
            if self.eye.key in self.senses:
                t = yield from self._find(near, radius, views)
                if not (yield from self._ends(points=t.points if t else 0, width=t.width if t else 0.0, strain=float(t.strain) if t else 0.0)):
                    break
            else:
                t = Thing("guess", [("box", (0.03, 0.04, 0.03), (0, 0, 0))], 0.03, near + (0 if n == 0 else self._search(n)), 0.0)
                t.deep = 0.06
            self.thing, self.seen, near = t, self.eye.key in self.senses, t.xy
            if (yield from self._take(t)):
                self._enter("carry")
                if (yield from self._carry(t)):
                    self.at = self.back(self.dropped)
                    self.dropped_in = not self.short
                    if self.short:
                        self.why = "put down nearer"
                        break
                    self.status, self.why = "done", ""
                    break
                near = a.where(self.side, self.point)[0][:2]                # it fell from here
                self.at = self.back(near)
                self.harder *= 1.2
            radius, views = WIDE, AGAIN
            self.shape(jaw(WIDEST, self.tilt, side=self.side))
            yield from self._wait(0.3)
        yield from self._home()

    def _room(self):
        """Metres the body may shift to either side."""
        a = self.a
        return min(max(0.5 * abs((a.Yaw.T @ (a.feet[0][0] - a.feet[1][0]))[1]) - LEAN, 0.0), LEAN_MOST)

    def _lean(self, thing):
        """Shift the body over its feet towards where stance() wanted it: the walk ends up to 8 cm off, and those are the ones the arm lacks."""
        a, room = self.a, self._room()
        out = -self.s * (thing[1] - a.meas.p[1])
        want = outward(thing[0], abs(thing[1] - self.bin[1]))
        a.lean[0] = DEEPER[1] if thing[0] > DEEPER[0] else 0.0
        a.lean[1] = min(max(a.lean[1] - self.s * (out - want), -room), room)
        self.say("stands", out=out, wanted=want, before=-a.meas.p[0], lean=a.lean[1])

    def _poses(self, *poses):
        for q in poses:
            self.a.pose(self.side, q[self.side], 2.2)
            while self.a.moving(self.side):
                yield

    def _fold(self):
        """Stand upright first, the hand waiting over the worktop: folded while leaning, the upper arm pushed off the counter's front, and twice it fell."""
        self.a.lean[:] = BACK, 0.0
        while np.abs(self.a.lean_now - self.a.lean).max() > 0.02:
            yield
        q = AROUND[self.side].copy()
        for pitch in (float(np.clip(self.a.q[ARM[self.side][0]], -2.0, 0.0)), 0.25):
            q[0] = pitch
            yield from self._poses({self.side: q.copy()})
        yield from self._poses(FOLD)

    def _home(self):
        """Up, back over the edge, fold, hang down."""
        a, came = self.a, self.status
        self.status = "busy"
        while a.meas is None:
            yield
        self._enter("home")
        self.shape(np.zeros(7))
        p, R = a.where(self.side, self.point)
        self._go((p[0], p[1], max(p[2], self.base + 0.24)), R, speed=0.6)
        while a.moving(self.side):
            yield
        yield from self._fold()
        yield from self._poses(OUT, BEHIND, HANG)
        self.known = {"hangs": True}
        yield
        self.status = "done" if came == "done" else "failed"

    def _take(self, t):
        """From above, across the narrow way. Fingertips to the worktop, or a finger's length down beside something tall."""
        a, base = self.a, self.base
        R, self.tilt, self.point = top_down(t.yaw, self.side), TILT, tuple(grip_point(TILT))
        free = min(t.width + 0.030, WIDEST)
        self.shape(jaw(free, self.tilt, side=self.side))
        tip, tall = REACH - PAD, 2 * t.half
        self._enter("hover")
        self._go((*t.xy, base + tall + 0.075), R, speed=0.45)
        yield from self._arrive(3.0, 0.005)
        if not (yield from self._ends(off=float(np.linalg.norm(a.lag(self.side)[:2])))):
            leant = a.lean.copy()                            # the arm has folded itself into a corner: start again from the shoulder
            yield from self._fold()
            a.lean[:] = leant
            return False
        self._enter("down")
        zero, low = a.force[self.side][2], base + max(tall - t.deep, 0.0) + tip
        floor = tall <= t.deep + 0.005
        self._go((*t.xy, low - (0.025 if floor else 0.0)), R, speed=0.16)
        hit = yield from self._guarded(lambda: a.force[self.side][2] - zero > 5.0 and a.lag(self.side)[2] < -0.008)
        if not hit:
            yield from self._arrive(0.3, 0.005)
        z, lag = a.where(self.side, self.point)[0][2], a.lag(self.side)
        self.say("down", hit=hit, z=z - base, off=float(np.linalg.norm(lag[:2])), force=float(a.force[self.side][2] - zero))
        if not (yield from self._ends(above=float(z - low), off=float(np.linalg.norm(lag[:2])))):
            return False                                     # stands on the thing, or did not get there
        self._enter("close")
        flat = tall < 0.025
        self.curl = 0.35 if flat else 0.08
        if floor:
            room = max(drop(free, t.width, self.tilt), 0.0)
            z = min(z, base + DEEP)                          # stopped early by a finger on the thing: press on while the jaws close
            self._go((*t.xy, z + room + (0.0 if flat else 0.004)), R, seconds=0.25)
            yield from self._arrive(0.4, 0.003)
        held = yield from self._close()
        return (yield from self._ends(grip=int(held), width=self.width(), thumb=float(self.touch.thumb), fingers=float(self.touch.fingers)))

    def _carry(self, t):
        """Up, over the basin, down a little, open. -> whether it was still in the hand when the hand opened."""
        a = self.a
        self.slow = self.quick
        p, R = a.where(self.side, self.point, "cmd")
        grip = p[2] - self.base                              # the thing's foot hangs this far below the grip point
        up, over, low = self.base + grip + CARRY, self.bin, LOW
        need = (over[1] - a.meas.p[1]) * self.s - ACROSS
        if need > 0.0:                                       # the body comes along
            room = self._room()
            a.lean[1] = min(max(a.lean[1] + self.s * need, -room), room)
        short = need + ACROSS - ACROSS_MOST
        self.short = short > 0.0
        if self.short:                                      # no stance reaches both: put it down beside the basin, on the worktop, and fetch it from there
            over, low = over - (0.0, self.s * max(short, CLEAR)), 0.005
        across = (over[1] - a.sole[1]) * self.s              # an arm reaches across the body only with the hand turned in
        turned = top_down(self.s * min(max(t.yaw * self.s, float(np.interp(across, *TURN))), 1.0), self.side)
        for leg, goal, R in (("up", (p[0], p[1], up), R), ("over", (*over, up), turned), ("low", (*over, self.base + grip + low), turned)):
            self._go(goal, R, speed=SPEED[leg])
            until = self.t + (1000 if leg == "over" and need > 0.0 else 0)
            while a.moving(self.side) or self.t < until and np.linalg.norm(a.lag(self.side)[:2]) > 0.04:
                self._regulate(True)
                self.gone = 0 if self._full()[0] else self.gone + 1
                if self.gone > PATIENCE:
                    a.halt(self.side)
                    self.known, self.measured = {"lost": True}, {"leg": leg, "width": self.width(), "slips": self.slips}
                    self._breach("lost on the way", at=self.back(a.where(self.side, self.point)[0]), **self.measured)
                    yield
                    return False
                yield
        self.dropped = a.where(self.side, self.point)[0]
        self.say("let go", short=self.short, at=self.back(self.dropped), bin=self.back(over), width=self.width())
        self.shape(jaw(WIDEST, self.tilt, side=self.side), rate=6.0)
        yield from self._wait(0.35)
        self.known = {"let_go": True}
        yield
        return True
