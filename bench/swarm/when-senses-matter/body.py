"""One body for every arm of the experiment. It keeps a map of where the part may be and picks the move that finds it soonest.

Two moves: *grab* (go in with open fingers, close, see whether they stop on something) needs no feeling at all;
*sweep* (cross the pocket with closed fingers until something is felt) only pays if a light touch can be felt.
`feel` says what the body has: "touch", or only "joints", whose noise it knows, so a body without a usable sense plans without it. Contact by joints is one number for the whole hand; touch says which finger.
"""
import numpy as np

from pocket import D, LONG, OPEN, R, THICK, W

SPEED, ACC = .15, 1.5           # m/s, m/s^2
FRONT = -.02                    # fingertips here are clear of the pocket
CELL = .004
X = np.arange(-W + CELL/2, W, CELL)
Y = np.arange(CELL/2, D, CELL)
GX, GY = np.meshgrid(X, Y, indexing="ij")
INSIDE = (abs(GX) <= W - R + .002) & (GY >= R - .002) & (GY <= D - R + .002)
CATCH = OPEN/2 - R + .002       # how far off centre a part may be and still end up between the fingers
SIDE = OPEN/2 + THICK           # half width of the open hand
END = W - .014                  # the closed hand's palm just clears the side walls here


def bell(x, y, s):
    p = np.exp(-((GX - x)**2 + (GY - y)**2) / 2 / s**2) * INSIDE
    return p / max(p.sum(), 1e-12)


