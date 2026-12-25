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


START = "standing on planted feet at STANCE, to about 4 cm; hands beside the hips and empty; the place is right to about 3 cm"
END = "standing on the same feet, the hand still out, nothing gripped; the caller brings the arm home"
# What each phase promises (words as in contract.py, times in ticks of 2 ms). Soft: the plan has a next move of its own.
PHASES = {
    "raise": {"expect": {"there": True}, "void": {"down": True}, "within": 5000},                    # the hand stands before the bar
    "touch": {"expect": {"touching": True}, "void": {"down": True}, "within": 2500, "soft": True},   # bar or front stop it on its way in
    "grip": {"expect": {"pressed": True}, "void": {"down": True}, "within": 1500, "soft": True},     # the fingers stopped on something and press
    "pull": {"expect": {"success": True}, "void": {"down": True}, "within": 2500, "soft": True},     # the drawer comes with the hand; else over its front
    "over": {"expect": {"there": True}, "void": {"down": True}, "within": 6000, "soft": True},       # bent fingers behind the front, from above
    "drag": {"expect": {"success": True}, "void": {"down": True}, "within": 2500, "soft": True},     # the drawer comes by its front; else the next of OFFSETS
    "aim": {"expect": {"there": True}, "void": {"down": True}, "within": 3500},                      # closing: straight fingers before the front
    "push": {"expect": {"success": True}, "void": {"down": True}, "within": 2700},                   # it is shut before the arm is out
    "stay": {"expect": {"success": True}, "void": {"down": True}, "within": 300, "hold": 150},       # and does not come back
}
OFF = 0.03                                                  # metres the hand may be from where it was sent; sound tries are under 0.004
OFF_AIM = 0.06                                              # the same before a front to push: any spot on it will do
FIRM, SOFT = 5.0, 1.2                                                 # newtons on the hand that end the way in: a shut drawer; one that stands open and is light: at 0.3 m/s a free drawer resists with 3
ROLLS = 0.03                                                # metres it rolls on when touched like that
EXTRA = 0.04, 0.12                                          # metres pulled beyond the point where it counts as open: at once and again, at most
OFFSETS = (0.0, 0.01), (-0.022, 0.0), (0.0, 0.02), (0.0, -0.015)


def pick(past):
    """What the next try changes (see works.Skill.choose): a hand that did not get to its place leaves the work to the other one."""
    last = past[-1]
    return {"side": "l" if last["side"] == "r" else "r"} if last["why"].startswith(("raise", "aim")) else {}


