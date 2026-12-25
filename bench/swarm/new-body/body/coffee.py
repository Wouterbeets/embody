"""The coffee machine's start button: small, on an upright face, right of or left of whatever else sticks out there.

A stretched index finger dabs at the place given, then over, under and beside it. Only with the hand away again can a press be known to have
worked, so after the first dab three go to one look. The place may be 2 to 3 cm wrong, and the machine may have other things that look like the button:
`also` lists them as (right, up) of the place, and each gets its turn before any place is searched more widely.

Entry: both feet planted at STANCE, hands beside the hips. Exit: the hand 19 cm before the machine; the frame brings the arm home.
"""
import numpy as np

from fixtures import Fixtures


class Coffee(Fixtures):
    STANCE = {"press": (0.14, 0.55)}                    # pelvis to the free side of the button, and before it, m
    PHASES = {
        "raise": {"expect": {"up": True}, "void": {"down": True}, "within": 6000},
        "dab": {"expect": {"touched": True}, "until": {"dabbed": True}, "void": {"down": True}, "within": 12000, "soft": True},
        "look": {"expect": {"success": True}, "until": {"looked": True}, "void": {"down": True}, "within": 2000, "soft": True},
    }
    ASIDE, HEIGHTS = (0.0, 0.026, -0.026, 0.0), (0.0, 0.024, -0.024)      # m: where the dabs go, right of and above a place
    PRESSED, SPEED, DEEP = 7.0, 0.2, 0.05               # N that count as a touch, m/s in, m behind the face it may go
    # From beside the hip to above a worktop whose edge is 16 cm ahead of the pelvis, found by random search: the hand folds in and passes behind.
    RISE = np.array(((0.84, 0.43, 0.8, 0.23, -1.02, -0.75, -0.77), (0.57, 0.94, 1.2, -0.24, -1.1, -0.62, -1.14), (-0.5, 0.4, 0, -1.0, 0, 0, 0)))
    phase = "raise"

    def start(self, plan, spot, yaw, success=lambda: False, **how):
        self.known = {"up": False, "touched": False, "dabbed": False, "looked": False}
        super().start(plan, spot, yaw, success, **how)

    def facts(self):
        return self.known

    def numbers(self):
        """here: right, in, up of the place given; push: N the world puts on the hand."""
        return {"here": self.here().round(3).tolist(), "push": self.force().round(1).tolist(), "last": self.log[-3:]}

    def _in(self, phase):
        self.phase = phase
        self.known.update(dict.fromkeys(self.known, False))

    def _show(self, **facts):
        """Lets the contract see what came out before the plan goes on."""
        self.known.update(facts)
        yield

    def _rise(self):
        a = self.a
        a.lean = np.array((-0.025, 0.0))
        yield from self._wait(0.5)
        for q in self.RISE:
            a.pose(self.side, q * (1 if self.side == "l" else (1, -1, -1, 1, -1, 1, -1)), 2.2)
            while a.moving(self.side): yield
        a.lean = np.array((0.02, 0.0))

    def _press(self, also=()):
        a, R = self.a, self._pointing()
        self.point = (0.215, 0.0, 0.028)                     # the index finger's tip
        self.shape(np.array((0, 0, 0, 1.5, 1.65, 0, 0)) * (-1 if self.side == "l" else 1))     # the middle finger would meet what is beside the button
        yield from self._rise()
        yield from self._show(up=True)
        y = -0.07
        places = [(x + aside, z, self.HEIGHTS) for aside in self.ASIDE for x, z in ((0.0, 0.0), *also)]
        first = (*places[0][:2], self.HEIGHTS[:1])           # most often the first dab is the right one: each one more is a risk for nothing
        for dx, up, heights in [first, (*first[:2], self.HEIGHTS[1:]), *places[1:]]:
            self._in("dab")
            for dz in heights:
                hit, y = yield from self._dab(R, dx, y, up + dz)
                self.known["touched"] |= hit
            yield from self._show(dabbed=True)
            self._in("look")
            self._go(self.at(dx, y - 0.19, up + 0.02), R, speed=0.7)
            for _ in range(700):
                if self.success(): return True
                if not a.moving(self.side) and np.linalg.norm(a.lag(self.side)) < 0.02: break
                yield
            yield from self._wait(0.1)
            if self.success(): return True
            yield from self._show(looked=True)
        return self.fail("no button felt", **self.numbers())

    def _dab(self, R, dx, y, dz):
        """-> (touched something, how far out to go before the next one)"""
        self._go(self.at(dx, y, dz), R, speed=0.45)
        yield from self._arrive(2.5, 0.012)
        yield from self._wait(0.08)
        zero = min(self.force()[1], 0.0)                     # still settling, the arm may read a pull: its end is not a touch
        self._go(self.at(dx, self.DEEP, dz), R, speed=self.SPEED)
        hit = yield from self._guarded(lambda: self.force()[1] - zero < -self.PRESSED, ticks=8)
        p = self.here()
        self.say("touch", hit=hit, here=p.round(3).tolist(), push=self.force().round(1).tolist(), zero=zero)
        return hit, min(p[1], 0.02) - 0.03
