"""MOTORS: weigh what every motor of the swinging leg really gives against what it was asked for.

ask     reads   mode stance since_step contact equation       (after the torques are chosen; the command goes in as an argument)
look    reads   speeds cap phase rpy trunk_mass knee grip q slow strength                                        (at the next tick)
        writes  strength (12, share of its torque each motor gives), cap (most any motor gives, as a share of its limit), tired (0 to 1)
                gives (12, the shares to reckon with: 1 for healthy motors, and for knees, which weak_knee.py looks after), weak_hip (0 to 1), lean (rad, trunk forward, smoothed)
                knee knee_gain trunk_mass grip slippery (set back when a cap is found)
        (learned, kept through falls)
The leg in the air touches nothing, so its joint accelerations tell the torque in its joints (equation of motion, rows of the leg).
Strength is a slope. The cap is a ceiling: hip pitch, the hardest worker in the air, gives as asked up to it and no more. Once a ceiling is
found the solver may ask for a little more than it, so every hard swing measures it again and it can fall or rise.
"""
import numpy as np

from contract import DT, Promise

WINDOW = 10                 # ticks summed for one reading
FORGET = .94                # per reading: about 16 readings, 1.3 s of swinging per leg
LIMIT = np.array([90, 140, 180, 180, 110, 80.] * 2)
HARD, SEVERAL, SHARE = 125., 5, .92          # a ceiling: in this many windows of each leg with more than so many Nm asked for, the mean share is below this
SHARE_LEANING, LEANING = .96, .055          # the same while the trunk hangs forward (rad, over 0.7 s): the standing hip is too weak as well
HANGS, HANGS_FOR = .06, .6  # rad, s: a trunk that hangs forward this long, without a load, is enough by itself
BELIEVE = 3                 # readings of a ceiling that count
CAP_MIN, CAP_MAX = .35, .60  # believable. Tired motors go on getting weaker, so plan for that at once
TIRED = .60                 # ceiling at which the walk is changed fully
STOPS = np.radians([[-25, -28, -75, -5, -45, -25], [25, 28, 55, 115, 45, 25]])
HEALTHY = .92               # a motor that gives less than this share is asked for more, and the solver told that it can do less
WEAK_HIP = .40              # share of a hip pitch motor at which the walk is changed fully
LEAST = .2
STEADY = .3                 # tiredness is not looked for while `slow` is above this, after a stumble
ODD = 25.                   # Nm: a reading so far from the usual is not used: motors change slowly
PRIOR = 25.                 # Nm: with less torque than this the motor is believed to be healthy


