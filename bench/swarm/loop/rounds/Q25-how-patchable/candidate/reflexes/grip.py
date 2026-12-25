"""GRIP: measure how much sideways force a sliding foot still gives, and tell the solver and the walk not to ask for more.

reads   cap strength stumble mode stance since_step foot contact com_vel
writes  grip (friction of each foot, learned, kept through falls) slippery (0 to 1 per foot)
runs    every tick, after the senses, unless hips are weak or motors tired, which makes good feet slide too
A foot that slides gives exactly its friction: the sideways acceleration of the whole body over its load.
"""
from math import hypot

from contract import DT, Promise, clip

GRIP = .6                   # a healthy foot, as far as the solver may ask
SLIDES = .30                # m/s: a standing foot faster than this slides
WINDOW = 10                 # ticks over which the push of the floor is measured
LOW, HIGH = .06, .45        # believable friction of a slippery foot
LEARN = .06                 # share of the error per tick
SURE = 25                   # ticks of sliding before it is believed
NONE, FULL = .42, .30       # friction at which the walk begins to change, and is changed fully


class Grip:
    PROMISES = [Promise("grip: the floor holds the foot (friction seen)", lambda n: min(n.grip) > .5, lambda n: min(n.grip),
                        when=lambda n: n.mode == "walk" and .1 < n.since_step < .11)]

    def __init__(self):
        self.seen, self.count = [GRIP, GRIP], [0, 0]
        self.recent = []

    def reset(self, n):
        self.recent = []

    def run(self, n):
        k = n.stance
        foot = n.foot[k]
        slides = n.mode == "walk" and n.cap == 1. and min(n.strength[2], n.strength[8]) > .9 and n.stumble < .3 and n.since_step > .03 and n.contact[k] and not n.contact[1 - k] and hypot(foot[3], foot[4]) > SLIDES \
            and abs(foot[5]) < .25 and hypot(foot[8], foot[11]) < .12
        if not slides:
            self.recent = []
            return
        self.recent = (self.recent + [tuple(n.com_vel)])[-WINDOW:]
        if len(self.recent) < WINDOW:
            return
        a = [(sum(v[i] for v in self.recent[-3:]) - sum(v[i] for v in self.recent[:3])) / 3 / ((WINDOW - 3) * DT) for i in range(3)]
        if a[2] < -6:
            return
        mu = hypot(a[0], a[1]) / (9.81 + a[2])
        self.count[k] += 1
        self.seen[k] = mu if self.count[k] == 1 else self.seen[k] + max(LEARN, 1 / self.count[k]) * (mu - self.seen[k])
        if self.count[k] >= SURE:
            n.grip[k] = clip(self.seen[k], LOW, HIGH) if self.seen[k] < HIGH else GRIP
            n.slippery[k] = clip((NONE - n.grip[k]) / (NONE - FULL), 0, 1)