class Fixtures(Hand):
    PHASES = PHASES
    STANCE = {"open_drawer": (0.24, 0.52), "close_drawer": (0.18, 0.34)}      # pelvis to the free side of the spot, and before it

    def start(self, what, spot, yaw, success=lambda: False, **how):
        self.a.lo[16], self.a.hi[23] = 0.10, -0.10           # further in the upper arm lies on the torso and winds up to 200 N
        self.what, self.o, self.yaw, self.success = what, np.array(spot, float), yaw, success
        self.F = np.stack((np.array((math.sin(yaw), -math.cos(yaw), 0)), np.array((math.cos(yaw), math.sin(yaw), 0)), np.array((0, 0, 1.0))), 1)
        other = "l" if self.side == "r" else "r"             # the idle hand hangs behind the hip: in front it shuts the drawer again
        self.a.pose(other, np.array((0.65, 0.3, 0, 1.0, 0, 0, 0)) * (1 if other == "l" else (1, -1, -1, 1, -1, 1, -1)), 1.5)
        self._begin("")
        self.status, self.why, self.plan = "busy", "", self._run(getattr(self, "_" + what)(**how))

    @classmethod
    def stance(cls, what, spot, yaw, side):
        """-> (x, y, heading) for the pelvis."""
        out, back = cls.STANCE[what]
        s = -out * SIGN[side]
        return spot[0] + s * math.sin(yaw) - back * math.cos(yaw), spot[1] - s * math.cos(yaw) - back * math.sin(yaw), yaw

    def _mirror(self):
        """Arm angles are written for the left; for the right some change sign."""
        return 1 if self.side == "l" else np.array((1, -1, -1, 1, -1, 1, -1))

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
        """For plans that build on this class: `return self.fail("why")`."""
        self.why = why
        self.say("fail: " + why, **more)
        return False

    # ---- the contract, seen from inside
    def facts(self):
        return self.flags

    def numbers(self):
        return self.got

    def _begin(self, phase):
        self.phase, self.flags, self.got = phase, {"there": False, "touching": False, "pressed": False}, {}

    def _settle(self, ok, fact=None, **got):
        """The phase is over: its fact and what was measured, one line in the log, and one tick for the contract to read them."""
        self.got = {k: round(float(v), 3) for k, v in got.items()}
        self.say(self.phase, ok=bool(ok), **self.got)
        if fact: self.flags[fact] = bool(ok)
        self.why = "" if ok else f"{self.phase}: " + ", ".join(f"{k} {v}" for k, v in self.got.items())
        yield
        return bool(ok)

    def off(self):
        return float(np.linalg.norm(self.a.lag(self.side)))

    # ---- drawers
    def _facing(self, tilt):
        """Fingers down, palm to the fixture: the jaws close up and down, the last phalanges point straight in."""
        c, s = math.cos(tilt), math.sin(tilt)
        f, up, k = self.F[:, 1], self.F[:, 2], SIGN[self.side]
        x, y = s * f - c * up, (c * f + s * up) * k
        return np.stack((x, y, np.cross(x, y)), 1)

    def _open_drawer(self, tilt=0.6, wide=0.10, hook=0.5, turn=0.0, speed=0.30, first=0, tries=3):
        """Jaws close up and down on the bar and the hand comes back with it. Shallow bars creep out of the fingers halfway;
        then the drawer is dragged by its front. Every further try closes at the next of OFFSETS, from `first` on."""
        a, R, face = self.a, self._facing(tilt), None
        a.pose(self.side, np.array((0.35, 0.25, 0, 0.3, 0, 0, 0)) * self._mirror(), 2.0)            # beside the body, then up in front of the handle
        for n in range(first, first + tries):
            again, (x, z) = n > first, OFFSETS[n % len(OFFSETS)]
            x *= SIGN[self.side]
            # a try before may have left the drawer a hand's breadth open and light: up to it softly, or it is shut again
            before, fast, push = (0.18, 0.30, SOFT) if again else (0.09, 0.12, FIRM)
            self._begin("raise")
            self.point = tuple(grip_point(tilt))
            self.shape(jaw(wide, tilt, side=self.side))
            yield from self._wait(0.1)
            while a.moving(self.side): yield
            if again:                                        # out from above the drawer first
                self._go(self.at(x, -0.42, z), R, speed=0.4)
                yield from self._arrive(2.0, 0.02)
            self._go(self.at(x, -before, z), R, speed=0.5)
            yield from self._arrive(3.5, 0.012)
            if not (yield from self._settle(self.off() < OFF, "there", off=self.off())): return False

            self._begin("touch")
            self._go(self.at(x, 0.30 if again else 0.045, z), R, speed=fast)      # a far goal: still fast when it meets the drawer, so that it feels it
            if again: yield from self._wait(0.35)            # the hand's own start pushes too
            zero = self.force()[1]
            hit = yield from self._guarded(lambda: self.force()[1] - zero < -push or self.touch.cells.max() > 1.0 or self.here()[1] > 0.06, 3.5, ticks=4 if again else 8)
            hit = hit and self.here()[1] < 0.06
            p = self.here()
            if not (yield from self._settle(hit, "touching", push=self.force()[1] - zero, y=p[1])): continue
            face = p[1] if face is None else max(face, p[1])            # where the closed front is, by touch

            self._begin("grip")
            # a shut drawer: off the front by a hair. An open one rolled on when touched: after it
            self._go(self.at(p[0], p[1] + (ROLLS if again else -0.004), p[2]), R, seconds=0.25)
            yield from self._wait(0.2)
            stopped = yield from self._clamp(tilt, hook)
            yield from self._settle(stopped, "pressed", width=self.width())          # thin bars look like nothing: pull all the same
            a.lean = np.array((-0.03, 0.0))
            self._begin("pull")
            if (yield from self._draw(R, turn, speed)): return True

            self._begin("over")
            self.shape(jaw(wide, tilt, side=self.side), rate=5.0)
            R2 = yield from self._over(face)
            self._begin("drag")
            if (yield from self._draw(R2, 0.0, 0.3)): return True
        return False

    def _draw(self, R, turn, speed):
        """Back with whatever is held, until the drawer is open or the arm is home."""
        a, p = self.a, self.here("cmd")
        self._go(self.at(p[0], min(p[1], 0.0) - 0.40, p[2]), yaw_mat(turn * SIGN[self.side]) @ R, speed=speed)
        while a.moving(self.side) and not self.success():
            if self.squeeze is not None: self.want[[3, 5]] = self.q[[3, 5]]
            yield
        p, back = self.here("cmd"), 0.0
        for i in range(int(1.1 / DT) if self.success() else 50):       # open: a little more, and more again whenever it slides back
            if back < EXTRA[1] and (i == 0 and self.success() or i % 100 == 99 and not self.success()):
                back += EXTRA[0]
                self._go(self.at(p[0], p[1] - back, p[2]), speed=0.15)
            yield
        return (yield from self._settle(self.success(), y=self.here()[1], width=self.width()))

    def _over(self, face, behind=(0.075, 0.06, 0.05), deep=0.075):
        """The bar slipped out of the fingers, but the drawer came a hand's breadth. Palm down, fingers bent to a hook, the hand goes over
        its front and drags it from inside. `behind`: metres before the closed front, clear of the worktop's edge; `deep`: above the bar."""
        a, k, t = self.a, self._mirror(), 0.15
        x, y = math.cos(t) * self.F[:, 1] - math.sin(t) * self.F[:, 2], -(math.sin(t) * self.F[:, 1] + math.cos(t) * self.F[:, 2]) * SIGN[self.side]
        R = np.stack((x, y, np.cross(x, y)), 1)
        a.rest[self.side] = np.array((-0.6, 0.6, -0.4, 0.3, 0.6, 0.0, 0.0)) * k
        a.pose(self.side, np.array((0.35, 0.71, 0.17, -0.9, 0.8, 0.3, -0.5)) * k, 3.0)      # turned over beside the drawer, the hand high
        self.point = (0.1192, 0.093, 0.0)                    # inside of the bent fingertips
        self.shape(np.array((0, 0.7, 0, 1.5, 0, 1.5, 0)) * (1 if self.side == "r" else -1), rate=6.0)
        while a.moving(self.side): yield
        self._go(self.at(0, face - 0.28, 0.20), R, speed=0.5)
        yield from self._arrive(1.5, 0.02)
        for y in behind:                                     # down on top of the front: it stands less far open, so nearer to the worktop
            self._go(self.at(0, face - y, 0.20), R, speed=0.35)
            yield from self._arrive(1.5, 0.01)
            zero = self.force()[2]
            self._go(self.at(0, face - y, deep), R, speed=0.2)
            yield from self._guarded(lambda: self.force()[2] - zero > 12.0, ticks=15)
            if self.here()[2] < deep + 0.02: break
        yield from self._settle(self.off() < OFF, "there", off=self.off(), z=self.here()[2])
        return R

    def _clamp(self, tilt, hook):
        """Close until both sides stop, then press. The fingers bend at an angle: that pushes a bar out from under it, flat pads creep off it."""
        shut = jaw(-0.02, tilt, 0.1, side=self.side)
        shut[3:] = jaw(-0.02, tilt, hook, side=self.side)[3:]
        self.shape(shut, rate=2.0)
        still = 0
        for i in range(int(1.5 / DT)):
            late = np.abs(self.now - self.q) * self.KP
            still = still + 1 if min(max(late[3:5].max(), late[5:7].max()), late[1:3].max()) > 0.3 and np.abs(self.dq[1:]).max() < 0.4 else 0
            if still > 25: break                             # both sides rest on something
            yield
        self.now[:3] = self.q[:3]
        self.want = self.now.copy(); self.want[3:] = self.q[3:]
        for i in range(150):
            self.squeeze = min(0.62, 0.0045 * i)
            self.want[[3, 5]] = self.q[[3, 5]]
            yield
        return still > 25

    # ---- one push with stretched fingers
    def _pointing(self):
        """Fingers along the way in, palm down."""
        x, y = self.F[:, 1], np.array((0, 0, -1.0)) * SIGN[self.side]
        return np.stack((x, y, np.cross(x, y)), 1)

    def _close_drawer(self, under=0.05, beside=0.0):
        """Stretched fingers meet the front `under` the bar: over the top edge the hand would dive into the drawer."""
        a, beside = self.a, beside * -SIGN[self.side]
        self._begin("aim")
        self.point = "tip"
        self.shape(np.zeros(7))
        a.pose(self.side, np.array((0.65, 0.25, 0, 0.2, 0, 0, 0)) * self._mirror(), 2.0)      # the elbow behind, the hand beside the hip
        while a.moving(self.side): yield
        self._go(self.at(beside, -0.07, -under), self._pointing(), speed=0.4)
        yield from self._arrive(2.5, 0.02)
        if not (yield from self._settle(self.off() < OFF_AIM, "there", off=self.off())): return False

        self._begin("push")
        a.lean = np.array((0.03, 0.0))
        self._go(self.at(beside, 0.42, 0.01 - under), self._pointing(), speed=0.35)
        yield from self._guarded(self.success, 5.0, ticks=2)
        if not (yield from self._settle(self.success(), y=self.here()[1], push=self.force()[1])): return False

        self._begin("stay")
        p = self.here("cmd"); self._go(self.at(p[0], p[1] + 0.012, p[2]), speed=0.15)
        yield from self._wait(0.4)
        return (yield from self._settle(self.success(), y=self.here()[1]))
