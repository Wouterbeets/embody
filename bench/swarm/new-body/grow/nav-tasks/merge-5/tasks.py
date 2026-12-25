"""Runs one task from standing up to a held success: look, walk to a stance, one motion, judge, choose what comes next.

Motions are data: a function of the scene that returns segments. Each is a bet on the full hold, settled as a miss at once on a
fall, on tipping, or when the motion is over and nothing came of it. Trust picks among motions; the same one twice in a row is
marked down, because the same motion in the same place meets the same thing.
"""
import math
from collections import deque

import numpy as np

import fetch
import robot_core as core
from motor import TIER
from reach import BEND, FLAT, FOLD, PALM, TIP, TUCK, Fixture, arm_pose

NAME = "PickPlaceCounterToSink"
HIGH, BACK, SURE, ROUGH = 0.24, 0.24, 0.045, 0.11       # hand height over the worktop between moves; pelvis behind the front; metres of doubt to act on, and to walk on
PRESS, SCOOP, STEER, CLOSE, SHIFT = 0.008, 0.25, 0.4, 0.03, 0.04               # metres the lower finger is pressed onto the worktop; rad its edge leads the upper one
ASTRAY = 0.20                              # metres beside its way where a pushed thing may still lie
SPARE = 0.14                                # m inside the edge the eye gives where a thing surely falls in; that edge was up to 0.11 m off
BASIN = (0.27, 0.18)                       # half sizes assumed when nothing measured them


def off_path(p, a, b):
    """Metres from p to the stretch a-b on the floor plan."""
    p, a, b = (np.asarray(v, float)[:2] for v in (p, a, b))
    t = float(np.clip((p - a) @ (b - a) / max(1e-6, (b - a) @ (b - a)), 0.0, 1.0))
    return float(np.linalg.norm(p - a - t * (b - a)))


class Counter:
    """Height and front edge of the worktop ahead, from the lidar points of the last frames; from one range ray without them."""

    def __init__(self):
        self.frames, self.rays, self.top, self.front, self.source = deque(maxlen=15), deque(maxlen=15), 0.92, None, "guess"
        self.odd, self.aimed = 0, False

    def look(self, ctx, axis):
        s, room = ctx.s, ctx.modules["room"]
        c, n = math.cos(axis), math.sin(axis)
        if room.points is not None:
            P = room.points
            y, x, z = c * P[:, 0] + n * P[:, 1], n * P[:, 0] - c * P[:, 1], P[:, 2]
            y0, x0 = c * s.pos[0] + n * s.pos[1], n * s.pos[0] - c * s.pos[1]
            m = (z > 0.7) & (z < 1.1)
            sink = next((p for p, d, *_ in ctx.modules["eye"].find("sink", 3.0) if d < 0.08), None)
            if sink is None:
                m &= (y > y0 + 0.05) & (y < y0 + 1.6) & (np.abs(x - x0) < 1.0)
            else:                                                # the strip the sink lies in, not a counter round the corner or behind it
                ys = c * sink[0] + n * sink[1]
                m &= (y > max(ys - 0.60, y0 + 0.05)) & (y < ys + 0.30) & (np.abs(x - n * sink[0] + c * sink[1]) < 0.6)
                if not self.aimed:
                    self.aimed, self.source = True, "guess"
                    self.frames.clear()
            self.frames.append(np.stack([y[m], z[m]], 1))
            if len(self.frames) >= 5:
                self._fit(np.concatenate(self.frames))
        elif "lidar" not in ctx.state.get("senses", {}) and s.standing and s.tick % 50 == 0 and self.source != "lidar":
            ring = ctx.state.get("spatial", {}).get("clearance_8")
            k = round(axis / (math.pi / 4)) % 8
            if ring and ring[k] < 1.5:
                self.rays.append(c * s.pos[0] + n * s.pos[1] + ring[k])
                self.front, self.source = float(np.median(self.rays)), "ray"

    def _fit(self, P):
        if len(P) < 150:
            return
        h, e = np.histogram(P[:, 1], bins=80, range=(0.7, 1.1))
        h = np.convolve(h, np.ones(7) / 7, "same")
        k = int(h.argmax())
        near = np.abs(P[:, 1] - (e[k] + 0.0025)) < 0.03
        top = float(np.median(P[near, 1]))
        y = P[np.abs(P[:, 1] - top) < 0.04, 0]
        h, e = np.histogram(y, bins=np.arange(y.min() - 0.1, y.max() + 0.1, 0.01))
        h = np.convolve(h, np.ones(3) / 3, "same")
        level = np.median(np.sort(h)[-25:])                     # the plateau: how dense a full strip of worktop is
        full = np.flatnonzero(h > 0.5 * level)
        first = int(max(np.split(full, np.flatnonzero(np.diff(full) > 3) + 1), key=len)[0])     # the longest strip: own arms and small things are short
        a, b = h[max(0, first - 1)], h[first]
        front = float(e[first] + 0.005 - 0.01 * (b - 0.5 * level) / max(1e-6, b - a))
        far = self.source == "lidar" and (abs(front - self.front) > 0.05 or abs(top - self.top) > 0.03)
        self.odd = self.odd + 1 if far else 0
        if not far or self.odd > 60:                             # worktops do not move: another edge must be seen for 6 s on end
            self.top, self.front, self.source = top, front, "lidar"


