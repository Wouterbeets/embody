"""Wall cabinet doors, opened without a grip: OpenCabinet.

A wall cabinet's door hangs a finger's breadth past the cabinet floor, so its lower edge is free. The far hand (on the side of the free
edge) feels for the front of the door, presses a fingertip up against that edge and drags the door out by friction. The near hand (on the
side of the hinge) comes up behind the door and sweeps it round. When the near hand sweeps through air, the next try flicks the door half
open first and the near hand goes in from the front: for a tall machine that stands right under the door.

One door per visit: each has its own stance, a little toward its hinge. The first door of a pair ends with the reason "next door".
Read this in order: PHASES (what each step promises), Cabinet (what works.py sees), OpenLeaves (the motion), Steady (the arms).
Known not to work: a toaster oven or tall coffee machine right under the door (often), a microwave that juts out beside its free edge.
"""
import math
import numpy as np
from arms import ARM, DT, SIGN, TAU, WAIST, Arms, rot_log, yaw_mat

INDEX = (0.213, -0.005, 0.0285)              # tip of the finger nearest the robot when the palms face each other
MIDDLE = (0.213, -0.005, -0.0285)           # with the hand raised this one runs lower and further ahead
SEAM, DROP, BAR = 0.045, 0.188, 0.030        # a handle sits this far from its door's free edge, its middle above the lower edge, before the front
_L = lambda *q: {"l": np.array(q), "r": np.array(q) * (1, -1, -1, 1, -1, 1, -1)}
LOWEST = 1.375                                # m: wall cabinets hang 54 inches up or higher. A knob sits nearer the edge than a bar's middle, and the eye does not say which it saw
BACK, UP = _L(1.7, 0.35, 0.0, -1.0, 0.0, -1.45, 0.0), _L(-0.2, 0.60, 0.0, -1.0, 0.0, -0.9, 0.0)      # elbow behind, then fingers up before the shoulder: clear of the worktop


BEHIND = _L(1.2, 0.35, 0.0, 0.5, 0.0, -1.45, 0.0)          # upper arms back first: the hands must not swing through a drawer handle
BLADE = np.r_[0.0, 1.0, 1.7, np.zeros(4), 0.0, -1.0, -1.7, np.zeros(4)]        # fingers straight, thumbs folded into the palms


PRE = _L(-1.53, 1.06, -0.66, -0.54, -1.13, 0.24, 1.17)                           # hands level with the ears, a hand's breadth below a wall cabinet


FOLD = _L(-1.53, 1.06, -0.66, -1.0, -1.13, 0.24, 1.17)                          # on the way there with the elbow shut: 11 cm less swing over the worktop


# Postures read off tries that worked (kitchens 2, 4, 9), as the left arm: the hand at the free edge, and the one that comes up behind the leaf.
AT_EDGE = _L(-2.55, 0.60, -0.65, 1.0, -1.05, 0.13, 0.05)
BEHIND_LEAF = _L(-2.47, 0.25, 0.55, 1.0, 0.45, -0.26, 0.05)


