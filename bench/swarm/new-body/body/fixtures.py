"""One hand on a drawer whose handle is known to about 2 cm. Plans are generators, one step per tick, on top of arms.py (planted
legs, reaching arms) and the fingers of hands.py.

    h = Fixtures(arms, "r"); h.start("open_drawer", spot, yaw)       # spot: room place of the handle, yaw: heading of a body facing it
    each tick:  h.tick(state); command = arms.tick(state)            # h.status: "busy", then "done" or "failed"; h.why

Frame of a plan: x to the right when facing the drawer, y into it, z up, origin at the spot.
"""
import math

import numpy as np

from arms import ARM, DT, FOLD, SIGN, yaw_mat
from hands import L1, PAD, REACH, Hand, grip_point, jaw


class Fixtures(Hand):
    STANCE = {"open_drawer": (0.24, 0.52), "close_drawer": (0.18, 0.34)}      # pelvis to the free side of the spot, and before it

    def start(self, what, spot, yaw, success=lambda: False, **how):
        self.a.lo[16], self.a.hi[23] = 0.10, -0.10           # further in the upper arm lies on the torso and winds up to 200 N
        self.o, self.yaw, self.success = np.array(spot, float), yaw, success
        self.F = np.stack((np.array((math.sin(yaw), -math.cos(yaw), 0)), np.array((math.cos(yaw), math.sin(yaw), 0)), np.array((0, 0, 1.0))), 1)
        other = "l" if self.side == "r" else "r"             # the idle hand hangs behind the hip: in front it shuts the drawer again
        self.a.pose(other, np.array((0.65, 0.3, 0, 1.0, 0, 0, 0)) * (1 if other == "l" else (1, -1, -1, 1, -1, 1, -1)), 1.5)
        self.status, self.why, self.plan = "busy", "", self._run(getattr(self, "_" + what)(**how))

    @classmethod
    def stance(cls, what, spot, yaw, side):
        """-> (x, y, heading) for the pelvis."""
        out, back = cls.STANCE[what]
        s = -out * SIGN[side]
        return spot[0] + s * math.sin(yaw) - back * math.cos(yaw), spot[1] - s * math.cos(yaw) - back * math.sin(yaw), yaw

    def _run(self, plan):
        ok = yield from plan
        self.status = "done" if ok else "failed"

    # ---- in the fixture's frame
    def at(self, x, y, z):
        return self.o + self.F @ np.array((x, y, z))

    def here(self, body="meas"):
        return self.F.T @ (self.a.where(self.side, self.point, body)[0] - self.o)

    def force(self):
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

    def _open_drawer(self, tilt=0.6, wide=0.10, lift=0.0, hook=0.5, turn=0.0, speed=0.30, tries=3):
        """Jaws close up and down on the bar and the hand comes back with it. Shallow bars creep out of the fingers halfway;
        then the drawer is dragged by its front. `lift`: metres above the spot."""
        a, R = self.a, self._facing(tilt)
        self.point = tuple(grip_point(tilt))
        self.shape(jaw(wide, tilt, side=self.side))
        # beside the body, then up in front of the handle
        a.pose(self.side, np.array((0.35, 0.25, 0, 0.3, 0, 0, 0)) * (1 if self.side == "l" else (1, -1, -1, 1, -1, 1, -1)), 2.0)
        yield from self._wait(0.1)
        while a.moving(self.side): yield
        self._go(self.at(0, -0.09, lift), R, speed=0.5)
        yield from self._arrive(3.5, 0.012)
        self.say("before it", here=self.here().round(3).tolist(), lag=np.linalg.norm(a.lag(self.side)))
        for n in range(tries):
            zero = self.force()[1]
            self._go(self.at(0, 0.045, lift), R, speed=0.12)
            hit = yield from self._guarded(lambda: self.force()[1] - zero < -5.0 or self.touch.cells.max() > 1.0, ticks=8)
            p = self.here()
            face = p[1] if hit and n == 0 else face if n else 0.0            # where the closed front is, by touch
            self.say("in", hit=hit, here=p.round(3).tolist(), push=(self.force()).round(1).tolist())
            self._go(self.at(p[0], p[1] - 0.004, p[2]), R, seconds=0.25)
            yield from self._wait(0.2)
            yield from self._clamp(tilt, hook)
            a.lean = np.array((-0.03, 0.0))
            if (yield from self._draw(R, turn, speed)): return True
            self.shape(jaw(wide, tilt, side=self.side), rate=5.0)
            if (yield from self._over(face)): return True
            self.point = tuple(grip_point(tilt))
            self.shape(jaw(wide, tilt, side=self.side))
            self._go(self.at(0, -0.42, lift), R, speed=0.4)
            yield from self._arrive(2.0, 0.02)
            self._go(self.at(0, -0.09, lift), R, speed=0.4)
            yield from self._arrive(2.0, 0.012)
        return self.fail("pulled, not open")

    def _draw(self, R, turn, speed):
        """Back with whatever is held, until the drawer is open or the arm is home."""
        a, p = self.a, self.here("cmd")
        self._go(self.at(p[0], min(p[1], 0.0) - 0.40, p[2]), yaw_mat(turn * SIGN[self.side]) @ R, speed=speed)
        while a.moving(self.side) and not self.success():
            if self.squeeze is not None: self.want[[3, 5]] = self.q[[3, 5]]
            yield
        self.say("pulled", here=self.here().round(3).tolist(), width=self.width())
        if self.success() and a.moving(self.side):           # open: 3 cm more, so that it does not hang on the last millimetre
            p = self.here("cmd"); self._go(self.at(p[0], p[1] - 0.035, p[2]), speed=0.15)
        yield from self._wait(0.6 if self.success() else 0.1)
        return self.success()

    def _over(self, face, behind=0.075, deep=0.05):
        """The bar slipped out of the fingers, but the drawer came a hand's breadth. Palm down, fingers bent to a hook, the hand goes over
        its front and drags it from inside. `behind`: metres before the closed front, clear of the worktop's edge; `deep`: above the bar."""
        a, k = self.a, 1 if self.side == "l" else np.array((1, -1, -1, 1, -1, 1, -1))
        t = 0.15
        x, y = math.cos(t) * self.F[:, 1] - math.sin(t) * self.F[:, 2], -(math.sin(t) * self.F[:, 1] + math.cos(t) * self.F[:, 2]) * SIGN[self.side]
        R = np.stack((x, y, np.cross(x, y)), 1)
        a.rest[self.side] = np.array((-0.6, 0.6, -0.4, 0.3, 0.6, 0.0, 0.0)) * k
        a.pose(self.side, np.array((0.35, 0.71, 0.17, -0.9, 0.8, 0.3, -0.5)) * k, 3.0)      # turned over beside the drawer, the hand high
        self.point = (0.1192, 0.093, 0.0)                    # inside of the bent fingertips
        self.shape(np.array((0, 0.7, 0, 1.5, 0, 1.5, 0)) * (1 if self.side == "r" else -1), rate=6.0)
        while a.moving(self.side): yield
        self._go(self.at(0, face - 0.28, 0.20), R, speed=0.5)
        yield from self._arrive(1.5, 0.02)
        self._go(self.at(0, face - behind, 0.20), R, speed=0.35)
        yield from self._arrive(1.5, 0.01)
        zero = self.force()[2]
        self._go(self.at(0, face - behind, deep), R, speed=0.2)
        hit = yield from self._guarded(lambda: self.force()[2] - zero > 12.0, ticks=15)
        self.say("over it", blocked=hit, here=self.here().round(3).tolist(), push=self.force().round(1).tolist())
        return (yield from self._draw(R, 0.0, 0.3))

    def _clamp(self, tilt, hook):
        """Close until both sides stop, then press. The fingers bend at an angle: that pushes a bar out from under it, flat pads creep off it."""
        shut = jaw(-0.02, tilt, 0.1, side=self.side)
        shut[3:] = jaw(-0.02, tilt, hook, side=self.side)[3:]
        self.shape(shut, rate=2.0)
        still = 0
        for i in range(int(1.5 / DT)):
            late = np.abs(self.now - self.q) * self.KP
            still = still + 1 if min(max(late[3:5].max(), late[5:7].max()), late[1:3].max()) > 0.3 and np.abs(self.dq[1:]).max() < 0.4 else 0
            if still > 25: break
            yield
        self.say("closed", width=self.width(), s=i * DT)
        self.now[:3] = self.q[:3]
        self.want = self.now.copy(); self.want[3:] = self.q[3:]
        for i in range(150):
            self.squeeze = min(0.62, 0.0045 * i)
            self.want[[3, 5]] = self.q[[3, 5]]
            yield

    # ---- one push with stretched fingers
    def _pointing(self):
        """Fingers along the way in, palm down."""
        x, y = self.F[:, 1], np.array((0, 0, -1.0)) * SIGN[self.side]
        return np.stack((x, y, np.cross(x, y)), 1)

    def _close_drawer(self, under=0.05, beside=0.0):
        """Stretched fingers meet the front `under` the bar: over the top edge the hand would dive into the drawer."""
        a, k, beside = self.a, 1 if self.side == "l" else np.array((1, -1, -1, 1, -1, 1, -1)), beside * -SIGN[self.side]
        self.point = "tip"
        self.shape(np.zeros(7))
        a.pose(self.side, np.array((0.65, 0.25, 0, 0.2, 0, 0, 0)) * k, 2.0)      # the elbow behind, the hand beside the hip
        while a.moving(self.side): yield
        self._go(self.at(beside, -0.07, -under), self._pointing(), speed=0.4)
        yield from self._arrive(2.5, 0.02)
        self.say("before it", here=self.here().round(3).tolist())
        a.lean = np.array((0.03, 0.0))
        self._go(self.at(beside, 0.42, 0.01 - under), self._pointing(), speed=0.35)
        yield from self._guarded(self.success, seconds=5.0, ticks=2)
        self.say("pushed", here=self.here().round(3).tolist(), push=self.force().round(1).tolist())
        if not self.success(): return self.fail("pushed, not shut")
        p = self.here("cmd"); self._go(self.at(p[0], p[1] + 0.012, p[2]), speed=0.15)
        yield from self._wait(0.4)
        return self.success() or self.fail("came open")