# ---- motions: scene -> [segments]. A segment is ("joints", shape) or ("line", point, turn, dip, metres per second)
DRIFT = 0.05                                # m the hand reaches deeper on its way: things slide outward along it
BEYOND = 0.14                               # the hand comes down this far outside the middle of the thing


def sweep(o, sink, top, side, reach=0.0, beyond=0.0, dip=0.2, stop=0.15):
    """An open hand comes in low beside the thing, never over it, and slides it over the rim from behind. o, sink: (x, depth) in the fixture frame."""
    out = 1.0 if side else -1.0
    o = o + np.array((0.0, CLOSE - reach))                           # contact this much nearer the fingertips
    end = np.array((sink[0] + out * stop, min(max(o[1], sink[1] - 0.05), sink[1] + 0.08)))
    run = end - o
    slant = math.atan2(run[1], max(0.05, -out * run[0]))
    slant = max(-0.45, min(0.70, slant))
    u = np.array((-out * math.cos(slant), math.sin(slant)))
    # what lies near the edge is steered inward, what lies deep is steered back: round things roll along a blade
    a, turn = o - (BEYOND + beyond) * u, -out * (slant + max(-0.2, min(0.35, STEER * (0.27 - o[1]))))
    low = top + 0.034 + 0.07 * math.sin(dip) - PRESS
    p = lambda xy, z: (float(xy[0]), float(xy[1]), z)
    return [("joints", BEND), ("joints", FOLD), ("line", p((a[0], 0.0), top + 0.14), 0.5 * turn, 0.1, 0.8),
            ("line", p(a, low), turn, dip, 0.35), ("line", p(end + (0.0, DRIFT), low), turn, dip, 0.22)]


MOTIONS = {
    "tasks.sweep": dict(worth=1.0, make=sweep, how={}),
    "tasks.sweep_wide": dict(worth=0.8, make=sweep, how={"beyond": 0.04, "reach": 0.02, "stop": 0.09}),
}


FETCH = {"tasks.fetch": dict(worth=1.0, within=15000)}
FETCH_FROM = 0, 1                            # after so many misses the thing is picked up instead of swept, with and without a wrist camera. With it at once: a sweep that
#                                              falls short leaves the thing by the wall. Without it the hand closes where the eye says, and that is 2 to 7 cm off


