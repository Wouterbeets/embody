"""Hands on fixed things: drawers, buttons, levers. Look for the thing, walk to where the hand can work, let the skill run, hold, try again.

Every phase is a bet with a contract (PHASES). A phase ends when its bet is settled, and only then does the next one begin.
A skill is a plan of a class like fixtures.Fixtures: start(what, spot, yaw, success, **how), then tick(state) each tick; `status` is busy, done
or failed, `why` tells, STANCE says where the pelvis belongs. It may promise more by phase: see contract.py. It gets a place, never the eye.
A new skill is one more line in SKILL. What went wrong before decides the next try: see Skill.choose.
"""
import math

import numpy as np

import cabinet
import coffee
import faucet
import fixtures
import microwave
import mw_button
import robot_core as core
from arms import FOLD, Arms
from contract import Watch
from goto import Goto
from motor import TIER

PHASES = {                                               # "next" follows when what is expected came true; within is in ticks of 2 ms
    "look": {"tier": "look", "expect": {"thing_known": True}, "void": {"down": True}, "within": 9000, "next": "go"},
    "go": {"tier": "walk", "expect": {"in_place": True}, "void": {"down": True}, "within": 10000, "next": "act"},
    "act": {"tier": "reach", "expect": {"held": True}, "void": {"down": True}, "within": 30000, "next": "hold"},
    "home": {"tier": "reach", "expect": {"arm_home": True}, "void": {"down": True}, "within": 2000, "next": "look"},
}


class Skill:
    def __init__(self, cls, plan, kind, side, ways=({},), corner=False, either=False, pick=None, up=0.0, lean=0.0, many=0.0, above=0.0, aim=None):
        """cls and plan do it; `kind` is what the eye calls the thing; `ways` are what the plan is told, try by try; `corner`: it may face sideways;
        `either`: the other hand can do it too; `pick(past)` -> {"how", "side", "back"}: the skill's own choice after misses, any key may be missing.
        `up`: m to add to the height the eye gives, where it is known to be off. `lean`: rad the waist tips while it looks; back is for what hangs high.
        `many`: m around the place within which the eye may see more of the same kind; the plan is told them as also=[(right, up), ...], best first.
        `above`: m, nothing of this kind below this height counts.
        `aim(way, spot, line, yaw, past, seen)` -> way has the last word on the hand, what the plan is told and the "spot", before each walk; its thing
        is the one nearest to the line the robot was laid down on, whatever was tried before. "next door" is not a miss: go on with the next part.
        `past` lists the misses, oldest first: {"why", "how", "side", "back", ...}. Reasons are the plan's own, or tipping, slipped, fell, out of reach."""
        self.cls, self.plan, self.kind, self.side, self.ways, self.corner, self.either, self.pick = cls, plan, kind, side, ways, corner, either, pick
        self.up, self.lean, self.many, self.above, self.aim = up, lean, many, above, aim

    def choose(self, past):
        """-> what the plan is told, which hand, metres further back to stand."""
        done = [m for m in past if m["why"] != "out of reach"]
        other, back = False, 0.0
        for m in past[-6:]:                                              # a place not reached, or one that pushed the robot over: the other hand's, then further back
            if m["why"] in ("out of reach", "tipping", "fell"):
                other = self.either and not other
                back = back if other else (back + 0.05) % 0.15
        if self.either and len(done) // len(self.ways) % 2:              # all ways tried with this hand
            other = not other
        plan = {"how": self.ways[len(done) % len(self.ways)], "side": ("r" if self.side == "l" else "l") if other else self.side, "back": back}
        return {**plan, **(self.pick(past) if self.pick and past else {})}


SKILL = {"OpenDrawer": Skill(fixtures.Fixtures, "open_drawer", "drawer", "r", ({}, {"first": 2}), corner=True, either=True, pick=fixtures.pick),
         "CloseDrawer": Skill(fixtures.Fixtures, "close_drawer", "drawer", "r", ({}, {"under": 0.08}), corner=True, either=True, pick=fixtures.pick),
         "TurnOnSinkFaucet": Skill(faucet.Faucet, "lever", "faucet", "l", ({}, {"high": 0.020}, {"high": 0.055}), up=-0.015),
         "StartCoffeeMachine": Skill(coffee.Coffee, "press", "coffee", "r", many=0.11),
         "OpenCabinet": Skill(cabinet.Cabinet, "open_cabinet", "door", "r", lean=-0.30, above=1.3, aim=cabinet.Cabinet.aim),
         "OpenMicrowave": Skill(microwave.Microwave, "open_microwave", "mw_handle", "r", lean=-0.48, pick=microwave.pick),
         "TurnOnMicrowave": Skill(mw_button.StartButton, "press_microwave", "mw_start", "r", lean=-0.48)}