class Steady(Arms):
    """Arms whose waist is told where to be, so two hands can work at once and neither swings the trunk under the other."""
    SHIFT_T = 0.35
    KNEE = 0.45
    TABLE, OVER, LIFT = 0.92, 0.13, 2.0                  # worktop height, how far above it an elbow stays (m), how firmly
    SOFT = 1.0                                          # least share of the angle's weight, when the place is 8 cm off
    NULL = 0.03                                          # pull toward the posture named in `rest`: without it the elbow flips under when the shoulder stops
    FREE, GIVE, FAR = 8.0, 0.015, 0.20                   # a hand on its way somewhere gives way above this force (N), this fast (m/s per N), at most this far
    PATIENT = 10                                         # the frame gives up at 15 counts of tipping; with raised arms the body still comes back from ten times that
    HEEL, DRAW = 0.03, 0.4                               # m left behind the pressure point when a hand on its way draws back, and how fast (m/s)
    TOP = -2.85                                          # how far back over the shoulder an upper arm may go

    def __init__(self, *a, **k):
        self.sit, self.high, self.over = 0.0, False, 0
        self.soft = {"l": False, "r": False}             # on its way, not at work: whatever it meets there is in the way, not the job
        self.given = {"l": np.zeros(3), "r": np.zeros(3)}
        self.bend, self.twist, self.rest, self.contact = 0.0, 0.0, None, INDEX
        self.push = {"l": np.zeros(3), "r": np.zeros(3)}
        self.shift = {"l": np.zeros(3), "r": np.zeros(3)}
        super().__init__(*a, **k)
        self.lo[23], self.hi[16] = -1.75, 1.75
        self.lo[[15, 22]] = self.TOP
        self.lo[16], self.hi[23] = 0.08, -0.08           # further in the upper arm lies on the torso and winds up

    def _reach(self, q, side, dt, waist):
        p, R, tool = self.goal[side]
        if self.line[side]:
            p, R = self.line[side].step(dt)
            self.goal[side] = (p, R, tool)
            if self.line[side].done:
                self.line[side] = None
        g, F = self.given[side], self.force[side]
        f = np.linalg.norm(F)
        g += dt * (self.GIVE * (f - self.FREE) * F / f if self.soft[side] and f > self.FREE else -1.5 * g)
        if self.soft[side] and self.meas is not None and self.margin < self.HEEL and (self.meas.com - self.sole) @ self.Yaw[:, 0] < 0:
            g -= dt * self.DRAW * self.Yaw[:, 0]             # going over the heels: off whatever it leans on, before the feet run out
        g *= min(1.0, self.FAR / max(np.linalg.norm(g), 1e-6))
        p = p + g
        s, ids = self.cmd, ARM[side]
        k = ids[-1]
        tip = s.O[k] + s.R[k] @ tool
        rw = self.rot_weight
        if self.meas is not None:                   # the real chest is never quite where the command body has it: aim from the real one
            a, b = self.meas, s
            off = a.O[14] + a.R[14] @ (b.R[14].T @ (tip - b.O[14])) - tip
            self.shift[side] += min(dt / self.SHIFT_T, 1.0) * (off - self.shift[side])
        tip = tip + self.shift[side]
        rw *= min(max(1.0 - (np.linalg.norm(p - tip) - 0.02) / 0.06, self.SOFT), 1.0)        # cannot reach: the angle gives way
        e = np.concatenate((np.clip(p - tip, -0.05, 0.05), np.clip(rw * rot_log(R @ s.R[k].T), -0.1, 0.1)))
        J = self.tree.jac(s, ids, tip - self.shift[side])
        J[3:] *= rw
        lift, e4 = np.zeros(7), ids[3]                # keep the elbow off the worktop with whatever freedom the hand leaves
        low = self.TABLE + self.OVER - s.O[e4][2]
        if self.high and low > 0:
            lift[:3] = self.LIFT * min(low, 0.1) * self.tree.jac(s, ids, s.O[e4])[2][:3]
        free = np.ones(7, bool)
        for _ in range(3):
            W = free.astype(float)
            A = np.linalg.inv((J * W) @ J.T + 4e-4 * np.eye(6))
            null = self.NULL * ((self.rest or PRE)[side] - q[ids]) * W + lift * W
            dq = W * (J.T @ (A @ (e - J @ null))) + null
            bad = free & ((q[ids] + dq < self.lo[ids]) & (dq < 0) | (q[ids] + dq > self.hi[ids]) & (dq > 0))
            if not bad.any():
                break
            free &= ~bad
        q[ids] += np.clip(np.where(free, dq, 0.0), -3.0 * dt, 3.0 * dt)
        return q

    def _forces(self, tau, s, grav):
        """Force on the hand from the motors, taken to act at the tip. Put at the palm it read 9 N of pull where there was 1."""
        for side in "lr":
            ids = ARM[side]
            k = ids[-1]
            J = self.tree.jac(s, ids, s.O[k] + s.R[k] @ self.tool(side, self.contact))[:3]
            f = np.linalg.solve(J @ J.T + 1e-3 * np.eye(3), J @ (grav[ids] - tau[ids]))
            self.force[side] += 0.10 * (f - self.force[side])

    def tick(self, state):
        """push: a force each hand is to exert (world, N), carried as torque from the waist out, so nothing winds up and letting go is instant."""
        out = super().tick(state)
        self.over = self.over + 1 if self.margin < -0.04 else 0
        self.tipping = self.over // self.PATIENT
        if self.n % self.EVERY == 0:
            for side, F in self.push.items():
                if F.any():
                    ids = np.concatenate((WAIST, ARM[side]))
                    k, s = ids[-1], self.meas
                    J = self.tree.jac(s, ids, s.O[k] + s.R[k] @ self.tool(side, self.contact))[:3]
                    out["tau"][ids] = np.clip(out["tau"][ids] + J.T @ F, -TAU[ids], TAU[ids])
        return out

    def _legs(self, q, dt):
        want = np.array((self.twist, 0.0, self.bend))
        q[WAIST] += np.clip(want - q[WAIST], -0.5 * dt, 0.5 * dt)
        knee = min(q[3], q[9])                               # a straight leg cannot hold the hips back: sit a little first
        self.sit += min(max((self.KNEE - knee) * 1.5, -0.02), 0.15) * dt
        self.sit = min(max(self.sit, 0.0), 0.08)
        self.h_now -= self.sit
        try:
            return super()._legs(q, dt)
        finally:
            self.h_now += self.sit