class Hand:
    """Plays segments with one arm on planted legs, and always knows the way home."""

    def __init__(self, nav, fixture, side, top, segments):
        self.nav, self.fix, self.side, self.top, self.todo = nav, fixture, side, top, list(segments)
        self.tool, self.at, self.began, self.done = (TIP - 0.05, 0.0, 0.0), None, None, False
        self.turn, self.dip = 0.0, 0.3

    def tick(self, ctx):
        s, arms = ctx.s, self.nav.arms
        self.nav.take_arms(ctx)
        arms.joints(1 - self.side, arm_pose(TUCK, 1 - self.side), s.dt) if self.todo and self.todo[0][0] == "joints" else None
        for h in (0, 1):
            arms.fingers(h, FLAT, s.dt)
        arms.feel(s, self.side, self.tool)
        if self.todo:
            seg = self.todo[0]
            if seg[0] == "joints":
                if arms.joints(self.side, arm_pose(seg[1], self.side), s.dt, 2.2) < 0.05:
                    self._next()
            else:
                self._line(s, arms, seg)
        else:
            self.done = True
        self.nav.last_stand = s.tick
        return self.nav.stance.command(s, arms.upper(s))

    def _next(self):
        self.todo.pop(0)
        self.began = None

    def _line(self, s, arms, seg):
        _, goal, turn, dip, speed = seg
        if self.began is None:
            arms.integral = arms.integral * 0.0
            here = self.fix.local(s.world(core.Pose(arms.ref.tolist()).point(core.WRIST[self.side], self.tool)))
            self.began, self.start, self.from_ = s.tick, here, (self.turn, self.dip)
            self.time = max(0.25, 1.4 * float(np.linalg.norm(np.array(goal) - here)) / speed)
        t = min(1.0, (s.tick - self.began) * 0.002 / self.time)
        k = t * t * t * (10 - 15 * t + 6 * t * t)
        self.turn, self.dip = (a + k * (b - a) for a, b in zip(self.from_, (turn, dip)))
        p = self.start + k * (np.array(goal) - self.start)
        self.at = p
        dist = arms.line(s, self.side, self.fix.world(p), self.fix.hand(self.turn, self.dip, SCOOP if self.side else -SCOOP), self.tool, dt=s.dt)
        late = (s.tick - self.began) * 0.002 - self.time
        if t >= 1.0 and (dist < 0.02 and arms.behind < 0.03 or late > 0.4):
            self._next()

    def home(self, s):
        """Up, back to the shoulder over the edge, fold, hang down."""
        p, me = self.at if self.at is not None else (0.3 if self.side else -0.3, 0.0, self.top + HIGH), self.fix.local(s.pos)
        x = float(me[0]) + (0.20 if self.side else -0.20)
        self.todo = [("line", (float(0.8 * p[0] + 0.2 * x), float(p[1]) - 0.03, self.top + HIGH), 0.5 * self.turn, 0.0, 0.8), ("line", (x, 0.08, self.top + HIGH), 0.0, -0.3, 0.8),
                     ("joints", FOLD), ("joints", BEND), ("joints", TUCK)]
        self.began, self.done = None, False
        return self


