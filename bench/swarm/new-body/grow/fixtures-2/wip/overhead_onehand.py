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
        self.bend, self.rest, self.contact = 0.0, None, INDEX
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
        want = np.array((0.0, 0.0, self.bend))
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


class OpenLeaves:
    """tick(state) -> command, on planted feet. status: busy, done."""

    def __init__(self, arms, frame, leaves, press=15.0):
        self.a, self.f, self.leaves, self.press = arms, frame, leaves, press
        self.status, self.t, self.log = "busy", 0, []
        self.turn = [l.side for l in leaves]                  # one leaf after the other: two pulls at once are more than the heels can hold
        self.plans = {l.side: self._leaf(l) for l in leaves}
        self.lift = {"l": 0.0, "r": 0.0}
        arms.fingers[:], arms.finger_kp[:], arms.finger_kd[:] = BLADE, 20.0, 0.6

    def tick(self, state):
        a = self.a
        if a.meas is None:
            return a.tick(state)
        self.t += 1
        for side, p in list(self.plans.items()):
            try:
                next(p)
            except StopIteration:
                del self.plans[side]
        if not self.plans:
            self.status = "done"
        P = a.push["l"] + a.push["r"]
        want = -(max(P[2], 0.0) * self.f.into @ (0.5 * (a.where("l", INDEX)[0] + a.where("r", INDEX)[0]) - a.meas.com) + max(-P @ self.f.into, 0.0) * 1.35) / (a.tree.M * 9.81)
        a.lean[0] = min(max(want, -0.055), 0.0)                    # what is pushed up and pulled out there weighs on the toes
        return a.tick(state)

    def say(self, side, what, **k):
        self.log.append((round(self.t * DT, 2), side, what, {n: round(float(v), 3) for n, v in k.items()}))

    # ---- pieces
    def _go(self, side, p, R=None, tool=INDEX, wait=True, **kw):
        self.a.reach(side, self.f.world(p), R, tool=tool, **kw)
        n = 0
        while wait and self.a.moving(side) and n < 3000:
            n += 1
            yield

    def _wait(self, s):
        for _ in range(int(s / DT)):
            yield

    def _track(self, side, points, R, seconds, press=0.0, stop=None):
        """Follow a path given as a function of 0..1, pressing up with a set force. The goal is set directly: no line in between."""
        a, n, up = self.a, int(seconds / DT), self.lift[side]
        a.line[side] = None
        t = a.tool(side, INDEX)
        for k in range(n):
            p = self.f.world(points(k / n))
            if press:
                up = min(max(up + (press + a.force[side][2]) * 0.03 * DT, -0.01), 0.14)      # force is what the world does to the hand: down is negative
            a.goal[side] = (p + np.array((0, 0, up)), R(k / n) if callable(R) else R, t)
            self.lift[side] = up
            if stop and stop(k / n):
                return True
            yield
        return False

    # ---- one leaf
    def _leaf(self, l, deep=0.02, r_in=0.07, pull=0.16, slow=1.3, hook=0.045):
        s, f, a = l.side, self.f, self.a
        a.bend = 0.25
        for q in (BACK, UP, PRE):
            a.pose(s, q[s], 2.0)
            while a.moving(s):
                yield
        while self.turn[0] != s:
            yield
        r = l.width - r_in
        R = f.hand(s, 0.7)
        yield from self._go(s, l.at(r, 0, up=-0.10) + (0, -0.10, 0), R, speed=0.6)
        start = l.at(r, 0, behind=deep, up=-0.030)
        yield from self._go(s, start, R, speed=0.4)
        for k in range(int(0.7 / DT)):
            u = min(k * DT / 0.4, 1.0)
            a.push[s][:] = (0.0, 0.0, u * self.press)
            a.goal[s] = (f.world(start + (0, 0, 0.034 * u)), R, a.tool(s, INDEX))
            yield
        self.say(s, "pressed", fz=a.force[s][2], z=f.local(a.where(s, INDEX)[0])[2])
        # straight out, no harder than the fingertip's friction bears; sideways the hand goes where the leaf takes it
        yield from self._drag(l, start)
        a.push[s][:] = 0
        self.say(s, "dragged", fz=a.force[s][2], y=f.local(a.where(s, INDEX)[0])[1])
        # let go, slip the finger behind the leaf before it falls shut, and lift
        tip = f.local(a.where(s, INDEX)[0])
        R = f.hand(s, 0.9)
        a.goal[s] = (f.world(tip), R, a.tool(s, INDEX))
        for y, z, sec in ((0.3 * hook, -0.012, 0.08), (hook, -0.008, 0.12), (hook, 0.045, 0.12)):
            yield from self._go(s, (tip[0], tip[1] + y, l.bottom + z), R, seconds=sec)
        self.say(s, "hooked", z=f.local(a.where(s, INDEX)[0])[2], y=f.local(a.where(s, INDEX)[0])[1])
        yield from self._track_free(l)
        self.say(s, "wide", fx=a.force[s] @ f.right)
        self.turn.remove(s)
        yield from self._wait(0.3)

    def _drag(self, l, start, far=0.20, share=0.45, seconds=4.0):
        """Pull with a set share of the press; the place asked for only runs a little ahead of the place reached."""
        s, f, a = l.side, self.f, self.a
        t, p = a.tool(s, INDEX), start + (0, 0, 0.034)
        y0 = f.local(a.where(s, INDEX)[0])[1]
        for k in range(int(seconds / DT)):
            tip = f.local(a.where(s, INDEX)[0])
            u = min(k * DT / 1.0, 1.0)
            a.push[s][:] = np.array((0, 0, self.press)) - u * share * self.press * f.into
            p[1] = max(p[1] - 0.08 * DT, tip[1] - 0.012)
            p[0] += min(max(1.5 * DT * (tip[0] - p[0]), -0.1 * DT), 0.1 * DT)
            a.goal[s] = (f.world(p), f.hand(s, 0.7 + min(1.5 * max(y0 - tip[1], 0.0), 0.2)), t)
            if y0 - tip[1] > far or tip[2] > l.bottom + 0.02:
                break
            yield

    def _track_free(self, l):
        """The finger behind the leaf takes it round to a right angle and a little more."""
        s, f, a = l.side, self.f, self.a
        self.lift[s] = 0.0
        p0 = f.local(a.goal[s][0])
        r0 = l.width - abs(p0[0] - l.edge)
        q0 = math.atan2(max(l.front - p0[1], 0.0), r0)
        out = lambda u: l.at(r0 + (0.26 - r0) * u, q0 + (1.66 - q0) * u, up=p0[2] - l.bottom + 0.02 * u)
        yield from self._track(s, out, lambda u: f.hand(s, 0.9 + 0.1 * u, 0.6 * u), 2.8)