class Body:
    def __init__(self, told, note=None, feel="joints", rough=0., sweep=True, sweep_speed=.12, trust=.9):
        x, y, hx, hy = told
        self.p = ((abs(GX - x) <= max(hx, CELL)) & (abs(GY - y) <= max(hy, CELL)) & INSIDE).astype(float)
        if note is not None:                    # where it was on earlier visits: a mean and a spread
            self.p *= (1 - trust) / INSIDE.sum() + trust * bell(*note)
        self.p /= self.p.sum()
        self.feel = feel
        # joints: the bar sits 3.5 times above the noise the body knows it has. Sliding the part takes 0.2 N, and knocking into
        # it a little more, so above 0.36 N light contact goes unfelt and the body doesn't try to sweep.
        self.bar = .08 if feel == "touch" else max(.12, 3.5 * rough)
        self.sees_light = self.bar <= .36
        self.sweep_ok, self.sweep_speed = sweep and self.sees_light, sweep_speed
        self.log, self.held, self.found = [], False, None

    # -- feeling ------------------------------------------------------------------------------------------------
    def contact(self, axis, sign):
        """Smoothed push against the motion. Returns None or where it was felt: 0 left, 1 right, 2 palm, 3 somewhere."""
        if len(self.recent) < 4:
            return None
        if self.feel == "touch":
            f = np.mean([o["touch"][:, axis] for o in self.recent], axis=0) * -sign
            if f.max() > self.bar:
                return int(f.argmax())
        lag = np.mean([o["lag"][axis] for o in self.recent]) * -sign
        return 3 if lag > (max(2., 4 * self.rough) if self.feel == "touch" else self.bar) else None    # touch: walls only

    def move(self, axis, goal, gap, speed=SPEED, stop=False):
        """Straight line along one axis. With `stop`, ends early on contact and returns it."""
        self.recent = []
        start = self.cmd.copy()
        sign = 1. if goal > start[axis] else -1.
        v = 0.
        while True:
            left = (goal - self.cmd[axis]) * sign
            if left <= 1e-6:
                break
            nv = min(speed, v + ACC * .01, max((2 * ACC * left)**.5 * .9, .01), left / .01)
            vel = np.zeros(2)
            vel[axis] = sign * nv
            o = yield self.cmd, vel, gap
            self.cmd = self.cmd + vel * .01
            v = nv
            self.recent = (self.recent + [o])[-4:]
            if stop:
                c = self.contact(axis, sign)
                if c is not None:
                    self.cmd = o["q"].copy()
                    return c
        return None

    def rest(self, gap, ticks):
        for _ in range(ticks):
            o = yield self.cmd, np.zeros(2), gap
        return o

    # -- planning -----------------------------------------------------------------------------------------------
    def plan(self):
        """Chance of finding it now per second it costs."""
        best = (-1,)
        px = self.p.sum(1)
        ys = np.where(self.p.sum(0) > .01 * self.p.sum(0).max())[0]
        deep = Y[ys[-1]] + CELL/2
        for x in np.arange(-W + SIDE, W - SIDE + 1e-9, CELL):
            hit = px[abs(X - x) <= CATCH].sum()
            t = 2 * (deep + R - FRONT) / SPEED + .55 + abs(x - self.cmd[0]) / SPEED
            best = max(best, (hit / t, "grab", float(x), float(deep)))
        if self.sweep_ok:
            grab_t = 2 * .10 / SPEED + .8
            for tip in np.arange(.03, D - .002, .01):
                band = (GY <= tip + R*.7) & (GY >= tip - LONG - R*.7)
                q = self.p * band
                mass = q.sum()
                if mass < .02:
                    continue
                xs = X[q.sum(1) > .004 * mass]
                edge = R + THICK + .008         # start and stop this far beyond where it may be
                lo, hi = max(xs[0] - edge, -END), min(xs[-1] + edge, END)
                for a, b in ((lo, hi), (hi, lo)):
                    t = (abs(a - self.cmd[0]) + 2 * (tip - FRONT)) / SPEED + .75 * abs(b - a) / self.sweep_speed + .3
                    best = max(best, (.95 * mass / (t + .95 * mass * grab_t), "sweep", float(a), float(b), float(tip)))
        return best

    def forget(self, share=.04):
        self.p = np.maximum(self.p, 0)
        self.p /= max(self.p.sum(), 1e-12)
        self.p = (1 - share) * self.p + share * INSIDE / INSIDE.sum()

    # -- moves --------------------------------------------------------------------------------------------------
    def grab(self, x, deep):
        yield from self.move(1, FRONT, 0.) if self.cmd[1] > FRONT + 1e-4 else self.rest(OPEN, 1)
        yield from self.move(0, x, OPEN)
        yield from self.rest(OPEN, 3)
        goal = min(deep + R, D - .003)
        c = yield from self.move(1, goal, OPEN, stop=True)
        yield from self.rest(0., 22)
        o = yield from self.rest(0., 3)
        tip = o["q"][1]
        if o["gap"] > .009:                     # the fingers stopped on something
            self.log.append(("held", round(o["t"], 2)))
            yield from self.move(1, -.06, 0.)
            o = yield from self.rest(0., 3)
            if o["gap"] > .009:
                self.held, self.found = True, (o["q"][0], tip - LONG/2)
                return
        yield from self.move(1, FRONT, 0.)
        lane = abs(GX - o["q"][0]) <= CATCH
        old = self.p.copy()
        self.p = np.where(lane & (GY < tip + R), self.p * .1, self.p)
        if c in (0, 1):                         # something is in front of that finger
            side = -1 if c == 0 else 1
            self.p = self.p * .1 / max(self.p.sum(), 1e-9) + .9 * bell(x + side * SIDE, tip + R, .010)
        elif c == 3 and tip < D - .012:
            self.p = .1 * self.p + .45 * bell(x - SIDE, tip + R, .010) + .45 * bell(x + SIDE, tip + R, .010)
        elif old[lane].sum() > 0:               # a finger may have pushed it on without anybody noticing
            shoved = old[~lane & (abs(GX - x) < SIDE + R)].sum()
            self.p = self.p + shoved * .3 * (bell(x - SIDE - .01, D - .03, .02) + bell(x + SIDE + .01, D - .03, .02))
        self.forget()

    def sweep(self, a, b, tip):
        yield from self.move(1, FRONT, 0.) if self.cmd[1] > FRONT + 1e-4 else self.rest(0., 1)
        yield from self.move(0, a, 0.)
        yield from self.rest(0., 3)
        c = yield from self.move(1, tip, 0., stop=True)
        if c is not None and tip - self.cmd[1] > .006:
            self.p = .1 * self.p + .9 * bell(self.cmd[0], self.cmd[1] + R, .008)
            return self.forget()
        yield from self.rest(0., 3)
        c = yield from self.move(0, b, 0., speed=self.sweep_speed, stop=True)
        x, side = self.cmd[0], np.sign(b - a)
        band = (GY <= tip + R*.7) & (GY >= tip - LONG - R*.7)
        if c is None:
            crossed = (GX - a) * side > -.01
            self.p = np.where(band & crossed & ((x - GX) * side > -THICK - R), self.p * .1, self.p)
        else:
            near = np.exp(-(GX - x - side * (THICK + R))**2 / 2 / .004**2) * band * INSIDE
            self.p = self.p * 1e-3 + near / max(near.sum(), 1e-9)
            yield from self.move(0, x - side * .004, 0.)
        self.forget()

    def live(self, rough=0.):
        self.rough = rough
        self.cmd = np.array([0., -.03])
        while not self.held:
            act = self.plan()
            self.log.append(tuple(round(a, 3) if isinstance(a, float) else a for a in act[1:]))
            yield from getattr(self, act[1])(*act[2:])