class Motors:
    PROMISES = [Promise("motors: every motor gives at least 85% (least share)", lambda n: min(n.strength) > .85, lambda n: min(n.strength),
                        when=lambda n: n.mode == "walk" and .1 < n.since_step < .11)]

    def __init__(self):
        self.xy, self.xx = np.full(12, PRIOR ** 2), np.full(12, PRIOR ** 2)
        self.shares, self.mean, self.lean, self.hangs = [[], []], 1., 0., 0.
        self.found, self.odd, self.wrong = [], 0, 0.
        self.reset(None)

    def reset(self, n):
        self.last, self.rows, self.leg = None, 0, None
        self.got, self.asked, self.low, self.high = np.zeros(6), np.zeros(6), 1e9, -1e9

    def look(self, n):
        self.lean += (n.rpy[1] - self.lean) * DT / .7
        n.lean = self.lean
        heavy = n.trunk_mass > 33 or min(n.knee) < .8 or min(n.grip) < .5 or abs(n.strength[2] - n.strength[8]) > .15
        self.hangs = self.hangs + DT if self.lean > HANGS and not heavy and n.slow < STEADY else 0.
        uneven = n.cap < 1. and abs(n.strength[2] - n.strength[8]) > .2 and max(n.strength[2], n.strength[8]) > .92
        self.wrong = self.wrong + DT if uneven else 0.
        if self.wrong > 1.:                         # one bad motor, not twelve tired ones
            n.cap, n.tired, self.found, self.wrong, self.shares = 1., 0., [], 0., [[], []]
        if self.hangs > HANGS_FOR and n.cap == 1.:
            self.found = [CAP_MAX] * BELIEVE
            self.tire(n)
        if self.last is None:
            return
        leg, matrix, rest, speeds, asked = self.last
        j = slice(6 * leg, 6 * leg + 6)
        self.got += matrix @ (np.array(n.speeds) - speeds) / DT + rest
        self.asked += asked
        self.low, self.high = min(self.low, asked[2]), max(self.high, asked[2])
        self.rows += 1
        if self.rows == WINDOW:
            got, asked = self.got / WINDOW, self.asked / WINDOW
            if n.phase < .85:
                self.ceiling(n, leg, got[2], (self.low if got[2] > 0 else -self.high) * n.gives[2 + 6 * leg])
            self.low, self.high = 1e9, -1e9
            self.raw = [round(float(v)) for p in zip(asked, got) for v in p]
            q = np.array(n.q[j])
            off = np.abs(got - np.array(n.strength[j]) * asked).max()
            self.odd = self.odd + 1 if off > ODD else 0                 # the leg touched something, most likely
            free = (self.odd == 0) & (q > STOPS[0] + .05) & (q < STOPS[1] - .05)          # a joint on its stop tells nothing
            self.xy[j] = np.where(free, FORGET * self.xy[j] + (1 - FORGET) * PRIOR ** 2 + got * asked, self.xy[j])
            self.xx[j] = np.where(free, FORGET * self.xx[j] + (1 - FORGET) * PRIOR ** 2 + asked * asked, self.xx[j])
            n.strength = [float(v) for v in self.xy / self.xx]
            if n.cap == 1.:
                n.gives = [max(LEAST, v) if v < HEALTHY and k not in (3, 9) else 1. for k, v in enumerate(n.strength)]
                if min(n.gives[2], n.gives[8]) < .85:            # a weak hip makes good feet slide
                    n.grip, n.slippery = [.6, .6], [0., 0.]
                n.weak_hip = min(1., max(0., (HEALTHY - min(n.gives[2], n.gives[8])) / (HEALTHY - WEAK_HIP)))
            self.got, self.asked, self.rows = np.zeros(6), np.zeros(6), 0

    def ceiling(self, n, leg, got, least):
        """got: hip pitch torque of a window; least: the smallest torque asked for in it, in the same direction."""
        got = abs(got)
        if got < .3 * LIMIT[2]:
            return
        if self.found and len(self.found) >= BELIEVE:
            if least > .97 * n.cap * LIMIT[2]:
                self.found = (self.found + [got / LIMIT[2]])[-5:]
                n.cap = min(CAP_MAX, max(CAP_MIN, sorted(self.found[-3:])[1]))
                n.tired = min(1., (1 - n.cap) / (1 - TIRED))
            return
        if least > HARD and n.slow < STEADY:
            self.shares[leg] = (self.shares[leg] + [got / least])[-SEVERAL:]
            self.mean = max(sum(v) / SEVERAL if len(v) == SEVERAL else 1. for v in self.shares)      # of the better leg
            if self.mean < (SHARE_LEANING if self.lean > LEANING else SHARE):
                self.found = [got / LIMIT[2]] * BELIEVE
        if len(self.found) >= BELIEVE:
            self.tire(n)

    def tire(self, n):
        if n.cap == 1.:                            # what the knees seemed to be was this
            n.knee, n.knee_gain, n.trunk_mass = [1., 1.], [1., 1.], 31.
            n.grip, n.slippery = [.6, .6], [0., 0.]
            n.gives, n.weak_hip = [1.] * 12, 0.
        n.cap = min(CAP_MAX, max(CAP_MIN, sorted(self.found[-3:])[1]))
        n.tired = min(1., (1 - n.cap) / (1 - TIRED))

    def ask(self, n, command):
        leg = 1 - n.stance
        if n.mode != "walk" or n.contact[leg] or n.since_step < .03:
            self.reset(n)
            return
        if self.leg != leg:
            self.reset(n)
            self.leg = leg
        matrix, rest = n.equation
        rows = slice(6 + 6 * leg, 12 + 6 * leg)
        self.last = leg, matrix[rows].copy(), rest[rows].copy(), np.array(n.speeds), np.array(command[6 * leg:6 * leg + 6]) * LIMIT[:6]
