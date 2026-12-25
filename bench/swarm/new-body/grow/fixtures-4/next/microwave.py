"""Open a microwave's door: hinge on the left, an upright bar on the right, nothing but a pull to open it.

It is opened without a grip. One fingertip of each hand is laid on either side of the bar and the two hands press toward each other, so the bar's
width and a few centimetres of error do not matter ("grip"). They walk the bar back on its arc ("pull"); if they slip early the leaf stays where
it is and they take it again there. Then the left finger dives under the leaf, comes up behind it ("round") and pushes it wide ("sweep").
A door that is not open after two sweeps is taken by the bar again, up to five times, each a little elsewhere.

Entry: both feet planted at STANCE, balanced, hands beside the hips; the bar's middle known to about 3 cm.
Exit: open, and the left finger still behind the leaf; or failed, with both hands back beside the chest and the trunk upright.
Not known: doors that swing the other way, a wall within 0.4 m right of the bar (the right hand has no room to come up).
"""
import math

import numpy as np

from arms import DT, SIGN
from steady import BLADE, TwoHands

# Arm poses, rad: before the bar; and for the left arm beside the face, under a leaf half open, behind it
PRE = {"l": np.array((-1.53, 1.06, -0.66, -0.54, -1.13, 0.24, 1.17)), "r": np.array((-1.53, -1.06, 0.66, -0.54, 1.13, 0.24, -1.17))}
PRE_LOW = {"l": np.array((-0.95, 1.11, 0.0, -0.40, -0.49, 0.19, 0.06)), "r": np.array((-1.28, -0.71, 0.31, -0.55, 0.16, 0.65, -0.16))}
NEAR, DEEP, RAISED = np.array((-0.5, 0.6, 0.3, -1.3, 0.0, -0.2, 0.0)), np.array((-1.06, 0.47, 0.35, -0.29, 0.07, -0.19, 0.04)), np.array((-2.0, 0.85, 0.35, 0.40, 0.1, 0.1, -0.2))


def pick(past):
    """After a miss: stand a little elsewhere, so that the same mistake of the eye does not meet the same body. m further back, try by try."""
    pushed = past[-1]["why"] in ("tipping", "fell", "out of reach")
    return {} if pushed else {"back": (0.0, 0.03, -0.02)[len(past) % 3]}