# Where it looks from: m ahead and left of where it lay, rad turned. A drawer is always ahead; a robot may lie sideways to a lever or a button.
VIEWS = (-0.22, 0.0, 0.0), (-0.15, 0.28, -0.14), (-0.15, -0.28, 0.14), (-0.1, 0.25, -0.8), (-0.1, -0.25, 0.8), (-0.45, 0.0, 0.0), (0.0, 0.1, -0.05), (0.0, -0.1, 0.05)
ROUND = VIEWS[0], (0.25, 0.0, 0.0), (0.12, 0.2, -0.2), (-0.15, 0.0, -1.0), (-0.15, 0.0, 1.0), *VIEWS[1:]
HIGH = (-0.12, 0.0, 0.0), (-0.10, 0.22, -0.11), (-0.10, -0.22, 0.11), (0.0, 0.55, -1.57), (0.0, -0.55, 1.57), (-0.30, 0.0, 0.0), \
    (0.2, 0.35, -1.57), (0.2, -0.35, 1.57), (0.05, 0.12, -0.06), (0.05, -0.12, 0.06)     # for what hangs high: nearer it leaves the picture; in a corner the robot may lie sideways to it
WIDE, WIDER, VOTES, LOOK, FIRST, SETTLE = 0.50, 0.65, 1.5, 1500, 100, 250     # m a thing may lie to the side, and after the first view (round a corner); votes to believe it; ticks for a view, before the first one, before a find counts
SURELY = 5.0                                             # votes a skill with aim waits for in the first view: marks made while getting up can be 6 to 9 cm off, with 2 votes
SURE, LOW, ASIDE, SAME = 0.08, 0.60, 0.20, 0.06         # m of doubt; a second drawer's height; m aside to be round a corner; m two sightings of one thing may lie apart
NEXT = 1.05                                              # m from where it lay to a drawer that is not its own
GIVE_UP = 4                                              # places given up in a row before it tries from where it got to
# Walking up to a cabinet the hands hang beside the hips: held forward they meet its doors and keep the body 10 cm away.
TUCK = np.array((0, 0, 0, .6, .5, 0, .95, .6, -.5, 0, .95))
PITCH = np.eye(11)[2]
UPPER = [12, 13, 14, 15, 16, 17, 18, 22, 23, 24, 25]