class Frame:
    """x right, y into the fixture, z up; origin on the floor under a given point, `yaw` the heading of a body that faces it."""

    def __init__(self, x, y, yaw):
        self.o, self.into, self.right = np.array((x, y, 0.0)), np.array((math.cos(yaw), math.sin(yaw), 0.0)), np.array((math.sin(yaw), -math.cos(yaw), 0.0))
        self.yaw = yaw

    def world(self, p):
        return self.o + p[0] * self.right + p[1] * self.into + np.array((0.0, 0.0, p[2]))

    def local(self, p):
        v = np.asarray(p, float) - self.o
        return np.array((v @ self.right, v @ self.into, v[2]))

    def hand(self, side, up, out=0.0):
        """Fingers point into the fixture and `up` (rad) from level, palms face each other, turned `out` away from the middle."""
        s = SIGN[side]
        c, n = math.cos(up), math.sin(up)
        x = c * (math.cos(out) * self.into + s * math.sin(out) * self.right) + np.array((0, 0, n))
        y = -(math.cos(out) * self.right - s * math.sin(out) * self.into)
        return np.stack((x, y, np.cross(x, y)), 1)


class Leaf:
    """One door: which way it opens and where its free edge is, in the fixture frame. sign +1: hinge on the right, the right hand's."""
    BEHIND = 0.04                                        # m from a leaf's front to the middle of a finger behind it

    def __init__(self, sign, edge, front, bottom, width=0.45):
        self.sign, self.edge, self.front, self.bottom, self.width = sign, edge, front, bottom, width
        self.side = "r" if sign > 0 else "l"
        self.felt, self.ajar = False, 0.0                              # how far it was left standing open by a try that failed

    def at(self, r, angle, behind=0.0, up=0.0):
        """A point r from the hinge on a leaf opened by angle; behind: toward the inside of the leaf."""
        c, s = math.cos(angle), math.sin(angle)
        x = self.width - r * c + behind * -s       # from the free edge toward the hinge, before mirroring
        y = -r * s + behind * c
        return np.array((self.edge + self.sign * x, self.front + y, self.bottom + up))


    def angle(self, p):
        """How far open a leaf is that rests on a finger at p."""
        y, x = self.front - p[1], self.width - self.sign * (p[0] - self.edge)
        return math.atan2(y, x) - math.asin(min(self.BEHIND / max(math.hypot(x, y), 0.05), 0.9))


OTHER = {"l": "r", "r": "l"}


self_done = object()


