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
    STANCE = {"open_drawer": (0.24, 0.52), "close_drawer": (0.18, 0.34), "press": (0.14, 0.55), "lever": (0.06, 0.70)}               # pelvis to the free side of the spot, and before it

    PITCH, LEAN, TALL = 0.36, 0.03, 0.77
    # From beside the hip to above a worktop whose edge is 16 cm ahead of the pelvis, found by random search: the hand folds in and passes behind.
    RISE = np.array(((0.84, 0.43, 0.8, 0.23, -1.02, -0.75, -0.77), (0.57, 0.94, 1.2, -0.24, -1.1, -0.62, -1.14), (-0.5, 0.4, 0, -1.0, 0, 0, 0)))

    def start(self, what, spot, yaw, success=lambda: False):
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

    # Waist yaw and seven arm joints (left), from beside the hip to before a lever 69 cm ahead. The trunk turns the shoulder away from the
    # worktop first and the arm goes up sideways: nothing below the worktop's height comes further forward than the belly.
    AROUND = np.array(((0, .65, .3, 0, 1, 0, 0, 0), (.38, 1.27, .43, .53, .35, .65, -.67, .59), (.36, .77, 1.0, 1.05, .12, .49, -1.22, .96),
                       (-.08, .03, 1.54, .37, -.27, -.23, -1.1, 1.21), (.33, -1.72, .1, -1.34, .1, -1.93, -.29, 1.57)))
    # Waist and arm on the straight way in, from 3 cm behind the lever back to 35 cm before it: the elbow swings over the edge.
    WAY = np.array(((-.92, -.03, .34, -1.61, .89, .58, 1.12, .22, .34, .5), (-.77, -.01, .18, -1.48, .59, .3, 1.04, -.04, .36, .72),
                    (-.62, -.03, .1, -1.44, .37, -.05, .91, -.35, .42, .96), (-.47, -.03, .05, -1.43, .25, -.39, .78, -.7, .44, 1.2),
                    (-.31, 0, .02, -1.47, .19, -.72, .63, -1.09, .36, 1.43), (-.14, .07, -.04, -1.54, .16, -1.02, .47, -1.45, .17, 1.57),
                    (.08, .15, -.16, -1.63, .12, -1.26, .33, -1.76, -.09, 1.57), (.33, .2, -.3, -1.72, .1, -1.34, .1, -1.93, -.29, 1.57)))
    # The same with the hand rolled 0.8 rad, palm down and to the lever: under a spout that hangs low over it.
    WAY_LOW = np.array(((-.89, -.04, .29, -1.43, .76, .62, 1.14, .96, .49, .3), (-.63, .13, .24, -1.56, .53, -.09, 1.56, .12, .32, .55),
                        (-.28, .33, .16, -1.58, .22, -.86, 1.49, -.79, .3, .57), (.15, .48, .03, -1.81, .25, -1.78, .81, -1.91, .08, .86),
                        (.37, .48, -.1, -1.87, .21, -1.74, .45, -1.93, -.14, 1.03), (.4, .47, -.19, -1.74, .24, -1.65, .2, -1.93, -.39, 1.2),
                        (.36, .34, -.26, -1.66, .1, -1.6, .16, -1.93, -.55, 1.39), (.34, .21, -.33, -1.57, -.02, -1.5, .13, -1.83, -.46, 1.57)))
    BEFORE = WAY[-1, :3]                                     # the waist at the end of it
    FLIP = {"l": np.ones(10), "r": np.array((-1, -1, 1, 1, -1, -1, 1, -1, 1, -1))}

    def _along(self):
        """The posture that belongs to where the hand is on its way in."""
        way = self.way
        u = min(max((0.03 - self.here("cmd")[1]) / 0.38, 0.0), 1.0) * (len(way) - 1)
        k = min(int(u), len(way) - 2)
        q = (way[k] + (u - k) * (way[k + 1] - way[k])) * self.FLIP[self.side]
        self.a.rest_waist, self.a.rest[self.side] = q[:3], q[3:]

    def tick(self, state):
        if self.way is not None: self._along()
        super().tick(state)

    way = None

    def _around(self, rate=2.2, back=False):
        """Up beside the body, or with back=True down again the same way."""
        a = self.a
        way = list(enumerate(self.AROUND * (1 if self.side == "l" else np.array((-1, 1, -1, -1, 1, -1, 1, -1)))))
        now, tilt = np.concatenate((a.q[[12]], a.q[ARM[self.side]])), a.q[13:15].copy()
        for k, g in reversed(way) if back else way:
            n = max(1, int(np.abs(g - now).max() / rate / DT))
            to = self.BEFORE[1:] * (self.FLIP[self.side][1], 1) * (k == len(way) - 1)
            for i in range(1, n + 1):
                a.waist_goal = np.array((now[0] + (g[0] - now[0]) * i / n, *(tilt + (to - tilt) * i / n)))
                a.pose(self.side, now[1:] + (g[1:] - now[1:]) * i / n, 3.0)
                yield
            now, tilt = g, to
        yield from self._wait(0.1)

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
    def _sweep(self, dz, deep, away):
        """A steady push sideways, the command a little ahead of the hand: joints 0.03 rad off their goal give only 10 N.
        -> "over", "through" when nothing resisted, "stuck" when it leaned on something that did not give."""
        a, x0, last, met, speed, end, won, mark, lift = self.a, self.here()[0], 0.0, None, 0.0, "stuck", 0, None, 0.0
        for i in range(4000):
            q = self.here(); z = dz - 0.35 * min(max((q[0] - x0) * away - 0.02, 0.0), 0.025)      # the tip sinks as it swings
            lift = min(max(lift + self.LIFT * (z - q[2]), -0.01), 0.04)      # the arm hangs short of its goal, and low on the lever it is twice as heavy
            v = (q[0] - last) * away / DT if i else 0.0; last = q[0]
            speed = 0.9 * speed + 0.1 * v
            N = min(self.FORCE, 4.0 + self.RAMP * i) * min(max(1.0 - speed / 0.25, 0.0), 1.0)
            hold = np.clip(900 * np.array((deep - q[1], z - q[2])), -25, 25)       # the trunk turns the hand on an arc, off the lever; this keeps it on the line
            a.press[self.side] = self.F @ np.array((N * away, *hold))
            if met is None and N > 12 and i > 100 and abs(speed) < 0.02: met = q[0]  # it leans on something
            lead = q[0] + 0.10 * away if met is None else met + self.LEAD * away    # no further than the lever goes: a goal out of reach costs depth
            if i % 10 == 0: self._go(self.at(lead, deep, z + lift), self._hand(self.HOOK * min(i / 1000, 1.0)), seconds=0.06)
            w = 200 if dz < 0.06 else 400                    # hardly any way: higher up it goes better, and each second of pushing turns the feet
            if i % w == 0 and i >= 600:
                if mark is not None and (q[0] - mark) * away < 0.002: break
                mark = q[0]
            won = won + 1 if self.success() else 0
            if won > 60: end = "over"; break
            if (q[0] - x0) * away > 0.12: end = "through"; break
            yield
        a.press.clear()
        return end

    def _hand(self, hook=0.0):
        """Fingers into the fixture, 0.25 rad away from the sweep so that the forearm passes to the side of a spout; palm to the sweep, rolled down by self.roll."""
        away = -SIGN[self.side]
        x, y = self.F[:, 1], -self.F[:, 0]
        if self.side == "r": y = -y
        c, s = math.cos(self.roll), math.sin(self.roll) * away
        return yaw_mat((0.25 - hook) * away) @ np.stack((x, y, np.cross(x, y)), 1) @ np.array(((1, 0, 0), (0, c, -s), (0, s, c)))

    # N, N a tick, rad, m, rad, m
    LIFT = 0.004
    FORCE_LOW, LOW_FIRST = 42.0, False
    FORCE, RAMP, WAIST, LEAD, HOOK, HIGH, roll = 46.0, 0.135, 1.6, 0.055, 0.30, 0.042, 0.0

    def _lever(self):
        """An upright lever on a pin that points at the body, a pillar close beside it. The fingers go in between on edge, one above
        the other, as deep as they like, so the depth need not be known; then they sweep the lever over. Palm to the lever: the
        fingers then lean on their stops, not on their motors. Swinging to the right is work for the left hand.
        The spot may be 2 cm wrong: what stops or does not stop the finger says where the lever is."""
        a, away = self.a, -SIGN[self.side]
        self.point = (0.205, 0.0, -0.028)                    # the lower finger's tip
        self.shape(np.zeros(7))
        a.height = self.TALL - a.h0
        yield from self._around()
        a.lean = np.array((self.LEAN, 0.0))
        a.lo[13], a.hi[13] = (-0.05, 0.3) if self.side == "l" else (-0.3, 0.05)      # a trunk tilted to this side lays the shoulder on the worktop
        a.lo[14], a.hi[14], a.hi[[18, 25]], a.keep = -0.4, self.PITCH, 1.25, True
        a.lo[12], a.hi[12] = -self.WAIST, self.WAIST         # at its limit the trunk's servo would hold against the push
        turned = math.atan2(a.Yaw[1, 0], a.Yaw[0, 0])
        self.way, self.hangs = self.WAY, False
        if not self.LOW_FIRST and (yield from self._hunt(self.HIGH)): return True
        if self.LOW_FIRST or self.hangs:               # never got in: a spout hangs before the lever
            yield from self._back_off(-0.36)
            self.roll, self.way, self.point = 0.8, self.WAY_LOW, (0.205, 0.0, 0.028)
            a.hi[[18, 25]], self.FORCE = 1.6, self.FORCE_LOW
            a.lo[13], a.hi[13] = (-0.05, 0.48) if self.side == "l" else (-0.48, 0.05)
            self.shape(np.array((0, 0, 0, 1.5, 1.65, 0, 0)) * (-1 if self.side == "l" else 1))      # one finger, the upper one; the other curls away
            if (yield from self._hunt(0.012, y0=-0.20)): return True
        yield from self._back_off(-0.36)
        self.way = None
        yield from self._around(back=True)
        return self.fail("the lever did not swing", turned=math.remainder(math.atan2(a.Yaw[1, 0], a.Yaw[0, 0]) - turned, math.tau))

    def _back_off(self, y):
        self._go(self.at(0.0, y, 0.08), self._hand(), speed=0.5)
        yield from self._arrive(1.5, 0.05)

    def _hunt(self, dz, y0=-0.13):
        a, away, high = self.a, -SIGN[self.side], dz
        dx, y, deep, inside = -0.026, y0, 0.045, False
        left, right = -9.0, 9.0                              # where the pillar and where the lever stopped the finger
        self.stops = self.swept = 0; shallow, felt, seen = True, None, None    # shallow: no stop let the finger near the lever
        yaw0 = math.atan2(a.Yaw[1, 0], a.Yaw[0, 0])
        for _ in range(9):
            if abs(math.remainder(math.atan2(a.Yaw[1, 0], a.Yaw[0, 0]) - yaw0, math.tau)) > 0.4: break      # long pushes turn the feet on the floor: stand anew
            if not inside:
                p = self.here()
                if p[1] > -0.035:                            # straight out first: pillar and lever stand in the way sideways
                    self._go(self.at(p[0], -0.055, p[2]), self._hand(), speed=0.5)
                    yield from self._arrive(1.0, 0.02)
                self._go(self.at(dx * away, y, dz + 0.01), self._hand(), speed=0.45)
                yield from self._arrive(2.5, 0.015)
                yield from self._wait(0.08)
                zero, y = self.push()[1], -0.055
                self._go(self.at(dx * away, deep, dz), self._hand(), speed=0.25)
                hit = yield from self._guarded(lambda: self.push()[1] - zero < -10.0 and a.lag(self.side) @ self.F[:, 1] > 0.010, ticks=15)
                if not hit and not (yield from self._arrive(0.3, 0.012)) and a.lag(self.side) @ self.F[:, 1] > 0.012:
                    a.lean = np.array((self.LEAN + 0.03, 0.0))       # short of it: the hips can still give a little
                    yield from self._arrive(1.0, 0.012)
                p, f = self.here(), self.push()
                self.say("in", at=(round(dx, 3), round(dz, 3)), hit=hit, here=p.round(3).tolist(), push=f.round(1).tolist())
                if hit and p[1] < 0.012:
                    # The thin lever gives way and pushes sideways, the pillar meets the finger head on. The gap lies between what stopped it.
                    self.stops += 1; shallow &= p[1] < -0.036; x = p[0] * away; bias = float(np.clip(dx - x, -0.015, 0.015))
                    if f[0] * away / min(f[1], -1.0) > 0.35: right = min(right, x)
                    else: left = max(left, x)
                    if left > right - 0.012: left, right = (x, 9.0) if left == x else (-9.0, x)        # they contradict: believe the last one
                    dx = float(np.clip((0.5 * (left + right) if left > -9 and right < 9 else left + 0.016 if left > -9 else right - 0.016) + bias, -0.07, 0.03))
                    if self.stops > 2 and shallow and not self.swept and not self.roll: self.hangs = True; return False
                    a.halt(self.side)
                    continue
            end = yield from self._sweep(dz, min(max(self.here()[1], 0.03), deep), away)
            q, self.swept, inside = self.here(), self.swept + 1, True
            self.say("swept", ok=self.success(), end=end, z=round(dz, 3), here=q.round(3).tolist())
            if end == "over":
                a.halt(self.side); q = self.here("cmd")
                self._go(self.at(q[0] - 0.012 * away, q[1], q[2]), seconds=0.4)
                yield from self._wait(0.8)
                if self.success(): return True
            elif end == "stuck" and felt is not None and q[0] * away < felt - 0.035:      # what it felt on the way back was the pillar's right side: this is its left
                dx, inside, left, right, felt = felt + 0.004, False, -9.0, 9.0, None
                yield from self._back_off(-0.26); y = -0.20
            elif end == "stuck" and felt is None and seen is None and q[0] * away < -0.022:       # too far left for the lever: over the pillar, into the gap
                dx, inside, left, right, seen = q[0] * away + 0.045, False, -9.0, 9.0, q[0] * away + 0.04
                yield from self._back_off(-0.26); y = -0.20       # the spout reaches out between here and there
            elif end == "stuck":                             # higher up it is lighter
                dz = min(dz + 0.015, 0.065)
                self._go(self.at(q[0] - 0.02 * away, deep, dz), self._hand(), speed=0.25)
                yield from self._arrive(0.6, 0.012)
            else:                                            # over the lever's top, or to the right of it all along: feel for it on the way back
                self._go(self.at(-0.075 * away, deep, dz), self._hand(), speed=0.25)
                zero = self.push()[0] * away
                hit = yield from self._guarded(lambda: self.push()[0] * away - zero > 9.0 and -away * a.lag(self.side) @ self.F[:, 0] > 0.010, ticks=10)
                x = self.here()[0] * away
                self.say("back", hit=hit, x=round(x, 3))
                hit |= x > -0.055                             # the goal was -0.075
                if hit and dz > -0.005 and (x > -0.008 or seen is not None and abs(x - seen) < 0.015):    # the lever's far side; it slipped over the top, so a little lower
                    dx, dz, felt, seen, inside, left, right = x - 0.048, dz - 0.010, x, None, False, -9.0, 9.0
                else:                                         # nothing, or the pillar: the lever is lower and to the right
                    if hit: seen = x
                    dz -= 0.018
                    if dz < min(high, 0.0) - 0.012: dz, deep = high, deep + 0.02     # nothing at any height: it lies deeper
                    self._go(self.at((x + 0.012) * away, deep, dz), self._hand(), speed=0.25)
                    yield from self._arrive(0.6, 0.012)
        return False