class Works:
    def __init__(self, ctx):
        self.walk, self.arms = ctx.parts.get("walk"), Arms()
        self.scene()

    def scene(self):
        self.phase, self.since, self.known, self.goto, self.hand, self.yaw, self.start = "look", None, None, None, None, None, None
        self.tries, self.said, self.walked, self.turn, self.side = 0, 0, None, 0, "r"
        self.way, self.past, self.watch, self.broken = {}, [], None, None      # how this try is done; the misses before; the skill's own contract
        self.laid, self.unseen = None, 0                                       # the line it was laid down on; looks in a row that found nothing
        self.seen = []
        self.now, self.aimed = {}, None                                        # the place the skill made of what the eye gave

    # ---- what is known
    def spot(self, ctx, k):
        """The place of the thing to work on: ahead of where the robot lay, the top one of a stack. After three misses the next best."""
        c, n, found, looks = math.cos(self.yaw), math.sin(self.yaw), [], (ctx.s.tick - self.since) // LOOK if self.phase == "look" else 0
        early = looks < 3 and self.tries < 3
        self.seen = []                                                    # for the log: every candidate, and what spoke against it
        for p, doubt, votes, _ in ctx.modules["eye"].find(k.kind, VOTES):
            d = p[:2] - self.start
            ahead, side = d @ (c, n), abs(d @ (-n, c))
            no = self._filter(k, p, doubt, votes, ahead, side, looks, early)
            self.seen.append((*(round(float(v), 2) for v in p), round(float(votes), 1), round(float(side), 2), no or "ok"))
            if no:
                continue
            if k.aim:
                worse = side - 0.02 * min(votes, 5.0)
            elif k.kind == "drawer":                                      # the top one of a stack; an open one is the nearest
                worse = (math.hypot(ahead, side) if k.plan == "close_drawer" else side) + 0.5 * max(0.0, 0.85 - p[2]) + (0.1 if votes < 4 else 0.0)
            else:                                                         # there is one, and it need not be straight ahead: the one seen most
                worse = 0.5 * side - min(votes, 20.0) / 20.0
            worse += sum(np.linalg.norm(m["spot"] - p) < 0.12 for m in self.past if "spot" in m)      # pushed at in vain: another one first
            found.append((worse, tuple(p + np.array((0.0, 0.0, k.up)))))
        if self.phase == "go" and self.known is not None and not k.corner:   # on the way it only gets better known, it is not changed for another
            found = [f for f in found if np.linalg.norm(np.array(f[1]) - self.known) < SAME]
        found.sort()
        if found and k.aim:
            return np.array(found[0][1])
        return np.array(found[self.tries // 3 % len(found)][1]) if found else None

    def _filter(self, k, p, doubt, votes, ahead, side, looks, early):
        """-> what speaks against a sighting, or None."""
        far = math.hypot(ahead, side)
        near = k.plan == "close_drawer" and far < 0.55                    # an open one may reach beside where the robot lies
        if p[2] < k.above:
            return "low"
        if k.aim and self.phase == "look" and looks < 1 and votes < SURELY:
            return "votes"
        if k.lean and not k.aim:                                          # what hangs high may be beside it, where there was no floor to lie on before it
            fits = 0.2 < far < 1.8
        else:                                                             # neighbours are for later; where there is only one, hiding it leaves a ghost to be found
            fits = (-0.1 if near else 0.2) < ahead < 1.8 and side < (WIDE if k.corner and self.phase == "look" and looks < 1 else WIDER)
        if not fits:
            return "place"
        if doubt >= (SURE if early else 2 * SURE):
            return "doubt"
        if k.kind == "drawer" and p[2] < LOW and early:                   # the top one hides under the chin at first: do not settle for one below it
            return "lower"
        if k.plan == "open_drawer" and looks < 6 and self.tries < 3 and far > NEXT:
            return "neighbour"                                            # it was laid down 0.65 to 0.8 m from the one to open
        if k.plan == "close_drawer" and looks < 2 and early and self.phase == "look" and side > ASIDE and not near:
            return "aside"                                                # it was laid down right before the open one, which may stand out by 3 cm only and hides under the chin at first
        return None

    def stance(self, ctx, k):
        """Where to stand. In a corner the thing may look sideways at the robot: then it turns to it and takes the hand away from the corner."""
        c, n = math.cos(self.yaw), math.sin(self.yaw)
        left, f = (self.known[:2] - self.start) @ (-n, c), ctx.modules["eye"].front(k.kind, self.known) if k.corner else None
        out = f[:2] @ (-n, c) if f is not None else 0.0
        if abs(out) > 0.7 and (k.plan == "close_drawer" or self.turn == -np.sign(out) or abs(left) > ASIDE and out * left < 0):
            turn = -int(np.sign(out))                                     # an open drawer may stand on the robot's own line and still look sideways
        elif k.corner and abs(left) > ASIDE and self.past and self.past[-1]["n"] % 2:
            turn = int(np.sign(left))                                     # how it faces is seen wrongly or not at all, and that was in vain: every other try takes it for a corner
        else:
            turn = 0 if f is not None or self.past else self.turn
        if turn != self.turn:
            ctx.tell("work.corner", turn=turn, seen=f is not None)
        self.turn = turn
        self.way = k.choose(self.past)
        if self.turn:
            self.way["side"] = "l" if self.turn < 0 else "r"
        self.side, a = self.way["side"], self.heading()
        if k.aim:
            self.way = k.aim(self.way, self.known, self.start, a, self.past, [p for p, _, votes, _ in ctx.modules["eye"].find(k.kind, 2.5)])
            self.side, self.aimed = self.way["side"], self.way.pop("spot")
        x, y, yaw = k.cls.stance(k.plan, self.known if self.aimed is None else self.aimed, a, self.side)
        return x - self.way["back"] * math.cos(a), y - self.way["back"] * math.sin(a), yaw

    def others(self, ctx, k):
        """What else looks like it close by, seen at least a tenth as often: right of and above the place, in the plan's frame."""
        a, found = self.heading(), []
        seen = [(votes, p + (0.0, 0.0, k.up) - self.known) for p, _, votes, _ in ctx.modules["eye"].find(k.kind, VOTES)]
        for votes, d in seen:
            if 0.02 < np.linalg.norm(d) < k.many and votes > 0.1 * max(v for v, _ in seen):
                found.append((-votes, (round(float(d @ (math.sin(a), -math.cos(a), 0.0)), 3), round(float(d[2]), 3))))
        return [p for _, p in sorted(found)[:3]]

    def heading(self):
        return self.yaw + self.turn * math.pi / 2

    def skill(self, ctx):
        return SKILL.get(ctx.state.get("task", {}).get("name"))

    def observe(self, ctx):
        s, k = ctx.s, self.skill(ctx)
        self.now = {"thing_known": False, "in_place": False, "arm_home": False}
        if not k:
            return
        if self.yaw is None:                                              # laid down facing its fixture; rooms are square
            self.laid = None
            self.yaw, self.start = round(s.yaw / (math.pi / 2)) * math.pi / 2, np.array(s.pos[:2], float)
        if s.down:
            if self.hand is not None:
                self._miss(ctx, "fell")
            self.phase, self.since, self.hand, self.goto = "look", None, None, None
            return
        if not ctx.modules["recover"].facts(ctx)["up"]:
            return
        if self.since is None:
            self.since = s.tick
            if k.aim:
                ctx.modules["eye"].forget(k.kind)
        if self.phase in ("look", "go") and s.tick % 50 == 0 and not k.corner and not (k.aim and s.tick - self.since < 2 * LOOK):
            self._turn_to(ctx, k)
        if self.phase in ("look", "go") and s.tick % 50 == 0:             # better known from nearer by
            p = self.spot(ctx, k)
            if p is not None and (self.phase == "look" or 0.004 < np.linalg.norm(p - self.known) < 0.25):
                self.known = p
                if self.phase == "go":
                    self.goto.goal = self.stance(ctx, k)
            elif self.phase == "look":
                self.known = None
        # arm_home comes a moment late: arms that are home already would make it true before the bet opens, and what is true cannot be bet on
        self.now["thing_known"] = self.phase == "look" and self.known is not None and s.tick - self.since > SETTLE
        self.now["in_place"] = self.phase == "go" and self.goto.done
        self.now["arm_home"] = self.phase == "home" and s.tick - self.since > 20 and (not any(map(self.arms.moving, "lr")) or self.arms.tipping > 15)

    def _turn_to(self, ctx, k):
        """Where there was no floor before its task the robot lies sideways to it. A lever or a button faces whoever is to use it."""
        face = ctx.modules["eye"].facing(k.kind)
        yaw = self.yaw if face is None else core.wrap(round((face + math.pi) / (math.pi / 2)) * math.pi / 2)
        self.laid = self.yaw if self.laid is None else self.laid
        if abs(core.wrap(yaw - self.laid)) > 2.0 or self.unseen % 2:         # it is never laid down with its back to the thing; and after a look in vain the turn is in doubt
            return
        if abs(core.wrap(yaw - self.yaw)) > 0.1:
            ctx.tell("work.turned", was=round(self.yaw, 2), now=round(yaw, 2))
            self.yaw, self.goto, self.known = yaw, None, None
            self._enter(ctx, "look")

    def facts(self, ctx):
        return self.now

    # ---- what to do
    def propose(self, ctx):
        k = self.skill(ctx)
        if not k or self.walk is None or self.since is None or ctx.s.down:
            return []
        if self.phase == "look" and (ctx.good or ctx.s.tick - self.since < FIRST):      # done already, do not touch it; or only just up
            return []
        if self.phase == "hold":
            if not ctx.good and ctx.s.valid:                                # it came undone
                self._miss(ctx, "slipped")
                self._leave(ctx)
            else:
                return [{"id": "works.hold", "tier": TIER["reach"], "idle": True, "act": self._play}]
        out = [self._bet(ctx, k, self.phase), {"id": "works.between", "tier": TIER["walk"], "idle": True, "act": self._between}]
        then = PHASES[self.phase]["next"]
        if then in PHASES and then != "look" and any(self.now.values()):    # the next phase stands ready, so that the body is never without an owner
            out.append(self._bet(ctx, k, then))
        return out

    def _bet(self, ctx, k, phase):
        c = PHASES[phase]
        p = {"id": "works." + (k.plan if phase == "act" else phase), "tier": TIER[c["tier"]], "want": 0.9, "act": getattr(self, "_do_" + phase),
             **{key: c[key] for key in ("expect", "void", "within")}}
        if phase == "act":
            p["role"] = "attempt"
        fail = self._fail(ctx) if phase == self.phase else None
        return {**p, "fail": fail} if fail else p

    def _fail(self, ctx):
        """What the world says before time is up."""
        if self.phase == "go" and self.goto.stuck() and not self.goto.done:
            row = 0
            for m in reversed(self.past):
                if m["why"] != "out of reach":
                    break
                row += 1
            off = math.hypot(*self.goto.err[:2])
            if off > (0.05 if row < GIVE_UP else 0.15):
                return "out of reach"
            self.goto.done = True                                          # nowhere better: try from here
        if self.phase == "act" and self.hand is not None:
            h = self.hand
            if self.arms.tipping > 15 and ctx.good < 200:
                return "tipping"
            if self.broken and not ctx.good:
                return self.broken
            if h.status == "failed":
                return h.why or "failed"
            if h.status == "done" and not ctx.good:
                return "slipped"
        return None

    def settled(self, ctx, r):
        """The only place where one phase follows another."""
        k, name = self.skill(ctx), r["id"].partition(".")[2]
        if not k or not r["id"].startswith("works.") or r["outcome"] == "cancelled" or name != (k.plan if self.phase == "act" else self.phase):
            return
        kept = r["outcome"] == "kept"
        if self.phase == "look":
            if kept:
                seen = sorted(self.seen, key=lambda f: (f[5] != "ok", -f[3]))[:6]   # x, y, z, votes, m to the side, what spoke against it
                ctx.tell("work.found", what=k.kind, at=self.known.round(3), tries=self.tries, seen=seen)
                self.unseen = 0
                self._start_go(ctx, k)
            elif r["outcome"] == "missed":                                   # nothing there: the line it was laid down on again, other views, and the eye starts afresh
                self.unseen += 1
                ctx.tell("work.miss", why="nothing seen", phase="look", times=self.unseen, yaw=round(self.yaw, 2), seen=self.seen[:6])
                self.yaw, self.goto = self.yaw if self.laid is None else self.laid, None
                ctx.modules["eye"].forget(k.kind)
                self._enter(ctx, "look")
        elif self.phase == "go":
            if kept:
                self._start_act(ctx, k)
            else:
                self._miss(ctx, r.get("why") or "time", err=np.round(self.goto.err, 3))
                self._start_go(ctx, k)
        elif self.phase == "act":
            if kept:
                self._enter(ctx, "hold")
            else:
                self._miss(ctx, r.get("why") or "time", **self._numbers())
                self._leave(ctx)
        elif self.phase == "home":
            self._handoff(ctx, "exit")
            self.hand = self.goto = self.known = None
            self._enter(ctx, "look")

    def _enter(self, ctx, phase):
        self.phase, self.since = phase, ctx.s.tick

    def _start_go(self, ctx, k):
        self.goto = Goto(*self.stance(ctx, k))
        self._enter(ctx, "go")

    def _start_act(self, ctx, k):
        ctx.tell("work.stance", spot=self.known.round(3), err=np.round(self.goto.err, 3), ticks=self.goto.n, waits={a: n for a, n in self.goto.waits.items() if n}, **self.way)
        self._handoff(ctx, "entry")
        self.arms = getattr(k.cls, "ARMS", Arms)(self.arms.tree)                                   # plans set limits of their own: each try starts clean
        self.hand, self.goto, self.said = k.cls(self.arms, self.side), None, 0
        self.arms.tick(ctx.state)
        self.hand.start(k.plan, self.known if self.aimed is None else self.aimed, self.heading(), success=lambda: ctx.good > 0, **self.way["how"], **({"also": self.others(ctx, k)} if k.many else {}))
        self.watch, self.broken = Watch(getattr(self.hand, "PHASES", None)), None
        self._enter(ctx, "act")

    def _leave(self, ctx):
        """Whatever happened, the arm comes home before the feet move."""
        self.arms.press.clear()
        for side in "lr" if getattr(self.hand, "BOTH", False) else self.side:
            self.arms.pose(side, getattr(self.hand, "HOME", FOLD)[side], 1.5)
        self._enter(ctx, "home")

    def _miss(self, ctx, why, **more):
        self.tries += why not in ("out of reach", "next door")
        n = self.past[-1]["n"] + 1 if self.past else 1
        self.past = self.past[-11:] + [{"why": why, "n": n, **self.way}]
        if self.phase == "act" and self.skill(ctx).plan == "close_drawer":
            self.past[-1]["spot"] = self.known.round(3).tolist()
        ctx.tell("work.miss", **{**more, **self.past[-1], "phase": self.phase, "spot": None if self.known is None else self.known.round(3)})

    def _numbers(self):
        return self.hand.numbers() if hasattr(self.hand, "numbers") else {"last": self.hand.log[-2:]}

    def _handoff(self, ctx, end):
        """A skill starts and ends on a body that stands, is balanced and has its hands at home. What is not so is written down."""
        s = ctx.s
        ahead = max(float(s.pose.point(core.WRIST[h], (0.0, 0.0, 0.0))[0]) for h in (0, 1))
        speed = math.hypot(*s.com_vel)
        ok = {"standing": bool(s.standing), "balanced": bool(s.margin > 0 and speed < 0.35), "folded": ahead < 0.32}
        ctx.tell("work.handoff", end=end, ok=all(ok.values()), **ok, margin=round(float(s.margin), 3), speed=round(speed, 2), hand_ahead=round(ahead, 2))

    # ---- commands
    def _do_look(self, ctx):
        n = ctx.s.tick - self.since
        if self.goto is None or n % LOOK == FIRST:
            k = self.skill(ctx)
            views = HIGH if k.lean else VIEWS if k.corner else ROUND
            (a, l, turn), c, m = views[(n // LOOK + self.tries + 5 * self.unseen) % len(views)], math.cos(self.yaw), math.sin(self.yaw)
            self.goto = Goto(self.start[0] + a * c - l * m, self.start[1] + a * m + l * c, self.yaw + turn)
        return self._walk(ctx, self.goto.tick(ctx.state), lean=self.skill(ctx).lean)

    def _do_go(self, ctx):
        return self._walk(ctx, self.goto.tick(ctx.state), tuck=True)

    def _do_act(self, ctx):
        return self._play(ctx)

    def _do_home(self, ctx):
        return self._arms(ctx)

    def _between(self, ctx):
        """The tick between two bets: carry on as before."""
        return self._arms(ctx) if self.phase in ("act", "home") else self._walk(ctx, (0.0, 0.0, 0.0), tuck=self.phase == "go")

    def _walk(self, ctx, vel, tuck=False, lean=0.0):
        s = ctx.s
        if self.walked is None or s.tick - self.walked > 2:
            self.walk.reset()
            self.tuck = np.array(s.q, float)[UPPER]
        self.walked = s.tick
        ctx.modules["nav"].stance.reset()
        self.tuck += np.clip(TUCK + lean * PITCH - self.tuck, -0.004, 0.004)
        return self.walk.tick(ctx.state, vel, arms=self.tuck if tuck or lean else None)

    def _arms(self, ctx):
        ctx.modules["nav"].stance.reset()
        return self.arms.tick(ctx.state)

    def _play(self, ctx):
        h = self.hand
        if h.status == "busy":
            h.tick(ctx.state)
            if self.watch.phases:
                r = self.watch.tick(h.phase, {**self.now, "down": ctx.s.down, "success": ctx.good > 0, **h.facts()})
                if r and not r["kept"]:
                    ctx.tell("work.phase", **{**self._numbers(), **r})
                    self.broken = self.broken or (None if r["soft"] else f"{r['phase']}: {r['why']}")
        for e in h.log[self.said:]:
            ctx.tell("work.step", **{key: v for key, v in e.items() if key != "name"})
        self.said = len(h.log)
        return self._arms(ctx)

    # ---- what must survive an install
    def record(self):
        return {"yaw": self.yaw, "laid": self.laid, "start": self.start is not None and self.start.round(3).tolist(), "tries": self.tries, "past": self.past}

    def restore(self, r):
        if r["start"]:
            self.yaw, self.start, self.tries, self.past = r["yaw"], np.array(r["start"]), r["tries"], r.get("past", [])
            self.laid = r.get("laid")