class OpenLeaves:
    """tick(state) -> command, on planted feet. status: busy, done.

    Two hands to a leaf, one leaf after the other: the far hand's finger drags the free edge out from below and holds it ajar,
    the near hand's finger comes up through the gap and sweeps the leaf wide."""

    FACT = {"raise": ("up",), "feel": ("front",), "grip": ("edge",), "pull": ("ajar",), "sweep": ("carried",), "fold": ("home",)}
    TRIES = 2                                            # with one leaf from one stance, each its own way; then the arms go home and the eye looks again. Doors that open do so at the first or second (42 of 43)
    CROSS = 0.4
    GAP, MORE = 0.42, 0.45
    TOES = 0.03                                          # m: weight kept forward while the hands rise. What they bump into shoves the robot over its heels
    TOES2 = 0.0
    FRONT, AJAR = 0.0, 0.17
    CARRIED = 2.5                                        # N felt on average while sweeping: a leaf gave 3.5 to 14, air 1.6 to 1.8
    WAIT = 0.15, 0.02                                    # where the working hand waits: this far before and above the lower edge
    UNDER = 0.05                                         # m below its place from where a hand comes up to it
    BOTH = 1.0
    FORE = 0.6                                           # the weight goes to the toes by this share of what the feet are too far off
    BACK_MAX = 0.030                                     # how far the weight goes back against a pull; further and the legs run straight
    LEAN, BOW, HEIGHT = 0.0, 0.15, 0.72
    TWIST, BEND, PITCH = 0.22, 0.38, 1.2
    END, OPEN = 1.78, 1.5                                # rad: how far the finger takes the leaf round, and what counts as open (the task wants 1.41)
    PART = 2.0                                           # N instead of CARRIED for a leaf that stood half open: it comes along only for the second half (2.2 in kitchen 13; air 1.2 to 2.0)
    STOP, FURTHER = 9.0, 0.16                            # N of side force that says the leaf stands against its stop; m the finger goes on toward the hinge (leaves are 0.37 to 0.66 wide, 0.45 is assumed)
    ELBOW_UP = -1.4                                      # rad: with the chest over the worktop an upper arm further down drives the elbow into it
    THICK = 0.03                                         # m, a door leaf
    UPWARD = 0.7                                         # rad the working hand points up from level
    FEEL = 0.040                                         # m above the lower edge where a fingertip feels for the front: the eye is 2 cm off, knobs sit elsewhere
    FLAT = 0.35                                          # the same over a tall thing on the worktop
    PARK = 0.18, 0.20, 0.09                              # where a hand with nothing to do waits: beside, before and below the edge
    EDGE, SHARE, PRESS = 0.06, 0.45, 15.0
    IN, DEEP, STROKE, KEEP, STAY = 0.17, 0.021, 0.28, 0.9, 0.36
    RAMP, SPEED, AHEAD, HOLD, FROM, BEHIND = 0.1, 0.5, 0.02, 0.35, 0.12, 0.025

    def __init__(self, arms, frame, leaves, done=None):
        self.a, self.f, self.leaves = arms, frame, leaves
        self.status, self.t, self.log = "busy", 0, []
        self.level = {"l": False, "r": False}
        self.phase, self.known = "raise", {k: False for ks in self.FACT.values() for k in ks}
        self.least = self.CARRIED
        self.again = False                                   # start with taking round a leaf that may stand half open
        self.near, self.done = False, {} if done is None else done
        self.plan = self._all()
        arms.fingers[:], arms.finger_kp[:], arms.finger_kd[:] = BLADE, 20.0, 0.6

    def tick(self, state):
        a = self.a
        if a.meas is None:
            return
        self.t += 1
        if self.status == "busy":
            try:
                next(self.plan)
            except StopIteration:
                self.status = "done"
        P = a.push["l"] + a.push["r"]
        want = -(max(P[2], 0.0) * self.f.into @ (0.5 * (a.where("l", INDEX)[0] + a.where("r", INDEX)[0]) - a.meas.com) + max(-P @ self.f.into, 0.0) * 1.35) / (a.tree.M * 9.81)
        a.lean[0] = min(max(want, -self.BACK_MAX), 0.0) + (min(max(self.FORE * (self.gap - self.GAP), self.TOES2), 0.04) if self.near else self.TOES)                    # what is pushed up and pulled out there weighs on the toes

    def say(self, side, what, **k):
        self.log.append({"t": round(self.t * DT, 2), "hand": side, "what": what, **{n: round(float(v), 3) for n, v in k.items()}})

    # ---- pieces
    def tip(self, side, tool=INDEX):
        return self.f.local(self.a.where(side, tool)[0])

    def hand(self, side, up, out=0.0):
        """As Frame.hand, seen from the chest, which is turned toward the leaf."""
        return self.f.hand(side, up, out - SIGN[side] * self.a.q[12])

    def _go(self, side, p, R=None, tool=INDEX, **kw):
        self.a.soft[side] = True
        self.a.reach(side, self.f.world(p), R, tool=tool, **kw)
        while self.a.moving(side):
            yield

    def _wait(self, s):
        for _ in range(int(s / DT)):
            yield

    def _up(self, sides):
        """Both hands from hanging to in front of the face, clear of the worktop."""
        for q in (BEHIND, BACK, UP):
            for s in sides:
                self.a.pose(s, q[s], 2.0)
            while any(self.a.moving(s) for s in sides):
                yield
        self.a.high = True
        far = OTHER[self.leaves[0].side]                     # the working hand starts from in front of the face: from lower down its elbow folds the wrong way
        first = "lr" if self.BOTH else far
        for q in (FOLD, PRE):
            for s in first:
                self.a.pose(s, q[s], 2.0)
            while any(self.a.moving(s) for s in first):
                yield
        l = self.leaves[0]                                   # held in place, not in angle: the bow that comes now must not carry it onto what stands there
        yield from self._both(self._park(OTHER[far]), self._go(far, l.at(l.width - self.EDGE, 0) + (0, -self.WAIT[0], self.WAIT[1]), speed=0.5))

    def _park(self, side):
        """Beside, before and below the lower edge: clear of what stands on the worktop."""
        p = np.array((SIGN[side] * self.PARK[0], -self.PARK[1], min(l.bottom for l in self.leaves) - self.PARK[2]))
        yield from self._go(side, p, self.hand(side, 1.0), speed=0.7)

    def _home(self, side, clear=0.0):
        """Out from under, then back in front of the face. clear: first this far toward the middle, off a leaf that stands open."""
        t = self.tip(side) - (SIGN[side] * clear, 0, 0)
        if clear:
            yield from self._go(side, t, speed=0.3)
        yield from self._go(side, t + (0, -0.02, -0.07), speed=0.5)
        yield from self._park(side)

    # ---- the job
    def _all(self):
        self.a.height = self.HEIGHT - (self.a.p[2] - 0.5 * (self.a.feet[0][0][2] + self.a.feet[1][0][2]))
        self.gap = self.leaves[0].front - self.f.local(self.a.meas.p)[1]; self.say("-", "gap", y=self.gap)
        self.phase = "raise"
        yield from self._up("lr")
        self.known["up"] = True
        self.a.hi[[15, 22]], self.a.high = self.ELBOW_UP, True
        self.near = True                                    # hips back, chest forward, knees straighter: 8 cm more reach
        self.a.bow, self.a.bend = self.BOW, self.BEND
        yield from self._wait(0.6)
        gap = self.gap
        turn = self.TWIST + min(max(5.0 * (gap - self.GAP), 0.0), self.MORE)     # kept further off by the cupboards below: the far shoulder goes in
        for l in self.leaves:
            self.a.twist = -turn * l.sign
            self.a.rest = {l.side: BEHIND_LEAF[l.side], OTHER[l.side]: AT_EDGE[OTHER[l.side]]}
            yield from self._wait(0.8)
            self.blocked = False
            for how in [self._round] * self.again + [None] * self.TRIES:
                self.least = self.CARRIED if how is None else self.PART
                if (yield from (how or (self._from_front if self.blocked or self.FRONT else self._walk_out))(l)):
                    yield from self._sweep(l)
                    held = self.a.force[l.side] @ self.f.right * -l.sign     # an open leaf pushes back, air does not
                    if held > 1.5 and self.drag > self.least:
                        self.done[l.side] = True
                        self._in("clear")
                        yield from self._home(l.side, 0.05)
                        break
                    self.blocked = how is None and not self.blocked      # swept through air: the near hand never got in. The other way next
                yield from self._both(self._home("l"), self._home("r"))
        yield from self._wait(0.3)
        self._in("fold")
        for F in self.a.push.values():
            F[:] = 0
        self.a.bow = self.a.bend = self.a.twist = self.a.height = 0.0
        self.near, self.a.rest, self.a.high = False, None, False
        for q in (UP, BACK):
            for s in "lr":
                self.a.pose(s, q[s], 2.0)
            while self.a.moving("l") or self.a.moving("r"):
                yield
        self.known["home"] = True

    @staticmethod
    def _both(*plans):
        plans = list(plans)
        while plans:
            plans = [p for p in plans if next(p, self_done) is not self_done]
            if plans:
                yield

    def _walk_out(self, l):
        """The far hand flicks the free edge out from below and holds it; the near hand's finger, waiting just under the leaf, comes
        up behind it. True when it is there."""
        s, d, a, f = l.side, OTHER[l.side], self.a, self.f
        r = l.width - self.IN
        wait = l.at(r, 0, behind=self.BEHIND, up=-0.030)
        R = self.hand(s, self.PITCH)
        a.reach(s, f.world(wait + (0, -0.12, -self.UNDER)), R, tool=INDEX, speed=0.6)
        if not (yield from self._feel(d, l)):
            return False
        wait = l.at(r, 0, behind=self.BEHIND, up=-0.030)
        yield from self._both(self._go(s, wait, R, speed=0.4), self._keep(self._grip(d, l, l.width - self.EDGE, l.ajar)))
        if not self.kept:
            return False
        y0, wait[2] = self.tip(d)[1] + (l.width - self.EDGE) * math.sin(l.ajar), l.bottom - 0.030
        self.kept, high, far = None, 0, 0.0
        pull, t, up = self._keep(self._pull(d, l, l.width - self.EDGE, l.ajar)), a.tool(s, INDEX), 0.0
        for k in range(int(2.5 / DT)):
            if self.kept is None:
                next(pull, None)
            out = y0 - self.tip(d)[1]
            if a.force[d][2] < -8.0:                         # a finger that slipped off flies on without the leaf
                far = max(far, out)
            if out > self.FROM or up or out > self.FROM - 0.035 and k * DT > 1.8:
                up, a.soft[s] = min(up + 0.6 * DT, 0.08), False
                mid = l.front + 0.5 * (2 * self.THICK - far * r / (l.width - self.EDGE))      # halfway between the leaf's back and the cabinet
                wait[1] += min(max(min(mid, wait[1]) - wait[1], -0.4 * DT), 0.0)
            a.goal[s] = (f.world(wait + (0, 0, up)), self.hand(s, self.PITCH), t)
            tip = self.tip(s)
            high = high + 1 if tip[2] > l.bottom + 0.015 and up > 0.05 else 0
            if tip[2] > l.bottom + 0.035 or high * DT > 0.15:
                self.say(s, "behind", y=tip[1], z=tip[2] - l.bottom, out=out)
                self.q0 = max(out, 0.05) / l.width
                return True
            if self.kept and self.kept[1] == "slipped" and not up:
                break
            yield
        self.say(s, "missed", y=tip[1], z=tip[2] - l.bottom, out=out)
        if out < 0.15:
            return False
        a.push[d][:] = 0
        return (yield from self._round(l))                   # it may well stand open by itself by now

    def _round(self, l):
        """The near hand goes in under a leaf that stands open already, and up behind it."""
        home, self.q0 = self._home(OTHER[l.side]), 0.6
        for up in (-0.05, 0.05):
            yield from self._both(self._go(l.side, l.at(l.width - self.IN, self.q0, behind=0.10, up=up), self.hand(l.side, self.PITCH), speed=0.5), home)
        return True

    def _from_front(self, l):
        """For a tall thing standing right under the leaf, where no hand comes up from below: the far hand flicks the leaf half open, where
        it stays for a second or two, and the near hand, waiting in front and high, goes in under it without ever reaching the cabinet."""
        s, d, a, f = l.side, OTHER[l.side], self.a, self.f
        r = l.width - self.IN
        a.soft[s] = True
        a.reach(s, f.world(l.at(r, 0) + (0, -0.15, -0.06)), self.hand(s, self.PITCH), tool=INDEX, speed=0.6)
        if not (yield from self._feel(d, l)):
            return False
        if not (yield from self._grip(d, l, l.width - self.EDGE, l.ajar)):
            return False
        e, y0, self.kept, out = l.width - self.EDGE, self.tip(d)[1] + (l.width - self.EDGE) * math.sin(l.ajar), None, 0.0
        pull = self._keep(self._pull(d, l, e, l.ajar))
        for k in range(int(3.0 / DT)):                       # until the leaf is far enough out, or will come no further
            next(pull, None)
            out = max(out, y0 - self.tip(d)[1])
            if out > self.AJAR or self.kept:
                break
            yield
        self.say(d, "ajar", out=out, slipped=bool(self.kept) and self.kept[1] == "slipped")
        if out < 0.10:
            a.push[d][:] = 0
            yield from self._go(d, self.tip(d) + (0, -0.03, -0.05), speed=0.5)
            return False

        def hold():
            for _ in pull:
                yield
        self.q0 = max(math.asin(min(out / e, 0.9)) - 0.08, 0.15)         # the far hand holds it meanwhile
        p = l.at(r, self.q0, behind=0.09, up=-0.035)
        yield from self._both(self._go(s, p, self.hand(s, self.PITCH), speed=0.8), hold())
        yield from self._settle(s, p, tol=0.025, most=0.4)
        yield from self._go(s, p + (0, 0, 0.09), self.hand(s, self.PITCH), speed=0.6)
        tip = self.tip(s)
        self.say(s, "in", y=tip[1], z=tip[2] - l.bottom, q=l.angle(tip))
        return True

    def _in(self, phase):
        self.phase = phase
        for fact in self.FACT.get(phase, ()):
            self.known[fact] = False

    def _keep(self, plan):
        self.kept = yield from plan

    def _settle(self, s, p, tol=0.012, most=1.5, tool=INDEX):
        """Wait until the hand has stopped swinging from the move: a press now would land beside the place."""
        still, z = 0, self.tip(s, tool)[2]
        for k in range(int(most / DT)):
            tip = self.tip(s, tool)
            e, slow = tip - p, abs(tip[2] - z) < 0.06 * DT * 20
            z += (tip[2] - z) / 20
            still = still + 1 if abs(e[0]) < tol and abs(e[1]) < tol and slow else 0
            if still * DT > 0.10:
                return
            yield

    def _feel(self, s, l):
        """Where the front of the leaf really is: a fingertip goes in just above the lower edge until it stops."""
        self._in("feel")
        f, a = self.f, self.a
        r, R, t = l.width - self.EDGE - 0.045, self.hand(s, self.UPWARD, -self.CROSS), a.tool(s, MIDDLE)
        p = l.at(r, 0, up=self.FEEL) + (0, -0.055, 0)
        yield from self._go(s, p + (0, -0.03, -self.UNDER), R, MIDDLE, speed=0.6)
        yield from self._go(s, p, R, MIDDLE, speed=0.45)
        yield from self._settle(s, p, tool=MIDDLE)
        a.soft[s] = False
        for k in range(int(1.6 / DT)):
            tip = self.tip(s, MIDDLE)
            p[1] = min(p[1] + 0.09 * DT, tip[1] + 0.03)
            a.goal[s] = (f.world(p), R, t)
            if p[1] - tip[1] > 0.024 and a.force[s] @ f.into < -3.0:
                break
            if tip[1] > l.front + 0.05:                     # under it: the leaf hangs higher than thought
                l.bottom = max(l.bottom, tip[2] + 0.012)
                self.say(s, "went under", y=tip[1], z=tip[2])
                yield from self._go(s, tip + (0, -0.09, 0), R, MIDDLE, speed=0.5)
                return False
            yield
        self.say(s, "front", y=tip[1], was=l.front, f=a.force[s] @ f.into)
        gap = l.front - tip[1] - 0.009
        if gap > 0.05 and l.felt:                              # it stopped short: the leaf stands open a little since the last try
            l.ajar = math.asin(min(gap / r, 0.9))
        else:
            l.front, l.ajar, l.felt = tip[1] + 0.009, 0.0, True
        self.known["front"] = True
        yield from self._go(s, p + (0, tip[1] - p[1] - 0.03, 0), R, MIDDLE, speed=0.3)
        yield from self._go(s, p + (0, tip[1] - p[1] - 0.03, -0.085), R, MIDDLE, speed=0.5)
        return True

    def _grip(self, s, l, r, angle):
        """A fingertip under the edge, r from the hinge, pressing up. Where it stops is the edge."""
        self._in("grip")
        f, a = self.f, self.a
        R, t = self.hand(s, self.FLAT if self.level[s] else self.UPWARD, -self.CROSS), a.tool(s, INDEX)
        p = l.at(r, angle, behind=self.DEEP, up=-0.045)
        yield from self._go(s, p, R, speed=0.4)
        yield from self._settle(s, p)
        flat, a.soft[s] = 0, False
        for k in range(int(1.2 / DT)):
            u, tip = min(k * DT / 0.4, 1.0), self.tip(s)
            a.push[s][:] = (0.0, 0.0, u * self.PRESS)
            p[2] = min(p[2] + 0.12 * DT, tip[2] + 0.012)
            a.goal[s] = (f.world(p), R, t)
            flat = flat + 1 if a.force[s][2] < -0.6 * self.PRESS and u == 1.0 else 0
            if tip[2] > l.bottom + (0.032 if tip[1] < l.front else 0.070) or flat * DT > 0.12:      # under it and no edge yet: it hangs higher than thought
                break
            yield
        self.say(s, "grip", fz=a.force[s][2], z=tip[2] - l.bottom, y=tip[1], want=p[1])
        if tip[1] < l.front:                              # still before the leaf: what stands below stops the wrist. A flatter hand next time
            self.level[s] = not self.level[s]
            return False
        if flat * DT <= 0.12:
            return False
        l.bottom = tip[2] + 0.006
        self.known["edge"] = True
        yield                                                # a tick for the frame to see it
        return True

    def _let_go(self, s):
        a, t = self.a, self.tip(s)
        a.push[s][:] = 0
        yield from self._go(s, (t[0], t[1], t[2] - 0.045), speed=0.5)

    def _pull(self, s, l, r, angle, seconds=4.0):
        """Out, with a set share of the press; the place asked for only runs a little ahead of the place reached."""
        self._in("pull")
        f, a = self.f, self.a
        t, y0 = a.tool(s, INDEX), self.tip(s)[1]
        p = f.local(a.goal[s][0])
        q = angle
        for k in range(int(seconds / DT)):
            tip = self.tip(s)
            q = max(q, math.asin(min(math.sin(angle) + self.KEEP * (y0 - tip[1]) / r, 0.95)))
            out = f.right * (math.sin(q) * l.sign) - f.into * math.cos(q)         # square to the leaf
            a.push[s][:] = np.array((0, 0, self.PRESS)) + min(k * DT / self.RAMP, 1.0) * min(self.SHARE * (1.0 + 0.5 * k * DT), 0.75) * self.PRESS * out
            p[1] = max(p[1] - self.SPEED * DT, tip[1] - self.AHEAD)
            p[0] += min(max(1.5 * DT * (tip[0] - p[0]), -0.3 * DT), 0.3 * DT)
            a.goal[s] = (f.world(p), self.hand(s, self.FLAT if self.level[s] else self.UPWARD, -self.CROSS), t)
            if tip[2] > l.bottom + 0.015:
                return q, "slipped"
            self.known["ajar"] = self.known["ajar"] or bool(y0 - tip[1] > self.FROM)
            if y0 - tip[1] > self.STROKE:
                break
            yield
        a.push[s][:] = np.array((0, 0, self.PRESS)) + self.HOLD * self.PRESS * out     # hold it there
        p[:2] = tip[:2]
        a.goal[s] = (f.world(p), a.goal[s][1], t)
        return q, "pulled"

    def _sweep(self, l, seconds=2.6):
        """The finger behind the leaf takes it round to a right angle and a little more."""
        self._in("sweep")
        s, f, a = l.side, self.f, self.a
        a.push["l"][:] = a.push["r"][:] = 0
        home = self._home(OTHER[s]) if self.a.goal[OTHER[s]] else iter(())
        p0, t, n = f.local(a.goal[s][0]), a.tool(s, INDEX), int(seconds / DT)
        r0, q0, a.soft[s] = l.width - self.IN, self.q0, False
        b0, drag = (p0 - l.at(r0, q0))[1], 0.0
        for k in range(n):
            u = k / n
            if u < 0.6:                                      # what the leaf does to the finger that carries it: air does nothing
                drag += np.linalg.norm(a.force[s][:2]) / (0.6 * n)
            p = l.at(r0 + (0.26 - r0) * u, q0 + (self.END - q0) * u, up=0.06) + (0, b0 * max(1 - 3 * u, 0.0), 0)
            a.goal[s] = (f.world(p), self.hand(s, self.PITCH, 0.6 * u), t)
            next(home, None)
            yield
        if drag > self.least:                              # a leaf wider than thought is not round yet: on toward the hinge, until it stands against its stop
            p, firm = p + (0, 0, 0), 0
            for k in range(int(1.2 / DT)):
                firm = firm + 1 if a.force[s] @ f.right * l.sign < -self.STOP else 0
                if firm * DT > 0.08:
                    break
                a.goal[s] = (f.world(p + (l.sign * min(0.20 * k * DT, self.FURTHER), 0, 0)), self.hand(s, self.PITCH, 0.6), t)
                next(home, None)
                yield
        self.say(s, "wide", fx=a.force[s] @ f.right, q=l.angle(self.tip(s)), drag=drag)
        self.drag, self.known["carried"] = drag, bool(drag > self.least)
        yield