class Microwave(TwoHands):
    PHASES = {                                               # soft: the plan repairs these itself; ticks of 2 ms
        "raise": {"expect": {"up": True}, "void": {"down": True}, "within": 4000},
        "grip": {"expect": {"gripped": True}, "until": {"over": True}, "void": {"down": True}, "within": 5000, "soft": True},
        "pull": {"expect": {"pulled": True}, "until": {"over": True}, "void": {"down": True}, "within": 9000, "soft": True},
        "round": {"expect": {"behind": True}, "until": {"over": True}, "void": {"down": True}, "within": 5000, "soft": True},
        "sweep": {"expect": {"success": True}, "until": {"over": True}, "void": {"down": True}, "within": 3000, "soft": True},
    }
    # ---- where to stand, and how: a door at eye height
    STANCE = {"open_microwave": (0.05, 0.345)}               # m: pelvis this far to the right of the bar, and before it. 3 cm less to the right and the pull fails
    HINGE = np.array((-0.565, 0.045))                        # m from the middle of the bar, to the right and in: every microwave of the kitchens has it there within 4 cm
    HEIGHT, BOW, BEND, LEAN = 0.735, 0.15, 0.20, 0.03        # m pelvis; rad hips and waist forward, which brings the shoulders nearer; m weight ahead
    POSE, BEHIND_POSE, DIVE_BY = PRE, RAISED, (NEAR, DEEP)  # arms before the bar; left arm behind the leaf, and on its way there
    # ---- the fingers on the bar
    LOW, PITCH, IN, TURN = -0.085, 1.0, 0.40, 0.8            # m fingertips below its middle; rad up from level; rad toward each other; share of the door's angle the hands turn with
    PRESS, LEAN_IN, ONBAR = 8.0, 4.0, 0.025                 # N toward each other and toward the door; m one finger deeper than the other: the short one stands on the bar
    THIN = 0.006                                             # m: fingertips closer together than this much less than at the first grip have no bar between them
    RATE, SHY = 0.55, 0.07                                   # rad/s of the pull; rad less open than felt, where a bar that slipped out is taken again
    # ---- behind the leaf
    DIVE, LESS = 0.26, 0.10                                  # rad: open this far, a finger fits behind the leaf; it stands this much less open once let go
    LET_GO, PASSED = (0.04, 0.04), 0.12                      # m the right finger leaves the bar outward and sideways; m right of the bar it is out of the left hand's way
    UNDER, BEHIND_Z, STEEP = -0.34, (0.12, 0.07), 1.3        # m from the bar's middle: under the leaf, and how far below it the finger comes up (first, second time); rad up from level
    BEHIND_IT, CLEAR, R0 = -0.14, 0.045, 0.36                # m behind the leaf's front; m before the housing's face at least; m from the hinge where it comes up
    SLACK = 0.004                                            # m a fingertip may draw back while it presses
    LEAD = 0.0                                               # m a finger is sent ahead of itself toward the bar at first: with 1.5 cm it slammed into it and sprang back
    KEEP, LOOSE = 6.0, 2.5                                   # 1/s a fingertip that draws back is sent in again; N below which nothing is held
    OUT = 0.018                                              # m the fingertips draw back as the door comes: a knuckle would press on its edge
    SAME = 1.58                                              # m: bar's middle for which the poses under the leaf were found
    CLEAR_OF, WAIT_LOW = 0.05, 0.8                           # m further from the leaf on the way down; s at most until the hand is there
    BLOCKED = 0.045                                          # m a fingertip stays below where it should have come up: it is under the leaf, not behind it
    INDEX_AWAY = -1.5, -1.65                                 # rad: the left index curled away, it trails the middle finger by 5 cm and would lift the leaf shut
    END = 0.7, 1.1                                           # rad the hand points up from level and to the left at the end: a finger that points where it goes reaches 5 cm further
    ASIDE = 0.07                                             # m the weight goes to the left foot with the sweep
    TWIST = 0.35                                             # rad the waist turns left with the sweep: reach for the last of it
    SWEEP, SWEEP_T, R1 = 8.0, 2.2, 0.42                      # N on the leaf, s it takes, m from the hinge at the end
    FEET = 0.37                                              # m the ankles stand before the bar when all is well; they end 0 to 7 cm behind where the walk was sent
    STOOP = 4.0                                              # rad the waist bends more for each m the feet stand too far back: the walk stops up to 5 cm off
    LAST_TRY = 20000                                         # ticks after which no new try begins
    # ---- a door at breast height (bar near 1.33 m): upright, further off, elbows down, and what differs from above
    BELOW = 1.46                                             # m: a bar lower than this
    LOW_DOOR = dict(STANCE=(0.09, 0.41), FEET=0.41, HEIGHT=0.70, BOW=0.0, BEND=0.0, LEAN=0.02, POSE=PRE_LOW,
                    LOW=-0.05, PITCH=1.25, PRESS=26.0,       # flatter fingers put the right wrist into the chest; with less force the bar slips
                    BEHIND_POSE=np.array((-0.30, 0.50, -0.14, 0.15, 0.25, -0.59, 0.62)), DIVE_BY=(np.array((1.03, 0.50, 0.04, -0.76, 0.61, -1.05, 0.82)),),
                    LET_GO=(0.0, 0.08), UNDER=-0.28, BEHIND_Z=(0.145, 0.12), STEEP=1.35, R0=0.50)

    @classmethod
    def stance(cls, plan, spot, yaw, side="r"):
        right, back = cls.LOW_DOOR["STANCE"] if spot[2] < cls.BELOW else cls.STANCE[plan]
        return spot[0] + right * math.sin(yaw) - back * math.cos(yaw), spot[1] - right * math.cos(yaw) - back * math.sin(yaw), yaw

    def start(self, plan, spot, yaw, success=lambda: False, **how):
        super().start(plan, spot, yaw, success, **how)
        self.low, self.t0 = spot[2] < self.BELOW, None
        self.off, self.gap = 0.0, 0.0                        # m right of the place given the bar turned out to be; m between the fingertips
        if self.low:
            for k, v in self.LOW_DOOR.items():
                if k != "STANCE": setattr(self, k, v)

    def numbers(self):
        return {**super().numbers(), "gap": round(float(self.gap), 3), "off": round(self.off, 3), "low": self.low}

    def leaf(self, r, angle, out=0.0):
        """A point r from the hinge on a leaf opened by angle, `out` before its front (negative: behind it)."""
        c, s = math.cos(angle), math.sin(angle)
        return self.hinge + r * np.array((c, -s)) + out * np.array((-s, -c))

    def _open_microwave(self):
        self.enter("raise")
        self.t0 = self.t
        far = float((self.o[:2] - 0.5 * (self.a.feet[0][0][:2] + self.a.feet[1][0][:2])) @ self.F[:2, 1]) - self.FEET
        self.say("stands", far=far)
        yield from self.raise_hands("lr", self.HEIGHT, self.POSE)
        self.a.bow, self.a.bend, self.base_lean, self.a.posture = self.BOW, self.BEND + min(max(far * self.STOOP, -0.12), 0.20), self.LEAN, self.POSE
        yield from self.show(up=True)
        self.tall = self.a.height
        self.a.soft = {"l": self.SOFT, "r": self.SOFT}
        for n, (dx, dz) in enumerate(((0, 0), (0, -0.03), (0, 0.03), (0.03, 0), (-0.03, 0))):
            if self.t - self.t0 > self.LAST_TRY: break           # the frame stops the plan before long: rather go home by its own way
            self.tries = n + 1
            dx += self.off
            z = self.o[2] + self.LOW + dz
            self.enter("grip")
            gripped = yield from self._pinch(dx, z)
            yield from self.show(gripped=gripped)
            if gripped:
                self.enter("pull")
                angle = yield from self._pull()
                for _ in range(3):                             # the bar slips out after a part of the way; the door stays where it is, so take it again there
                    if not 0.12 < angle < self.DIVE: break
                    for _ in range(3):
                        angle = yield from self._again(angle)
                        if self.gap > self.bar_gap - self.THIN: break      # else the fingers met before the bar: it fell back further, go deeper
                    else: break
                    if self.gap > 0.08: break
                    angle = yield from self._pull(angle)
                yield from self.show(pulled=angle > self.DIVE)
                if angle > self.DIVE:
                    for again in range(2):
                        self.enter("round")
                        behind = yield from self._round(angle, again)
                        yield from self.show(behind=behind)
                        if not behind: angle = max(0.7 * angle, 0.2); continue
                        self.enter("sweep")
                        yield from self._sweep(angle, again)
                        for _ in range(int((1.5 if again else 0.8) / DT)):
                            if self.success(): break
                            yield
                        if self.success():
                            yield from self.wait(0.3)
                            return True
                        yield from self.show()
                    self.say("swept, not open")            # most likely the leaf went shut under the finger: take the bar once more
                    yield from self._come_back(z)
                    continue
            yield from self.both(*(self._off(s, z) for s in "lr"))
        return self.fail("no hold on the bar")

    def _off(self, side, z):
        self.a.push[side][:] = 0
        t = self.tip(side)
        yield from self.go(side, t + (0.04 * SIGN[side], 0, 0), speed=0.4)
        yield from self.go(side, (0.12 * SIGN[side], -0.13, z), self.hand(side, self.PITCH), speed=0.6)

    def _come_back(self, z):
        """The left hand from behind the leaf to before it, by the way it came: below."""
        self.a.fingers[5:7] = BLADE[5:7]
        self.a.height = self.tall
        self.a.push["l"][:], self.a.twist, self.a.lean[1], t, R = 0, 0.0, 0.0, self.tip("l"), self.hand("l", self.STEEP)
        low = self.o[2] + self.UNDER
        yield from self.go("l", (t[0], t[1], low), R, speed=0.6)
        yield from self.go("l", (-0.15, -0.27, low), R, speed=0.6)
        self.a.posture = self.POSE
        for side in "lr": self.a.pose(side, self.POSE[side], 2.0)      # both arms afresh: one led by its fingertip through all this ends at its joints' ends
        while self.a.moving("l") or self.a.moving("r"): yield

    def _pinch(self, dx, z):
        """A finger on either side of the bar, as deep as the door lets them, then both press toward each other."""
        a, R = self.a, {s: self.hand(s, self.PITCH, 0.0, self.IN) for s in "lr"}
        P = {s: np.array((dx + 0.065 * SIGN[s], -0.10, z)) for s in "lr"}
        yield from self.both(*(self.go(s, P[s], R[s], speed=0.7) for s in "lr"))
        yield from self.both(*(self.settle(s, P[s]) for s in "lr"))
        self.say("before it", l=self.tip("l"), r=self.tip("r"))
        zero = {s: self.feel(s) for s in "lr"}
        def into(s):                                          # until it stops, or deep enough whatever the eye's error
            p = P[s].copy()
            for _ in range(int(2.4 / DT)):
                t = self.tip(s)
                p[1] = min(p[1] + 0.12 * DT, t[1] + 0.05)
                self.aim(s, p)
                met = (self.feel(s) - zero[s])[1] < -5.0 and p[1] - t[1] > 0.015 or t[1] > 0.11
                if met: break
                yield
            p[1] = min(p[1], self.tip(s)[1] + (0.004 if met else 0.025)); self.aim(s, p); P[s] = p
        yield from self.both(into("l"), into("r"))
        T = {s: self.tip(s) for s in "lr"}
        self.say("in", l=T["l"], r=T["r"], fl=self.feel("l"), fr=self.feel("r"))
        deep = T["l"][1] - T["r"][1]
        if abs(deep) > self.ONBAR:                             # one finger stopped short of the other: it stands on the bar, or on nothing that matters
            if abs(deep) < 0.09: self.off = float(np.clip(T["l" if deep < 0 else "r"][0], -0.13, 0.13))
            self.say("one on the bar", off=self.off)
            return False
        deep, calm = {s: (T[s][1] - self.SLACK, P[s][1] + 0.02) for s in "lr"}, 0
        for k in range(int(2.0 / DT)):
            u = min(k * DT / 0.5, 1.0)
            T = {s: self.tip(s) for s in "lr"}
            for s in "lr":
                P[s][0] = T[s][0] - SIGN[s] * min(self.LEAD + 0.03 * k * DT, 0.015)             # the place asked for runs a little ahead of the place reached
                P[s][1] = min(P[s][1] + self.KEEP * DT * max(deep[s][0] - T[s][1], 0.0), deep[s][1])      # hands that press draw back, and the bar is 12 mm thick
                self.aim(s, P[s]); a.push[s][:] = self.F @ (-SIGN[s] * u * self.PRESS, u * self.LEAN_IN, 0.0)
            self.gap = T["r"][0] - T["l"][0]
            calm = calm + 1 if u == 1.0 and abs(a.force["l"] @ self.F[:, 0]) > 7 and abs(a.force["r"] @ self.F[:, 0]) > 7 else 0
            if calm * DT > 0.15: break
            yield
        self.say("pinched", gap=self.gap, l=T["l"], r=T["r"], fl=self.feel("l"), fr=self.feel("r"), calm=calm)
        if self.gap > 0.08 or self.gap < 0.008: return False
        self.bar_gap = self.gap
        self.bar = np.array((0.5 * (T["l"][0] + T["r"][0]), 0.5 * (T["l"][1] + T["r"][1])))
        self.hinge = self.HINGE + (self.bar[0], self.bar[1] - 0.015)
        self.base_lean = self.LEAN + min(max(self.bar[1] - 0.015, -0.06), 0.02)               # nearer than the eye said: draw the body back
        return True

    def _again(self, angle):
        """Both fingers off the bar and back on it where the leaf stands now. No feeling for depth here: a push would shut the door."""
        a, r, z = self.a, self.bar[0] - self.hinge[0], {s: self.tip(s)[2] for s in "lr"}
        angle = max(angle - self.SHY, 0.06)                    # fingers that slip run ahead of the door: aim too deep, the leaf gives way and the bar is between them for sure
        R = {s: self.hand(s, self.PITCH, self.TURN * angle, self.IN) for s in "lr"}
        def one(s):
            a.push[s][:] = 0
            for wide, out in ((0.05, 0.0), (0.065, 0.06), (0.05, 0.0)):
                yield from self.go(s, (*self.leaf(r + SIGN[s] * wide, angle, self.n0 + out), z[s]), R[s], speed=0.35)
            yield from self.settle(s, (*self.leaf(r + SIGN[s] * 0.05, angle, self.n0), z[s]), most=0.5)
        yield from self.both(one("l"), one("r"))
        along, reach = np.array((math.cos(angle), -math.sin(angle), 0)), {s: 0.05 for s in "lr"}
        for k in range(int(0.7 / DT)):
            u = min(k * DT / 0.4, 1.0)
            for s in "lr":
                have = SIGN[s] * ((self.tip(s) - (*self.leaf(r, angle, self.n0), 0)) @ along)
                self.aim(s, (*self.leaf(r + SIGN[s] * max(have - 0.015, 0.004), angle, self.n0), z[s]))       # never past the middle: two hands that cross throw the body over
                a.push[s][:] = self.F @ (along * (-SIGN[s] * u * self.PRESS))
            yield
        self.gap = float(np.linalg.norm((self.tip("r") - self.tip("l"))[:2]))
        self.say("taken again", angle=angle, gap=self.gap, l=self.tip("l"), r=self.tip("r"))
        return angle

    def _pull(self, start=0.0, most=0.70):
        """The two fingers walk the bar back on its arc. -> the angle reached."""
        a, r = self.a, self.bar[0] - self.hinge[0]
        n0 = -(self.bar[1] - self.hinge[1])                 # the fingertips' place before the leaf, kept all the way
        if start: n0 = self.n0
        self.n0 = n0
        half, ref, angle, z = 0.5 * self.gap, start, start, {s: self.tip(s)[2] for s in "lr"}
        stuck, loose, held = 0, 0, start
        for k in range(int(4.0 / DT)):
            T = {s: self.tip(s) for s in "lr"}
            m = 0.5 * (T["l"] + T["r"])[:2] - self.hinge
            angle, gap = math.atan2(-m[1], m[0]) - math.atan2(n0, r), np.linalg.norm(T["r"][:2] - T["l"][:2])
            ref = min(ref + self.RATE * min(k * DT / 0.3, 1.0) * DT, angle + 0.12, most + 0.05)
            along = np.array((math.cos(ref), -math.sin(ref), 0))
            for s in "lr":
                p = self.leaf(r + SIGN[s] * (half - 0.012), ref, n0 + self.OUT * min(ref / 0.15, 1.0))
                self.aim(s, (*p, z[s]), self.hand(s, self.PITCH, self.TURN * ref, self.IN))
                a.push[s][:] = self.F @ (along * -SIGN[s] * self.PRESS)
            grips = min(abs(a.force[s] @ self.F @ along) for s in "lr")
            loose = loose + 1 if grips < self.LOOSE else 0
            if abs(gap - self.gap) < 0.006 and not loose: held = angle
            stuck = stuck + 1 if ref - angle > 0.10 else 0
            if not -0.014 < gap - self.gap < 0.035 or angle > most or stuck * DT > 0.6 or loose * DT > 0.1: break
            yield
        if gap < self.gap - 0.01 or loose * DT > 0.1: angle = held                          # after the slip the fingers run ahead of the door
        self.say("pulled", angle=angle, gap=gap, loose=loose * DT > 0.1, l=T["l"], r=T["r"], s=k * DT)
        return angle

    def _round(self, angle, again=0):
        """The left finger dives under the leaf and comes up behind it; the right one gets out of the way. -> whether it stands there
        Again: the finger slid under the leaf's edge or stopped short, so the same once more, higher."""
        a = self.a
        a.push["l"][:] = a.push["r"][:] = 0
        low, high = self.o[2] + self.UNDER, self.o[2] - self.BEHIND_Z[again]
        r0 = min(max(self.R0, 0.17 / math.sin(angle)), max(self.R0, 0.47))            # a leaf less open leaves room only near its free edge
        p = self.leaf(r0, angle - self.LESS, self.BEHIND_IT)
        p[1] = min(p[1], self.bar[1] - self.CLEAR)             # before the face of the oven's housing
        def right():
            t = self.tip("r")
            out = np.array((-math.sin(angle), -math.cos(angle), 0))
            yield from self.go("r", t + self.LET_GO[0] * out + np.array((math.cos(angle), -math.sin(angle), 0)) * self.LET_GO[1], speed=0.5)
            yield from self.go("r", (0.20, -0.25, 1.28), self.hand("r", 0.9), speed=0.7)
        def left():                                          # by joint angles, elbow low: led by its tip the arm would turn itself inside out
            t, R = self.tip("l"), self.hand("l", self.STEEP)
            if again: yield from self.go("l", (t[0], t[1], low), R, speed=0.6)
            else:
                yield from self.go("l", t + (-0.05 * math.sin(angle) - 0.03, -0.05 * math.cos(angle), 0), speed=0.5)
                for _ in range(int(2.5 / DT)):
                    if self.tip("r")[0] > self.PASSED: break
                    yield                                      # the way down crosses the place where the right hand was
                if not self.low: a.height = self.tall - min(max(self.SAME - self.o[2], 0.0), 0.08)      # the poses below were found under a higher leaf: go down with this one
                down = min(self.tip("l")[0], -0.14), self.tip("l")[1] - self.CLEAR_OF, low
                yield from self.go("l", down, R, speed=0.7)
                yield from self.settle("l", down, 0.04, self.WAIT_LOW)      # straight down first, and all the way: a hand that turns in too high shuts the door
                a.fingers[5:7] = self.INDEX_AWAY               # with the hand raised the index trails the middle finger by 5 cm: it would lift against the leaf and shut it
                for q in self.DIVE_BY:
                    a.pose("l", q, 2.4)
                    while a.moving("l"): yield
            a.posture = {**self.POSE, "l": self.BEHIND_POSE}
            yield from self.go("l", (*p, low), R, speed=0.6)
            yield from self.settle("l", (*p, low), 0.02, 0.6)
            yield from self.go("l", (*p, high), R, speed=0.6)
            yield from self.settle("l", (*p, high), 0.02, 0.4)
        yield from (left() if again else self.both(left(), right()))
        under = high - self.tip("l")[2]
        self.say("round", l=self.tip("l"), under=under)
        if under > self.BLOCKED:                             # the leaf's lower edge lies on the finger: pushing on would lift the door and tip the body
            yield from self.go("l", (*p, low), self.hand("l", self.STEEP), speed=0.6)
            return False
        self.behind = p, r0, high
        return True

    def _sweep(self, angle, again):
        """The finger behind the leaf goes round the hinge with it, toward it as it opens, and pushes it on."""
        a, (p, r0, high), r1 = self.a, self.behind, self.R1
        n, a.twist, p0, lift = int(self.SWEEP_T / DT), self.TWIST, np.array(p), 0.0
        for k in range(int((self.SWEEP_T + 0.8) / DT)):
            u = min(k / n, 1.0)
            u = u * u * (2.0 - u)          # a gentle start: a jerk dips the fingertip below the leaf's edge, and it slides out
            p = self.leaf(r0 + (r1 - r0) * u, min(angle + (1.72 - angle) * u, 1.72), self.BEHIND_IT + 0.14 * min(3 * u, 1.0))
            p = p0 + (p - p0) * min(k * DT / 0.4, 1.0)
            lift = min(max(lift + 2.0 * DT * (high - self.tip("l")[2]), 0.0), 0.06)      # the arm sags as it reaches out, and the leaf's edge is 5 cm below
            self.aim("l", (*p, high + lift), self.hand("l", self.STEEP + (self.END[0] - self.STEEP) * u, self.END[1] * u))
            a.lean[1] = self.ASIDE * u
            q = angle + (1.5 - angle) * u                    # and a push square to the leaf, outward
            a.push["l"][:] = self.F @ (np.array((-math.sin(q), -math.cos(q), 0)) * self.SWEEP * min(3 * u, 1.0))
            if self.success() and u == 1.0: break
            yield
        a.push["l"][:] = 0
        self.say("swept", l=self.tip("l"), f=self.feel("l"), want=np.array(p), ok=self.success())
