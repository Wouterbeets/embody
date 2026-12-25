"""Doors above the worktop, opened without a grip.

A wall cabinet's door hangs a finger's breadth past the cabinet floor, so its lower edge is free. A fingertip pressed up against that
edge drags the door out by friction, past the angle where it stays open; then the same fingers rise behind the leaf and push it wide.
Each leaf has its own hand, so a pair is opened in one go and the two loads cancel.
"""
import math
import numpy as np
from arms import Arms, ARM, HAND, SIGN, DT, TAU, WAIST, rot_log, yaw_mat

INDEX = (0.213, -0.005, 0.0285)              # tip of the finger nearest the robot when the palms face each other
SEAM, DROP, BAR = 0.045, 0.188, 0.030        # a handle sits this far from its door's free edge, its middle above the lower edge, before the front
_L = lambda *q: {"l": np.array(q), "r": np.array(q) * (1, -1, -1, 1, -1, 1, -1)}
BACK, UP = _L(1.05, 0.35, 0.0, -1.0, 0.0, -1.45, 0.0), _L(-0.2, 0.60, 0.0, -1.0, 0.0, -0.9, 0.0)      # elbow behind, then fingers up before the shoulder: clear of the worktop


BLADE = np.r_[0.0, 1.0, 1.7, np.zeros(4), 0.0, -1.0, -1.7, np.zeros(4)]        # fingers straight, thumbs folded into the palms


PRE = _L(-1.53, 1.06, -0.66, -0.54, -1.13, 0.24, 1.17)                           # hands level with the ears, a hand's breadth below a wall cabinet


class Steady(Arms):
    """Arms whose waist is told where to be, so two hands can work at once and neither swings the trunk under the other."""

    def __init__(self, *a, **k):
        self.bend, self.twist, self.rest, self.contact = 0.0, 0.0, None, INDEX
        self.push = {"l": np.zeros(3), "r": np.zeros(3)}
        self.shift = {"l": np.zeros(3), "r": np.zeros(3)}
        super().__init__(*a, **k)
        self.lo[23], self.hi[16] = -1.75, 1.75
        self.lo[16], self.hi[23] = 0.08, -0.08           # further in the upper arm lies on the torso and winds up

    def _reach(self, q, side, dt, waist):
        p, R, tool = self.goal[side]
        if self.line[side]:
            p, R = self.line[side].step(dt)
            self.goal[side] = (p, R, tool)
            if self.line[side].done:
                self.line[side] = None
        s, ids = self.cmd, ARM[side]
        k = ids[-1]
        tip = s.O[k] + s.R[k] @ tool
        rw = self.rot_weight
        if self.meas is not None:                   # the real chest is never quite where the command body has it: aim from the real one
            a, b = self.meas, s
            off = a.O[14] + a.R[14] @ (b.R[14].T @ (tip - b.O[14])) - tip
            self.shift[side] += min(dt / 0.12, 1.0) * (off - self.shift[side])
        tip = tip + self.shift[side]
        e = np.concatenate((np.clip(p - tip, -0.05, 0.05), np.clip(rw * rot_log(R @ s.R[k].T), -0.1, 0.1)))
        J = self.tree.jac(s, ids, tip - self.shift[side])
        J[3:] *= rw
        free = np.ones(7, bool)
        for _ in range(3):
            W = free.astype(float)
            A = np.linalg.inv((J * W) @ J.T + 4e-4 * np.eye(6))
            null = 0.01 * ((self.rest or PRE)[side] - q[ids]) * W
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
        return super()._legs(q, dt)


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

    def __init__(self, sign, edge, front, bottom, width=0.45):
        self.sign, self.edge, self.front, self.bottom, self.width = sign, edge, front, bottom, width
        self.side = "r" if sign > 0 else "l"

    def at(self, r, angle, behind=0.0, up=0.0):
        """A point r from the hinge on a leaf opened by angle; behind: toward the inside of the leaf."""
        c, s = math.cos(angle), math.sin(angle)
        x = self.width - r * c + behind * -s       # from the free edge toward the hinge, before mirroring
        y = -r * s + behind * c
        return np.array((self.edge + self.sign * x, self.front + y, self.bottom + up))