# What each step promises. All but the first are soft: the plan repairs a miss itself, up to TRIES times, and says so in its log.
PHASES = {"raise": {"expect": {"up": True}, "within": 3500},                                              # both hands up in front of the face, over the worktop
          "feel": {"expect": {"front": True}, "within": 3500, "soft": True},                              # a fingertip met the front of the door
          "grip": {"expect": {"edge": True}, "within": 2500, "soft": True},                               # it presses up against the lower edge
          "pull": {"expect": {"ajar": True}, "within": 2500, "soft": True},                               # and the door came along by 12 cm
          "sweep": {"expect": {"carried": True}, "within": 3500, "soft": True},                           # the near hand felt the door on its finger
          "fold": {"expect": {"home": True}, "within": 2500, "soft": True}}                               # arms back the way they came


class Cabinet:
    """Works on one door: spot is the middle of its handle."""
    PHASES, ARMS, BOTH, HOME = PHASES, Steady, True, BACK
    SIDE, BEFORE = 0.08, 0.40                            # pelvis: from the free edge toward the hinge, and before the handle (the worktop juts out 0.23)
    APART = 0.035, 0.14                                  # m between the two handles of a pair (0.06 to 0.12 in the free kitchens; the eye saw the 0.06 of kitchen 20 as 0.042)
    PAIR = 0.12                                          # a handle this near the line the robot was laid down on is one of two; the line runs through the cabinet's middle

    @classmethod
    def aim(cls, way, spot, line, yaw, past, seen=()):
        """Which door. spot: the handle the eye gave; line: a point on the line it was laid down on; seen: every handle the eye is sure of.
        -> way with side, how, the spot to work on, and "centre", the middle of a pair."""
        ahead, right, done, centre = np.array((math.cos(yaw), math.sin(yaw))), np.array((math.sin(yaw), -math.cos(yaw))), set(), None
        for m in past:
            if m["why"] == "slipped":                        # both seemed open and it was not enough: from the start
                done.clear()
            elif m["why"] == "next door":
                done.add(m["side"])
            if m.get("centre") and np.linalg.norm(spot[:2] - m["centre"]) < 0.12:      # its other half may stand open by now and not be seen there
                centre = np.array(m["centre"])
        for p in seen:                                       # two handles side by side are a pair, wherever the robot was laid down
            d = p - spot
            if cls.APART[0] < abs(d[:2] @ right) < cls.APART[1] and abs(d[:2] @ ahead) < 0.05 and abs(d[2]) < 0.04 and centre is None:
                centre = (spot + 0.5 * d)[:2]
        again = {}
        for m in past:                                       # a door tried in vain may stand half open: then no far hand finds its edge, and the near hand alone takes it round
            if m["why"] == "slipped":                        # both came round but not far enough
                again = {"l": True, "r": True}
                continue
            again[m["side"]] = m["why"] not in ("next door", "out of reach") or again.get(m["side"], False) and m["why"] != "next door"
        way = {**way, "back": 0.0}                           # further off after tipping is no help: from 5 cm further back the finger does not get under the edge
        x = float((spot[:2] - line) @ right)
        if centre is None and abs(x) <= cls.PAIR:            # one handle seen, near the line: the line is the middle of a pair
            centre = spot[:2] - x * right
        if centre is None:                                   # one door: hinged on the far side from its handle
            side = "l" if x > 0 else "r"
            return {**way, "side": side, "how": {"last": True, "again": again.get(side, False)}, "spot": spot, "centre": None}
        x = float((spot[:2] - centre) @ right)
        side = "r" if x > 0 else "l"
        if side in done or not done and side == "l":         # the other one of the two: the same distance on the other side of the middle. The right one first
            side, spot = OTHER[side], spot - np.array((*(2 * x * right), 0.0))
        return {**way, "side": side, "how": {"last": bool(done), "again": again.get(side, False)}, "spot": spot, "centre": np.round(centre, 3).tolist()}

    @classmethod
    def stance(cls, plan, spot, yaw, side):
        f, sign = Frame(spot[0], spot[1], yaw), 1 if side == "r" else -1
        p = f.world((sign * (cls.SIDE - SEAM), -cls.BEFORE, 0.0))
        return p[0], p[1], yaw

    def __init__(self, arms, side):
        self.a, self.side, self.status, self.why, self.run, self.log = arms, side, "busy", "", None, []

    def start(self, plan, spot, yaw, success, last=True, again=False):
        sign = 1 if self.side == "r" else -1
        leaf = Leaf(sign, -sign * SEAM, BAR, max(spot[2] - DROP, LOWEST))
        self.run, self.last = OpenLeaves(self.a, Frame(spot[0], spot[1], yaw), [leaf]), last
        self.run.again = again
        self.log = self.run.log

    def tick(self, state):
        """Before arms.tick, which the frame calls."""
        r = self.run
        r.tick(state)
        if r.status == "done":
            opened = self.side in r.done
            self.status = "done" if opened and self.last else "failed"
            self.why = "" if opened and self.last else "next door" if opened else "door not opened"

    @property
    def phase(self):
        return self.run.phase

    def facts(self):
        return self.run.known

    def numbers(self):
        l = self.run.leaves[0]
        return {"front": round(float(l.front), 3), "edge_z": round(float(l.bottom), 3), "drag": round(float(getattr(self.run, "drag", 0.0)), 1), "margin": round(float(self.a.margin), 3)}
