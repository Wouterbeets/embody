"""Press a microwave's start button: 3 cm wide, 2 cm high, on an upright face, the stop button 4 to 8 cm beside it on either side.

The middle finger dabs at the place given, then over, under and beside it. With the hand raised it leads the index by 5 cm, knuckles included, so
nothing else meets the panel. The task counts only once the hand is 15 cm away, and a touch of the stop button undoes it: every dab gets its own look.

Entry: both feet planted at STANCE, balanced, hands beside the hips; the button's place known to about 4 cm.
Exit: the right hand 17 cm before the panel; or failed, with the hand back beside the chest and the trunk upright. The left arm is never used.
"""
import math

import numpy as np

from arms import DT
from steady import MIDDLE, UP, TwoHands


class StartButton(TwoHands):
    BOTH = False
    PHASES = {                                               # soft: the plan goes on to the next place itself; ticks of 2 ms
        "raise": {"expect": {"up": True}, "void": {"down": True}, "within": 4000},
        "dab": {"expect": {"touched": True}, "until": {"over": True}, "void": {"down": True}, "within": 3000, "soft": True},
        "look": {"expect": {"success": True}, "until": {"over": True}, "void": {"down": True}, "within": 2000, "soft": True},
    }
    STANCE = {"press_microwave": (-0.14, 0.42)}              # m: pelvis this far to the right of the button (so left of it), and before it
    HEIGHT, LOW = 0.735, 1.32                                # m pelvis; m a button below this is pressed with the "low" arm
    ARM = {"high": dict(posture=np.array((-2.0, -0.80, 0.10, 0.0, 0.10, 0.60, 0.0)), up=1.0, bow=0.15, bend=0.20, lean=0.03),      # found by fit/pressfit.py: every place of the search
           "low": dict(posture=np.array((-0.55, -0.70, 0.15, -0.10, 0.10, 0.0, -0.45)), up=0.9, bow=0.0, bend=0.0, lean=0.02)}     # in reach, no joint near its end. up: rad the finger points up
    BEFORE, AWAY, THROUGH, TOUCH = -0.06, -0.17, 0.05, 6.0   # m before the button at the start of a dab, and after it; m as deep as a dab goes; N that count as a touch
    DX, DZ = 0.024, 0.021                                    # m: steps of the search, a little less than button and fingertip are wide

    @classmethod
    def stance(cls, plan, spot, yaw, side="r"):
        right, back = cls.STANCE[plan]
        return spot[0] + right * math.sin(yaw) - back * math.cos(yaw), spot[1] - right * math.cos(yaw) - back * math.sin(yaw), yaw

    def _press_microwave(self):
        """Dab at the button with the middle finger, which leads when the hand is raised, take the hand away, and look whether the microwave runs; then beside, over and under.
        The task counts only once the hand is gone, and the stop button is a neighbour: so every dab gets its own look."""
        a, s, dx, dz = self.a, self.side, self.DX, self.DZ
        k = self.ARM["low" if self.o[2] < self.LOW else "high"]
        self.enter("raise")
        yield from self.raise_hands(s, self.HEIGHT, {s: k["posture"]})
        a.bow, a.bend, self.base_lean = k["bow"], k["bend"], k["lean"]
        a.posture, a.contact, a.soft = {**UP, s: k["posture"]}, MIDDLE, {s: self.SOFT}
        yield from self.show(up=True)
        R, y = self.hand(s, k["up"]), 0.0
        for n, (x, z) in enumerate(((0, 0), (0, dz), (0, -dz), (dx, 0), (-dx, 0), (dx, dz), (-dx, dz), (dx, -dz), (-dx, -dz))):
            self.enter("dab")
            self.tries, z = n + 1, self.o[2] + z
            yield from self.go(s, (x, y + self.BEFORE, z), R, tool=MIDDLE, speed=0.5)
            yield from self.settle(s, np.array((x, y + self.BEFORE, z)), 0.010, 1.0, MIDDLE)
            zero, start, hit = self.feel(s)[1], self.tip(s, MIDDLE), 0
            self.a.reach(s, self.world((x, self.THROUGH, z)), R, tool=MIDDLE, speed=0.15)
            for _ in range(int(1.5 / DT)):
                hit = hit + 1 if self.feel(s)[1] - zero < -self.TOUCH else 0
                if hit > 10: break
                yield
            t = self.tip(s, MIDDLE)
            self.say("dab", at=(x, z - self.o[2]), start=start, tip=t, force=self.feel(s)[1] - zero, hit=hit > 10)
            if hit > 10: y = min(t[1], 0.02)
            yield from self.show(touched=hit > 10)
            self.enter("look")
            yield from self.go(s, (x, y + self.AWAY, z), R, tool=MIDDLE, speed=0.6)
            a.pose(s, k["posture"], 1.5)                     # begin the next dab from the same arm: one led by its tip alone drifts to the ends of its joints
            for _ in range(int(0.5 / DT)):
                if self.success():
                    yield from self.wait(0.3)
                    return True
                yield
            yield from self.show()
        return self.fail("no dab started it")