def cabinet_leaves(handles, single=None):
    """handles: [(x, y, z)] in the fixture frame. One handle: `single` is the side of its hinge, +1 right."""
    hs = sorted(handles, key=lambda h: h[0])
    y, z = float(np.mean([h[1] for h in hs])) + BAR, float(np.mean([h[2] for h in hs])) - DROP
    if len(hs) == 2:
        return [Leaf(-1, hs[0][0] + SEAM, y, z), Leaf(1, hs[1][0] - SEAM, y, z)]
    return [Leaf(single, hs[0][0] - single * SEAM, y, z)]


OTHER = {"l": "r", "r": "l"}


class OpenLeaves:
    """tick(state) -> command, on planted feet. status: busy, done.

    Two hands to a leaf, one leaf after the other: the far hand's finger drags the free edge out from below and holds it ajar,
    the near hand's finger comes up through the gap and sweeps the leaf wide."""

    TWIST, BEND, PITCH = 0.3, 0.38, 0.8
    EDGE, SHARE, PRESS = 0.06, 0.45, 15.0
    FROM, FAR, IN = 0.06, 0.11, 0.14

    def __init__(self, arms, frame, leaves):
        self.a, self.f, self.leaves = arms, frame, leaves
        self.status, self.t, self.log = "busy", 0, []
        self.plan = self._all()
        arms.fingers[:], arms.finger_kp[:], arms.finger_kd[:] = BLADE, 20.0, 0.6

    def tick(self, state):
        a = self.a
        if a.meas is None:
            return a.tick(state)
        self.t += 1
        if self.status == "busy":
            try:
                next(self.plan)
            except StopIteration:
                self.status = "done"
        P = a.push["l"] + a.push["r"]
        want = -(max(P[2], 0.0) * self.f.into @ (0.5 * (a.where("l", INDEX)[0] + a.where("r", INDEX)[0]) - a.meas.com) + max(-P @ self.f.into, 0.0) * 1.35) / (a.tree.M * 9.81)
        a.lean[0] = min(max(want, -0.055), 0.0)                    # what is pushed up and pulled out there weighs on the toes
        return a.tick(state)

    def say(self, side, what, **k):
        self.log.append((round(self.t * DT, 2), side, what, {n: round(float(v), 3) for n, v in k.items()}))

    # ---- pieces
    def tip(self, side):
        return self.f.local(self.a.where(side, INDEX)[0])

    def hand(self, side, up, out=0.0):
        """As Frame.hand, seen from the chest, which is turned toward the leaf."""
        return self.f.hand(side, up, out - SIGN[side] * self.a.q[12])

    def _go(self, side, p, R=None, **kw):
        self.a.reach(side, self.f.world(p), R, tool=INDEX, **kw)
        while self.a.moving(side):
            yield

    def _wait(self, s):
        for _ in range(int(s / DT)):
            yield

    def _up(self, sides):
        """Both hands from hanging to in front of the face, clear of the worktop."""
        for q in (BACK, UP, PRE):
            for s in sides:
                self.a.pose(s, q[s], 2.0)
            while any(self.a.moving(s) for s in sides):
                yield

    def _home(self, side):
        """Out from under, then back in front of the face."""
        t = self.tip(side)
        yield from self._go(side, t + (0, -0.02, -0.05), speed=0.5)
        self.a.pose(side, PRE[side], 1.5)

    # ---- the job
    def _all(self):
        self.a.bend = self.BEND
        yield from self._up("lr")
        for l in self.leaves:
            self.a.twist = -self.TWIST * l.sign
            yield from self._wait(self.TWIST / 0.5)
            for turn in range(3):
                if (yield from self._drag(l)):
                    yield from self._sweep(l)
                    break
                self.a.push[OTHER[l.side]][:] = 0
                yield from self._home(OTHER[l.side])
        yield from self._wait(0.3)

    def _drag(self, l, deep=0.02, rise=0.034, seconds=5.0):
        """Press a fingertip up against the free edge and pull with a set share of that; the place asked for only runs a little
        ahead of the place reached. True when the leaf has come along."""
        s, f, a = OTHER[l.side], self.f, self.a
        r = l.width - self.EDGE
        R, t = self.hand(s, 0.7), a.tool(s, INDEX)
        yield from self._go(s, l.at(r, 0, up=-0.10) + (0, -0.10, 0), R, speed=0.6)
        p = l.at(r, 0, behind=deep, up=-0.030)
        yield from self._go(s, p, R, speed=0.4)
        z = p[2]
        for k in range(int(0.7 / DT)):
            u = min(k * DT / 0.4, 1.0)
            a.push[s][:] = (0.0, 0.0, u * self.PRESS)
            p[2] = z + rise * u
            a.goal[s] = (f.world(p), R, t)
            yield
        tip = self.tip(s)
        self.say(s, "pressed", fz=a.force[s][2], z=tip[2])
        if tip[2] > l.bottom + 0.02:
            return False
        y0, in_, share = tip[1], None, self.SHARE
        near = l.at(l.width - self.IN, 0, up=-0.08) + (0, -0.03, 0)
        a.reach(l.side, f.world(near), self.hand(l.side, self.PITCH), tool=INDEX, seconds=1.5)
        for k in range(int(seconds / DT)):
            tip = self.tip(s)
            a.push[s][:] = np.array((0, 0, self.PRESS)) - min(k * DT, 1.0) * share * self.PRESS * f.into
            p[1] = max(p[1] - 0.08 * DT, tip[1] - 0.012)
            p[0] += min(max(1.5 * DT * (tip[0] - p[0]), -0.1 * DT), 0.1 * DT)
            a.goal[s] = (f.world(p), self.hand(s, 0.7 + min(1.5 * max(y0 - tip[1], 0.0), 0.2)), t)
            if tip[2] > l.bottom + 0.02:
                self.say(s, "slipped", y=tip[1])
                return False
            self.pulled = y0 - tip[1]
            if self.pulled > self.FROM and in_ is None:
                self.say(s, "ajar", fz=a.force[s][2], y=tip[1])
                in_ = self._hook(l)
            if in_ is not None:
                try:
                    next(in_)
                except StopIteration as e:
                    if e.value:
                        return True
                    break
            if self.pulled > self.FAR:                  # far enough: only hold it now
                p[1] = max(p[1], tip[1])
                share = min(share, 0.2)
            yield
        return False

    def _hook(self, l):
        """The near hand's finger, waiting below, goes in and up behind the leaf while the other still holds it."""
        s, a = l.side, self.a
        a.line[s] = None
        r, t = l.width - self.IN, a.tool(s, INDEX)
        p = self.tip(s)
        for k in range(int(1.6 / DT)):
            gap = r * math.sin(self.pulled / (l.width - 0.06))
            want = l.at(r, 0, behind=0.03 - 0.5 * gap)
            under = np.hypot(*(self.tip(s) - want)[:2]) < 0.02 or p[2] > l.bottom
            want[2] += 0.045 if under else -0.03
            v = want - p
            p += v * min(1.0, 0.35 * DT / max(np.linalg.norm(v), 1e-9))
            a.goal[s] = (self.f.world(p), self.hand(s, self.PITCH), t)
            if self.tip(s)[2] > l.bottom + 0.03:
                break
            yield
        q = self.tip(s)
        self.say(s, "hooked", z=q[2] - l.bottom, y=q[1], gap=gap)
        self.q0 = 0.5 * self.pulled / (l.width - 0.06)
        return q[2] > l.bottom + 0.02

    def _sweep(self, l, seconds=2.8):
        """The finger behind the leaf takes it round to a right angle and a little more."""
        s, d, f, a = l.side, OTHER[l.side], self.f, self.a
        a.push[d][:] = 0
        home = self._home(d)
        p0 = f.local(a.goal[s][0])
        r0, t, n = l.width - self.IN, a.tool(s, INDEX), int(seconds / DT)
        for k in range(n):
            u = k / n
            p = l.at(r0 + (0.26 - r0) * u, self.q0 + (1.66 - self.q0) * u, up=p0[2] - l.bottom + 0.02 * u)
            a.goal[s] = (f.world(p), self.hand(s, self.PITCH, 0.6 * u), t)
            next(home, None)
            yield
        for _ in home:
            yield
        self.say(s, "wide", fx=a.force[s] @ f.right)