class Tasks:
    def __init__(self, ctx):
        self.scene()

    def scene(self):
        self.phase, self.axis, self.counter, self.hand, self.last, self.tries, self.misses = "look", None, Counter(), None, None, 0, 0
        self.since, self.stance_at, self.plan, self.looks, self.tips, self.over, self.quiet, self.rev = None, None, None, 0, 0, None, 0, None
        self.spot, self.known, self.sunk, self.stale = None, None, None, False
        self.loose, self.others = [], []                         # what lies about, and what did besides the target at the last attempt
        self.left = None                                         # where the last fetch left the thing, (x, depth) in the fixture frame, until the next attempt
        self.nearer = False                                      # it left it nearer the sink: fetch again
        self.blind = 1                                           # no wrist camera
        self.inside = 0.15                                       # m from the sink's middle to where a fetched thing is let go; less in a small basin, or it stays on the rim
        self.edge = 0.0                                        # m a wide sink's edge is nearer than that of the smallest, less what the eye may be wrong by
        self.pushed = None                                       # (thing, sink) as they were at the last attempt; the plan itself moves on

    def facts(self, ctx):
        return {"folded": self.phase != "fold"}

    # ---- what is known
    def fixture(self):
        c, n = math.cos(self.axis), math.sin(self.axis)
        x0 = self.origin
        y = self.counter.front
        return Fixture(c * y + n * x0, n * y - c * x0, self.axis)

    def observe(self, ctx):
        s = ctx.s
        if ctx.state.get("task", {}).get("name") != NAME:
            return
        if self.axis is None:                                    # it is laid down facing its fixture; rooms are square
            self.axis = round(s.yaw / (math.pi / 2)) * math.pi / 2
            self.origin = math.sin(self.axis) * s.pos[0] - math.cos(self.axis) * s.pos[1]
            self.since = s.tick
        eye = ctx.modules["eye"]
        if not self.tries and self.phase in ("look", "go") and s.tick % 25 == 0:
            faces = eye.facing("sink")                           # where there was no floor to lie on it may lie sideways to its task
            if faces is not None:
                axis = core.wrap(round((faces + math.pi) / (math.pi / 2)) * math.pi / 2)
                if 0.1 < abs(core.wrap(axis - self.axis)) < 2.0:          # never with its back to it
                    ctx.tell("task.turned", was=round(self.axis, 2), now=round(axis, 2))
                    p = next(p for p, *_ in eye.find("sink"))
                    self.axis, self.origin = axis, math.sin(axis) * p[0] - math.cos(axis) * p[1]
                    self.counter, self.known, self.plan, self.spot, self.sunk = Counter(), None, None, None, None
                    ctx.modules["nav"].drop()
                    self._enter("look", s)
        eye.table = self.counter.top
        if s.down:
            if self.phase in ("act", "fold"):
                self.hand = None
            self.phase, self.since = "look", s.tick
            return
        if not s.standing or self.phase in ("act", "fold"):
            return
        self.counter.look(ctx, self.axis)

    def things(self, ctx, sure=SURE):
        """-> (target, sink) as (x, depth) in the fixture frame, or None for what is not known well enough. Fresh every 50 ms."""
        if self.known and self.known[0] == sure and 0 <= ctx.s.tick - self.known[1] < 25:
            return self.known[2]
        self.known = sure, ctx.s.tick, self._find(ctx, sure)
        return self.known[2]

    def _find(self, ctx, sure):
        eye, fix = ctx.modules["eye"], self.fixture()
        local = lambda found: [(fix.local(p), d, v) for p, d, v, _ in found]
        sinks = [f for f in local(eye.find("sink")) if 0.1 < f[0][1] < 0.6]
        loose = [f for f in local(eye.find("object")) if -0.05 < f[0][1] < 0.62]
        most = max((f[2] for f in loose), default=0)
        loose = [f for f in loose if f[2] >= max(3.0 if self.tries else 5.0, min(8.0, 0.25 * most))]    # a few stray sightings are not a thing; one seen for long says nothing about the others
        sink = sinks[0] if sinks and sinks[0][1] < sure else self.sunk
        self.sunk = sink                                                # it does not move: remembered while a hand or the edge of the picture hides it
        if sink:
            loose = [f for f in loose if abs(f[0][0] - sink[0][0]) < 1.1]    # what stands further off belongs to something else
            wide = 0.14 if self.tries else BASIN[0] - 0.03                # basins may be 0.17 m to a side: a thing swept too short lies on the rim (what lies in the sink, sight.py left out)
            loose = [f for f in loose if not (abs(f[0][0] - sink[0][0]) < wide and abs(f[0][1] - sink[0][1]) < BASIN[1])]
        if self.tries and self.pushed:                                    # it was touched: it lies somewhere along the way it was pushed
            stray = lambda f: off_path(f[0][:2], *self.pushed) + (0.10 if any(math.hypot(f[0][0] - q[0], f[0][1] - q[1]) < 0.05 for q in self.others) else 0.0)    # what lay there before is not what was moved
            wrong = self.misses % 5 > 2                                 # missed three times: perhaps it is the other thing
            target = (max if wrong else min)(loose, key=stray, default=None)
            if target and not wrong and self.looks < 3 and off_path(target[0][:2], *self.pushed) > ASTRAY:
                target = None                                             # that is another thing: look for the one that was touched
        else:
            target = min(loose, key=lambda f: f[0][1], default=None)   # the one to move lies nearer the front than the decoy
        self.loose = [f[0][:2] for f in loose]
        if self.left and not (target and target[1] < sure):            # not seen again yet, but the hand knows where it left it
            target = (np.array((*self.left, 0.0)), 0.03, 5.0)
        if target and not self.tries and self.looks < 4 and target[0][1] > 0.40:
            target = None                                              # a single thing this deep may be the decoy: look elsewhere first
        return target if target and target[1] < sure else None, sink

    # ---- what to do
    def propose(self, ctx):
        s, nav = ctx.s, ctx.modules["nav"]
        if ctx.state.get("task", {}).get("name") != NAME or not ctx.modules["recover"].facts(ctx)["up"] or s.down or self.axis is None:
            return []
        if ctx.good >= 150 and self.phase in ("look", "go"):
            nav.drop()
            return []
        return getattr(self, "_" + self.phase)(ctx, s, nav) or []

    def _enter(self, phase, s):
        self.phase, self.since = phase, s.tick

    def _look(self, ctx, s, nav):
        if self.counter.front is None:
            return []
        target, sink = self.things(ctx, ROUGH)
        wide = ctx.modules["eye"].width() if sink else None
        self.edge = max(0.0, wide - SPARE - 0.15) if wide else 0.0
        self.inside = min(0.15, max(0.05, wide - 0.10)) if wide else 0.15
        self.blind = int(not any(k.startswith("wrist_") for k in ctx.state.get("senses") or {}))
        waited = s.tick - self.since
        if target and sink and waited > 250 and not self.stale:
            self.plan = self._choose(target[0], sink[0])
            self._enter("go", s)
            return []
        if self.spot is not None:                                 # on the way to another view
            if nav.state in ("aligned", "blocked", "none"):
                self.spot, self.since, self.stale = None, s.tick, False
            return []
        if waited > 1250 or self.stale:
            views = ((0.0, -0.50, 0.0), (-0.35, -0.45, -0.3), (0.35, -0.45, 0.3), (0.0, -0.9, 0.0), (-0.8, -0.5, 0.0), (0.8, -0.5, 0.0))
            x, y, turn = views[self.looks % len(views)]
            self.looks += 1
            fix = self.fixture()
            wx, wy, _ = fix.world((x, y, 0))
            self.spot = nav.go(wx, wy, self.axis + turn, tol=0.08, tol_yaw=0.12, only_heading=True)
        return []

    def _choose(self, target, sink):
        side = 1 if target[0] > sink[0] else 0
        out = 1 if side else -1
        if self.misses >= FETCH_FROM[self.blind] and (self.last != "tasks.fetch" or self.nearer) and fetch.reachable(target):       # swept in vain: pick it up. In turns, as each finds what the other cannot
            x, side = fetch.stance(target, self._bin(sink, target))
            return {"o": [float(v) for v in target[:2]], "sink": [float(v) for v in sink[:2]], "side": side, "x": float(x), "fetch": True}
        return {"o": [float(v) for v in target[:2]], "sink": [float(v) for v in sink[:2]], "side": side, "x": float(0.5 * (target[0] + out * 0.11 + sink[0] + out * 0.15) - out * SHIFT)}

    def _bin(self, sink, target):
        """Where a fetched thing is let go: over the basin, on the thing's side and nearer the front, clear of the faucet."""
        return float(sink[0]) + math.copysign(self.inside + self.edge, target[0] - sink[0]), float(sink[1]) - 0.09

    def _go(self, ctx, s, nav):
        fix = self.fixture()
        target, sink = self.things(ctx, ROUGH)
        if target and sink:
            new = self._choose(target[0], sink[0])
            if abs(new["x"] - self.plan["x"]) > 0.04:             # better known now
                self.plan = new
            else:
                self.plan.update(o=new["o"], sink=new["sink"])
        x, y, _ = fix.world((self.plan["x"], -BACK, 0))
        if (nav.goal is None or nav.goal.only_heading) and math.hypot(x - s.pos[0], y - s.pos[1]) < 0.05 and abs(core.wrap(s.yaw - self.axis)) < 0.1:
            nav.drop()                                            # already there
            self.quiet = 0
            self._enter("act", s)
            return []
        if nav.goal is None or math.hypot(nav.goal.x - x, nav.goal.y - y) > 0.03 or nav.goal.only_heading:
            self.rev = nav.go(x, y, self.axis, tol=0.05, tol_yaw=0.10)
        if nav.state == "aligned":
            nav.drop()
            self.quiet = 0
            self._enter("act", s)
        elif nav.state == "blocked":
            here = fix.local(s.pos)
            if abs(here[0] - self.plan["x"]) < 0.10 and -0.34 < here[1] < -0.12:   # near enough for the arm
                nav.drop()
                self._enter("act", s)
            else:
                nav.drop()
                self.misses += 1
                ctx.modules["eye"].forget("object")
                self._enter("look", s)
        return []

    def _act(self, ctx, s, nav):
        if self.hand is None:
            self.quiet = self.quiet + 1 if s.margin > 0.02 and math.hypot(*s.com_vel) < 0.05 and min(s.fn) > 60 else 0
            target, sink = self.things(ctx)
            if self.quiet < 100 or not target or not sink:
                if s.tick - self.since > 2000:
                    self.stale = not target or not sink           # not sure enough from here: see it from another place first. Or never still
                    self._enter("look", s)
                return []
            self.plan.update(o=[float(v) for v in target[0][:2]], sink=[float(v) for v in sink[0][:2]])
        fail, h = None, self.hand
        if h:
            self.tips = self.tips + 1 if s.margin < -0.04 else 0
            if self.tips >= 15 and ctx.good < 200:
                fail = "tipping"
            elif h.done and not ctx.good:
                self.over = self.over or s.tick
                if s.tick - self.over > (50 if getattr(h, "nearer", False) and not h.dropped_in else 500):
                    fail = "motion over, nothing in the sink"
            else:
                self.over = None
        out = []
        for key, m in (FETCH if self.plan.get("fetch") else MOTIONS).items():
            if h and key != self.last:
                continue
            want = m["worth"] * (0.25 if self.misses and key == self.last and not h else 1.0)
            p = {"id": key, "tier": TIER["reach"], "want": want, "expect": {"held": True}, "within": m.get("within", 10000), "role": "attempt",
                 "act": lambda c, key=key: self._play(c, key)}
            if fail:
                p["fail"] = fail
            out.append(p)
        return out

    def _play(self, ctx, key):
        if self.hand is None:
            p, nav = self.plan, ctx.modules["nav"]
            self.pushed, self.left = (p["o"], p["sink"]), None
            self.others = [q for q in self.loose if math.hypot(q[0] - p["o"][0], q[1] - p["o"][1]) > 0.05]
            if p.get("fetch"):
                self.hand = fetch.Fetch(self.fixture(), p["o"], self._bin(p["sink"], p["o"]), self.counter.top, p["side"], ctx.spec, nav,
                                        [q for q in self.others if math.hypot(q[0] - p["o"][0], q[1] - p["o"][1]) > 0.10])     # nearer ones may be the thing itself, seen twice
            else:
                m = MOTIONS[key]
                self.hand = Hand(nav, self.fixture(), p["side"], self.counter.top, m["make"](np.array(p["o"]), np.array(p["sink"]), self.counter.top, p["side"], **m["how"]))
            self.last, self.tries, self.over, self.tips, self.homing = key, self.tries + 1, None, 0, False
            local = self.fixture().local
            ctx.tell("task.seen", wide=round(ctx.modules["eye"].width() or 0, 3), corners=[(*(round(float(v), 2) for v in local(q)[:2]), round(float(n), 1)) for q, _, n, _ in ctx.modules["eye"].find("sink_corner")[:8]], objects=[(*(round(float(v), 2) for v in local(q)), round(float(n), 1)) for q, _, n, _ in ctx.modules["eye"].find("object")[:8]])
            ctx.tell("task.attempt", motion=key, **{k: p[k] for k in ("o", "sink", "side")})
        h = self.hand
        if not h.todo and not self.homing:
            self.homing = True
            h.home(ctx.s)
        return h.tick(ctx)

    def _fold(self, ctx, s, nav):
        h = self.hand
        if h is None or h.done or s.tick - self.since > 4000:
            self.hand = None
            self._enter("look", s)
            return []
        return [{"id": "tasks.fold", "tier": TIER["reach"], "want": 1.0, "expect": {"folded": True}, "within": 4500, "act": h.tick}]

    def settled(self, ctx, r):
        s = ctx.s
        if r.get("role") == "attempt":
            self.nearer = getattr(self.hand, "nearer", False)
            self.left = tuple(self.hand.at) if self.nearer and r["outcome"] == "missed" else None
            if r["outcome"] == "missed":
                self.misses += 1
                self.known = None
                ctx.modules["eye"].forget("object")               # it has been touched: where it was means nothing now
            if self.hand and not s.down:
                if not self.homing:
                    self.hand.home(s)
                self._enter("fold", s)
            else:
                self.hand = None
                self._enter("look", s)

    # ---- what must survive an install: which way the fixture lies, the counter, the count of tries, a hand still out
    def record(self):
        out = getattr(self.hand, "arm", self.hand.side) if self.hand and self.phase in ("act", "fold") else self.homeward if self.phase == "return" else None
        return {"axis": self.axis, "origin": getattr(self, "origin", None), "top": round(self.counter.top, 3), "front": self.counter.front and round(self.counter.front, 3),
                "source": self.counter.source, "plan": self.plan, "last": self.last, "tries": self.tries, "misses": self.misses, "out": out}

    def restore(self, r):
        self.axis, self.origin, self.last, self.tries, self.misses = r["axis"], r["origin"], r["last"], r["tries"], r["misses"]
        self.counter.top, self.counter.front, self.counter.source = r["top"], r["front"], r["source"]
        self.since, self.homeward, self.plan = 0, r["out"], r.get("plan")
        self.pushed = (self.plan["o"], self.plan["sink"]) if self.tries and self.plan else None
        self.phase = "return" if r["out"] is not None else "look"

    def _return(self, ctx, s, nav):
        """Awake again with a hand somewhere over the worktop: lift it out the way it came before anything else."""
        self.hand = Hand(nav, self.fixture(), self.homeward, self.counter.top, [])
        nav.take_arms(ctx)
        self.hand.at = self.hand.fix.local(s.world(core.Pose(nav.arms.ref.tolist()).point(core.WRIST[self.homeward], self.hand.tool)))
        self.hand.home(s)
        self._enter("fold", s)
        return self._fold(ctx, s, nav)
