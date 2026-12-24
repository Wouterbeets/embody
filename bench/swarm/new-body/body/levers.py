"""Fixture skills: one hand works on a fixed thing whose place is known to about 2 cm. Plans are generators, one step per tick,
on top of arms.py (planted legs, reaching arms) and the fingers of hands.py.

    h = Fixtures(arms, "r"); h.start("open_drawer", spot, yaw)       # spot: world place of the handle, yaw: heading of a body facing it
    each tick:  h.tick(state); command = arms.tick(state)            # h.status: "busy", then "done" or "failed"; h.why

Frame of a plan: x to the right when facing the fixture, y into it, z up, origin at the spot the eye gave.
"""
import math

import numpy as np

from arms import ARM, DT, FOLD, SIGN, yaw_mat
from hands import L1, PAD, REACH, Hand, grip_point, jaw

HOLD = 500


class Fixtures(Hand):
    STANCE = {"open_drawer": (0.24, 0.52), "close_drawer": (0.18, 0.34), "press": (0.14, 0.55), "lever": (0.10, 0.71)}               # pelvis to the free side of the spot, and before it

    # From beside the hip to above a worktop whose edge is 16 cm ahead of the pelvis, found by random search: the hand folds in and passes behind.
    RISE = np.array(((0.84, 0.43, 0.8, 0.23, -1.02, -0.75, -0.77), (0.57, 0.94, 1.2, -0.24, -1.1, -0.62, -1.14), (-0.5, 0.4, 0, -1.0, 0, 0, 0)))

    def start(self, what, spot, yaw, success=lambda: False, **how):
        self.a.lo[16], self.a.hi[23] = 0.10, -0.10           # further in the upper arm lies on the torso and winds up to 200 N
        self.o, self.yaw, self.success = np.array(spot, float), yaw, success
        self.F = np.stack((np.array((math.sin(yaw), -math.cos(yaw), 0)), np.array((math.cos(yaw), math.sin(yaw), 0)), np.array((0, 0, 1.0))), 1)
        other = "l" if self.side == "r" else "r"             # the idle hand hangs behind the hip: in front it shuts the drawer again
        self.a.pose(other, np.array((0.65, 0.3, 0, 1.0, 0, 0, 0)) * (1 if other == "l" else (1, -1, -1, 1, -1, 1, -1)), 1.5)
        self.status, self.why, self.plan = "busy", "", self._run(getattr(self, "_" + what))

    @classmethod
    def stance(cls, what, spot, yaw, side):
        """-> (x, y, heading) for the pelvis."""
        out, back = cls.STANCE[what]
        s = -out * SIGN[side]
        return spot[0] + s * math.sin(yaw) - back * math.cos(yaw), spot[1] - s * math.cos(yaw) - back * math.sin(yaw), yaw

    def _run(self, plan):
        ok = yield from plan()
        self.status = "done" if ok else "failed"

    # ---- in the fixture's frame
    def at(self, x, y, z):
        return self.o + self.F @ np.array((x, y, z))

    def here(self, body="meas"):
        return self.F.T @ (self.a.where(self.side, self.point, body)[0] - self.o)

    def push(self):
        """What the world does to the hand, in the fixture's frame."""
        return self.F.T @ self.a.force[self.side]

    def fail(self, why, **more):
        self.why = why
        self.say("fail: " + why, **more)
        return False

    # ---- drawers
    def _facing(self, tilt):
        """Fingers down, palm to the fixture: the jaws close up and down, the last phalanges point straight in."""
        c, s = math.cos(tilt), math.sin(tilt)
        f, up, k = self.F[:, 1], self.F[:, 2], SIGN[self.side]
        x, y = s * f - c * up, (c * f + s * up) * k
        return np.stack((x, y, np.cross(x, y)), 1)

    def _open_drawer(self):
        a, tilt, wide = self.a, 0.8, 0.10
        R = self._facing(tilt)
        self.point = tuple(grip_point(tilt))
        self.shape(jaw(wide, tilt, side=self.side))
        # beside the body, then up in front of the handle
        a.pose(self.side, np.array((0.35, 0.25, 0, 0.3, 0, 0, 0)) * (1 if self.side == "l" else (1, -1, -1, 1, -1, 1, -1)), 2.0)
        yield from self._wait(0.1)
        while a.moving(self.side): yield
        self._go(self.at(0, -0.09, 0), R, speed=0.5)
        yield from self._arrive(3.5, 0.012)
        self.say("before it", here=self.here().round(3).tolist(), lag=np.linalg.norm(a.lag(self.side)))
        for n in range(3):
            zero = self.push()[1]
            self._go(self.at(0, 0.045, 0), R, speed=0.12)
            hit = yield from self._guarded(lambda: self.push()[1] - zero < -5.0 or self.touch.cells.max() > 1.0, ticks=8)
            p = self.here()
            self.say("in", hit=hit, here=p.round(3).tolist(), push=(self.push()).round(1).tolist())
            self._go(self.at(p[0], p[1] - 0.004, p[2]), R, seconds=0.25)
            yield from self._wait(0.2)
            # close until both sides stop
            self.shape(jaw(-0.02, tilt, 0.1, side=self.side), rate=2.0)
            still = 0
            for i in range(int(1.5 / DT)):
                late = np.abs(self.now - self.q) * self.KP
                still = still + 1 if min(max(late[3:5].max(), late[5:7].max()), late[1:3].max()) > 0.3 and np.abs(self.dq[1:]).max() < 0.4 else 0
                if still > 25: break
                yield
            w = self.width()
            self.say("closed", width=w, s=i * DT)
            self.now[:3] = self.q[:3]
            self.want = self.now.copy(); self.want[3:] = self.q[3:]
            for i in range(150):
                self.squeeze = min(0.62, 0.0045 * i)
                self.want[[3, 5]] = self.q[[3, 5]]
                yield
            w = self.width()
            self.say("grip", width=w, thumb=self.touch.thumb, fingers=self.touch.fingers)
            break
        p = self.here("cmd")
        a.lean = np.array((-0.03, 0.0))
        R = yaw_mat(0.5 * SIGN[self.side]) @ R               # turning inward keeps the elbow out: straight back it folds against the trunk
        self._go(self.at(p[0], p[1] - 0.40, p[2]), R, speed=0.30)
        while a.moving(self.side) and not self.success():
            self.want[[3, 5]] = self.q[[3, 5]]
            yield
        self.say("pulled", here=self.here().round(3).tolist(), width=self.width())
        if a.moving(self.side):                              # open: 2 cm more, so that it does not hang on the last millimetre
            p = self.here("cmd"); self._go(self.at(p[0], p[1] - 0.035, p[2]), R, speed=0.15)
        yield from self._wait(0.6)
        return True if self.success() else self.fail("pulled, not open")

    # ---- one push with stretched fingers
    def _pointing(self):
        """Fingers along the way in, palm down."""
        x, y = self.F[:, 1], np.array((0, 0, -1.0)) * SIGN[self.side]
        return np.stack((x, y, np.cross(x, y)), 1)

    def _close_drawer(self):
        a, k = self.a, 1 if self.side == "l" else np.array((1, -1, -1, 1, -1, 1, -1))
        self.point = "tip"
        self.shape(np.zeros(7))
        a.pose(self.side, np.array((0.65, 0.25, 0, 0.2, 0, 0, 0)) * k, 2.0)      # the elbow behind, the hand beside the hip
        while a.moving(self.side): yield
        self._go(self.at(0, -0.07, -0.05), self._pointing(), speed=0.4)          # under the bar: over the top edge the hand would dive into the drawer
        yield from self._arrive(2.5, 0.02)
        self.say("before it", here=self.here().round(3).tolist())
        a.lean = np.array((0.03, 0.0))
        self._go(self.at(0, 0.42, -0.04), self._pointing(), speed=0.35)
        yield from self._guarded(self.success, seconds=5.0, ticks=2)
        self.say("pushed", here=self.here().round(3).tolist(), push=self.push().round(1).tolist())
        if not self.success(): return self.fail("pushed, not shut")
        p = self.here("cmd"); self._go(self.at(p[0], p[1] + 0.012, p[2]), speed=0.15)
        yield from self._wait(0.4)
        return self.success() or self.fail("came open")

    def _rise(self):
        a = self.a
        a.lean = np.array((-0.025, 0.0))
        yield from self._wait(0.5)
        for q in self.RISE:
            a.pose(self.side, q * (1 if self.side == "l" else (1, -1, -1, 1, -1, 1, -1)), 2.2)
            while a.moving(self.side): yield
        a.lean = np.array((0.02, 0.0))

    def _press(self):
        """A small button on an upright face: dab at it with the stretched index finger, over and under too, then take the hand away.
        Only then can a press be known to have worked, so three dabs go to one look."""
        a, R = self.a, self._pointing()
        self.point = (0.215, 0.0, 0.028)                     # the index finger's tip
        self.shape(np.array((0, 0, 0, 1.5, 1.65, 0, 0)) * (-1 if self.side == "l" else 1))     # the middle finger would meet what is beside the button
        yield from self._rise()
        y = -0.07
        for dx in (0, 0.026, -0.026, 0):
            for dz in (0, 0.024, -0.024):
                self._go(self.at(dx, y, dz), R, speed=0.45)
                yield from self._arrive(2.5, 0.012)
                yield from self._wait(0.08)
                zero = self.push()[1]
                self._go(self.at(dx, 0.05, dz), R, speed=0.2)
                hit = yield from self._guarded(lambda: self.push()[1] - zero < -7.0, ticks=8)
                p = self.here()
                self.say("touch", hit=hit, here=p.round(3).tolist(), push=self.push().round(1).tolist())
                y = min(p[1], 0.02) - 0.03
            self._go(self.at(dx, y - 0.19, 0.02), R, speed=0.7)
            for _ in range(700):
                if self.success(): return True
                if not a.moving(self.side) and np.linalg.norm(a.lag(self.side)) < 0.02: break
                yield
            yield from self._wait(0.1)
            if self.success(): return True
        return self.fail("no button felt")

    # ---- a lever that swings sideways
    def _lever(self):
        """An upright lever on a pin that points at the body, a pillar close beside it. The fingers go in between on edge, one above
        the other, as deep as they like, so the depth need not be known; then they sweep the lever over. Palm to the lever: the
        fingers then lean on their stops, not on their motors. Swinging to the right is work for the left hand."""
        a, away = self.a, -SIGN[self.side]
        x, y = self.F[:, 1], -self.F[:, 0]                   # palm toward the sweep
        if self.side == "r": y = -y
        ahead = np.stack((x, y, np.cross(x, y)), 1)
        R = yaw_mat(0.25 * away) @ ahead      # the forearm comes in from the far side: spouts hang down in front of the pillar
        self.point = (0.205, 0.0, -0.028)                    # the lower finger's tip
        self.shape(np.zeros(7))
        yield from self._rise()
        a.lean = np.array((0.05, 0.0))
        a.lo[13], a.hi[13] = (-0.03, 0.3) if self.side == "l" else (-0.3, 0.03)      # a trunk tilted to this side lays the shoulder on the worktop
        a.hi[14], a.hi[[18, 25]] = 0.42, 1.45
        # A stretched posture that touches nothing, from a search against three kitchens' geometry. Left alone the solver bends the trunk until
        # the chest lies on the worktop, which pushes the hips back by what the arm gains.
        flip = np.ones(10) if self.side == "l" else np.array((-1, -1, 1, 1, -1, -1, 1, -1, 1, -1))
        stretch = np.array((-0.70, 0.0, 0.34)) * flip[:3], np.array((-1.53, 1.15, 0.45, 1.25, 0.15, 0.25, 0.17)) * flip[3:]
        a.lo[12], a.hi[12] = -1.1, 1.1                       # at its limit the trunk's servo would hold against the push
        for n, (dx, dz) in enumerate(((-0.026, 0.038), (-0.010, 0.034), (-0.040, 0.030), (-0.018, 0.018), (0.002, 0.036))):
            dx *= away
            self._go(self.at(dx, -0.13, dz + 0.01), R, speed=0.45)
            yield from self._arrive(3.0, 0.015)
            a.rest_waist, a.rest[self.side] = stretch
            yield from self._wait(0.1)
            self.say("before it", here=self.here().round(3).tolist())
            zero = self.push()[1]
            self._go(self.at(dx, 0.045, dz), R, speed=0.2)
            hit = yield from self._guarded(lambda: self.push()[1] - zero < -10.0 and self.a.lag(self.side) @ self.F[:, 1] > 0.010, ticks=15)
            if not hit: yield from self._arrive(0.8, 0.012)
            p = self.here()
            self.say("in", hit=hit, here=p.round(3).tolist(), push=self.push().round(1).tolist())
            if p[1] > (0.0 if hit else -0.015):
                deep = max(p[1], 0.03)
                # a steady push, the command a little ahead of the hand: joints 0.03 rad off their goal give only 10 N
                most, x0, last, slow, met = 0.0, p[0], 0.0, 0, None
                for i in range(4000):
                    q = self.here(); v = (q[0] - last) * away / DT if i else 0.0; last = q[0]
                    speed = 0.9 * (speed if i else 0.0) + 0.1 * v
                    most = max(most, -away * self.push()[0])
                    N = min(28.0, 0.03 * i) * min(max(1.0 - speed / 0.25, 0.0), 1.0)
                    hold = np.clip(900 * np.array((deep - q[1], dz - q[2])), -25, 25)       # the trunk turns the hand on an arc, off the lever; this keeps it on the line
                    a.press[self.side] = self.F @ np.array((N * away, *hold))
                    if met is None and N > 8 and abs(speed) < 0.02: met = q[0]          # it leans on something
                    lead = q[0] + 0.10 * away if met is None else met + 0.055 * away     # no further than the lever goes: a goal out of reach costs depth
                    if i % 10 == 0:                       # and the finger turns into a hook: pointing outward it slides off the lever's end
                        self._go(self.at(lead, deep, dz), yaw_mat((0.25 - 0.65 * min(i / 1000, 1.0)) * away) @ ahead, seconds=0.06)
                    slow = slow + 1 if i > 1300 and abs(speed) < 0.002 else 0
                    if self.success() or slow > 300 or (q[0] - x0) * away > 0.15: break
                    yield
                a.press.clear()
                self.say("swept", ok=self.success(), here=self.here().round(3).tolist(), most=most)
                if self.success():
                    a.halt(self.side); q = self.here("cmd")
                    self._go(self.at(q[0] + 0.01 * away, q[1], q[2]), R, seconds=0.3)
                    yield from self._wait(0.4)
                    q = self.here("cmd"); self._go(self.at(q[0] - 0.02 * away, q[1], q[2]), R, seconds=0.4)
                    yield from self._wait(0.3)
                    if self.success(): return True
                q = self.here("cmd"); self._go(self.at(dx, p[1], dz), R, speed=0.3)
                yield from self._arrive(1.5, 0.03)
            self._go(self.at(dx, -0.13, dz + 0.01), R, speed=0.45)
            yield from self._arrive(1.0, 0.03)
        return self.fail("the lever did not swing")
