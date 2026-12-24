"""The faucet's lever: an upright pin on a hinge that points at the body, a pillar 2 to 5 cm left of it, a spout above and in front.

The fingers go into the gap on edge, one above the other, as deep as they like (so the depth need not be known), then sweep the lever
to the right with the left hand. The place given may be 2 to 3 cm wrong: what stops the finger, or does not, says where the lever is.

Entry: both feet planted at STANCE, hands beside the hips.
Exit: the arm beside the body after a miss (the feet may have turned by up to 0.4 rad); after a success the finger stays 12 mm short of the lever.
"""
import math

import numpy as np

from arms import ARM, DT, SIGN, yaw_mat
from fixtures import Fixtures



class Faucet(Fixtures):
    """Fixtures gives start, at, here, say, fail; Hand gives shape and the moves."""
    STANCE = {"lever": (0.06, 0.70)}                    # pelvis to the left of the lever, and before it, m
    PHASES = {                                          # soft: the plan repairs a miss itself, by feeling for the lever
        "raise": {"expect": {"over_worktop": True}, "void": {"down": True}, "within": 5000},
        "enter": {"expect": {"behind_lever": True}, "until": {"stopped": True}, "void": {"down": True}, "within": 3500, "soft": True},
        "sweep": {"expect": {"success": True}, "until": {"slipped": True}, "void": {"down": True}, "within": 5000, "hold": 40, "soft": True},
        "feel": {"expect": {"felt": True}, "void": {"down": True}, "within": 2000, "soft": True},
        "stay": {"expect": {"success": True}, "void": {"down": True}, "within": 1000, "hold": 400, "soft": True},
    }
    HOME = {"l": np.array((0.65, 0.3, 0, 1.0, 0, 0, 0)), "r": np.array((0.65, -0.3, 0, 1.0, 0, 0, 0))}     # beside the body: folded in front the hand would meet the worktop
    # posture
    PITCH, LEAN, TALL, WAIST = 0.36, 0.03, 0.77, 1.6    # rad, m, m, rad: trunk's lean forward, hips forward, pelvis height, waist limit (at its stop the servo works against the push)
    # the push
    FORCE, RAMP = 46.0, 0.135                           # N, N per tick: 34 N took long enough for the feet to turn 0.6 rad on the floor; 60 N slips off
    FORCE_LOW = 42.0                                    # N, one finger under a low spout; 55 N once pulled the body over
    LEAD, HOOK, LIFT = 0.055, 0.30, 0.004               # m the goal runs ahead; rad the hand turns with the lever (0.65 swings the wrist into the spout); height kept, per tick
    # where to touch, in m from the place given
    LEFT, HIGH, LOW, DEEP = -0.026, 0.042, 0.012, 0.045 # first try: this far left, this high (low on the pin it is twice as heavy), this deep
    TURNED = 0.4                                        # rad the feet may turn before a new stance is worth more than another try
    TRIES = 9
    roll, way, phase = 0.0, None, "raise"

    def start(self, plan, spot, yaw, success=lambda: False, **how):
        self.known, self.turned = {"over_worktop": False, "behind_lever": False, "stopped": False, "slipped": False, "felt": False}, 0.0
        super().start(plan, spot, yaw, success, **how)

    # ---- the contract
    def facts(self):
        return self.known

    def numbers(self):
        """here: right, in, up of the place given; push: N the world puts on the hand; turned: rad the feet have turned."""
        return {"here": self.here().round(3).tolist(), "push": self.push().round(1).tolist(), "turned": round(self.turned, 2), "last": self.log[-2:]}

    def _in(self, phase):
        self.phase = phase
        self.known.update(dict.fromkeys(self.known, False))

    def _show(self, **facts):
        """Lets the contract see what came out before the plan goes on."""
        self.known.update(facts)
        yield

    push = Fixtures.force

    def _guarded(self, stop, seconds=6.0, ticks=12):
        """As the hand's own, but deaf for the first 0.12 s: the start of a move feels like a push."""
        self.still = 60
        def felt():
            self.still -= 1
            return self.still < 0 and stop()
        return (yield from super()._guarded(felt, seconds, ticks))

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
        if self.way is not None:
            self._along()
            self.turned = math.remainder(self._heading() - self.yaw0, math.tau)
        super().tick(state)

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

    def _lever(self, high=HIGH, low=False):
        """The whole plan. `high`: m above the place given; `low`: begin with the variant for a low spout. Palm to the lever: the fingers then lean on their stops, not on their motors."""
        a, away = self.a, -SIGN[self.side]
        self.point = (0.205, 0.0, -0.028)                    # the lower finger's tip
        self.shape(np.zeros(7))
        a.height = self.TALL - a.h0
        yield from self._around()
        yield from self._show(over_worktop=True)
        a.lean = np.array((self.LEAN, 0.0))
        a.lo[13], a.hi[13] = (-0.05, 0.3) if self.side == "l" else (-0.3, 0.05)      # a trunk tilted to this side lays the shoulder on the worktop
        a.lo[14], a.hi[14], a.hi[[18, 25]], a.keep = -0.4, self.PITCH, 1.25, True
        a.lo[12], a.hi[12] = -self.WAIST, self.WAIST         # at its limit the trunk's servo would hold against the push
        self.yaw0 = self._heading()
        self.way, self.hangs = self.WAY, False
        if not low and (yield from self._hunt(high)): return True
        if low or self.hangs:
            yield from self._go_low()
            if (yield from self._hunt(self.LOW, y0=-0.20)): return True
        yield from self._back_off(-0.36)
        self.way = None
        yield from self._around(back=True)
        return self.fail("spout in the way" if self.hangs and not self.swept else "never behind the lever" if not self.swept else "the lever did not swing", **self.numbers())

    def _go_low(self):
        """Never got in: a spout hangs before the lever. One finger, the upper one, with the hand rolled palm down."""
        a, left = self.a, self.side == "l"
        yield from self._back_off(-0.36)
        self.roll, self.way, self.point = 0.8, self.WAY_LOW, (0.205, 0.0, 0.028)
        a.hi[[18, 25]], self.FORCE = 1.6, self.FORCE_LOW
        a.lo[13], a.hi[13] = (-0.05, 0.48) if left else (-0.48, 0.05)
        self.shape(np.array((0, 0, 0, 1.5, 1.65, 0, 0)) * (-1 if left else 1))

    def _heading(self):
        """Long pushes turn the feet on the floor."""
        return math.atan2(self.a.Yaw[1, 0], self.a.Yaw[0, 0])

    def _back_off(self, y):
        self._go(self.at(0.0, y, 0.08), self._hand(), speed=0.5)
        yield from self._arrive(1.5, 0.05)

    def _hunt(self, dz, y0=-0.13):
        """Goes in and sweeps, again and again, each time where the last one says the lever must be."""
        a, away, high = self.a, -SIGN[self.side], dz
        self.dx, self.y, self.deep, self.gap = self.LEFT, y0, self.DEEP, [-9.0, 9.0]     # gap: where the pillar and where the lever stopped the finger
        self.stops, self.swept, self.shallow = 0, 0, True    # shallow: no stop let the finger near the lever
        felt = seen = None                                   # x of what was met on a way back: taken for the lever; not known yet
        inside = False
        for _ in range(self.TRIES):
            if abs(self.turned) > self.TURNED: break
            if not inside and not (yield from self._enter(dz, away)):
                if self.stops > 2 and self.shallow and not self.swept and not self.roll:
                    self.hangs = True
                    return False
                continue
            self._in("sweep")
            end = yield from self._sweep(dz, min(max(self.here()[1], 0.03), self.deep), away)
            q, self.swept, inside = self.here(), self.swept + 1, True
            x = q[0] * away
            self.say("swept", ok=self.success(), end=end, z=round(dz, 3), here=q.round(3).tolist())
            yield from self._show(slipped=end != "over")
            if end == "over":
                self._in("stay")
                a.halt(self.side); q = self.here("cmd")
                self._go(self.at(q[0] - 0.012 * away, q[1], q[2]), seconds=0.4)
                yield from self._wait(0.8)
                if self.success(): return True
            elif end == "stuck" and felt is not None and x < felt - 0.035:      # what it felt on the way back was the pillar's right side: this is its left
                yield from self._aim(felt + 0.004)
                inside, felt = False, None
            elif end == "stuck" and felt is None and seen is None and x < -0.022:       # too far left for the lever: over the pillar, into the gap
                yield from self._aim(x + 0.045)
                inside, seen = False, x + 0.04
            elif end == "stuck":                             # higher up it is lighter
                dz = min(dz + 0.015, 0.065)
                self._go(self.at(q[0] - 0.02 * away, self.deep, dz), self._hand(), speed=0.25)
                yield from self._arrive(0.6, 0.012)
            else:                                            # over the lever's top, or to the right of it all along
                hit, x = yield from self._feel_back(dz, away)
                if hit and dz > -0.005 and (x > -0.008 or seen is not None and abs(x - seen) < 0.015):    # the lever's far side; it slipped over the top, so a little lower
                    self.dx, self.gap = x - 0.048, [-9.0, 9.0]
                    dz, felt, seen, inside = dz - 0.016, x, None, False
                else:                                         # nothing, or the pillar: the lever is lower and to the right
                    if hit: seen = x
                    dz -= 0.018
                    if dz < min(high, 0.0) - 0.012: dz, self.deep = high, self.deep + 0.02     # nothing at any height: it lies deeper
                    self._go(self.at((x + 0.012) * away, self.deep, dz), self._hand(), speed=0.25)
                    yield from self._arrive(0.6, 0.012)
        return False

    def _aim(self, x):
        """Next time in at x, and out past the spout first: it reaches out between here and there."""
        self.dx, self.gap = x, [-9.0, 9.0]
        yield from self._back_off(-0.26)
        self.y = -0.20

    def _enter(self, dz, away):
        """-> True when the finger is behind the lever; False when something stopped it, with self.dx moved for the next time."""
        self._in("enter")
        a, dx, p = self.a, self.dx, self.here()
        if p[1] > -0.035:                                    # straight out first: pillar and lever stand in the way sideways
            self._go(self.at(p[0], -0.055, p[2]), self._hand(), speed=0.5)
            yield from self._arrive(1.0, 0.02)
        self._go(self.at(dx * away, self.y, dz + 0.01), self._hand(), speed=0.45)
        yield from self._arrive(2.5, 0.015)
        yield from self._wait(0.08)
        zero, self.y = self.push()[1], -0.055
        self._go(self.at(dx * away, self.deep, dz), self._hand(), speed=0.25)
        hit = yield from self._guarded(lambda: self.push()[1] - zero < -10.0 and a.lag(self.side) @ self.F[:, 1] > 0.010, ticks=15)
        if not hit and not (yield from self._arrive(0.3, 0.012)) and a.lag(self.side) @ self.F[:, 1] > 0.012:
            a.lean = np.array((self.LEAN + 0.03, 0.0))       # short of it: the hips can still give a little
            yield from self._arrive(1.0, 0.012)
        p, f = self.here(), self.push()
        self.say("in", at=(round(dx, 3), round(dz, 3)), hit=hit, here=p.round(3).tolist(), push=f.round(1).tolist())
        behind = not hit or p[1] >= 0.012
        yield from self._show(behind_lever=behind, stopped=not behind)
        if behind: return True
        self.stops += 1
        self.shallow &= p[1] < -0.036
        self._between(p[0] * away, f[0] * away / min(f[1], -1.0) > 0.35)
        a.halt(self.side)
        return False

    def _between(self, x, lever):
        """The thin lever gives way and pushes sideways, the pillar meets the finger head on. The gap lies between what stopped it."""
        left, right = self.gap
        bias = float(np.clip(self.dx - x, -0.015, 0.015))    # the hand does not quite get where it is sent
        if lever: right = min(right, x)
        else: left = max(left, x)
        if left > right - 0.012: left, right = (x, 9.0) if left == x else (-9.0, x)        # they contradict: believe the last one
        mid = 0.5 * (left + right) if left > -9 and right < 9 else left + 0.016 if left > -9 else right - 0.016
        self.gap, self.dx = [left, right], float(np.clip(mid + bias, -0.07, 0.03))

    def _feel_back(self, dz, away):
        """Back to the left at the same height. -> (something stopped it, where)"""
        a = self.a
        self._in("feel")
        self._go(self.at(-0.075 * away, self.deep, dz), self._hand(), speed=0.25)
        zero = self.push()[0] * away
        hit = yield from self._guarded(lambda: self.push()[0] * away - zero > 9.0 and -away * a.lag(self.side) @ self.F[:, 0] > 0.010, ticks=10)
        x = self.here()[0] * away
        self.say("back", hit=hit, x=round(x, 3))
        yield from self._show(felt=hit or x > -0.055)
        return self.known["felt"], x
