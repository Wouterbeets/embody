"""STAND: take over a robot that was just stood up, come to walking height, and shift the weight for the first step.

reads   pos rpy foot heading stance since_step capture fall_rate
writes  mode stance since_step heading turn height off_plan cop toe heel half_width carries swings
starts  mode init: after switching on and after every fall
ends    done(): the weight is where the first step needs it (within 2 cm sideways), or 1.2 s have passed. Then the first foot lifts.
"""
from cmath import rect
from math import exp

from contract import Promise, clip
from stride import AHEAD, HEIGHT, STEP_TIME, WIDTH

SETTLE = .35                # s before the weight moves
SHIFT = .25                 # s to move it
GIVE_UP = 1.2               # s, then step anyway
RISE = .5                   # s to reach walking height
PUSH = 1.5                  # pressure moves this many times the error of the capture point
FIRST_STANCE = 0            # left leg carries the first step
SOLE = .13, -.065, .045     # m: toe, heel, half width it may press on


class Stand:
    PROMISES = [Promise("stand: ready for the first step before giving up (s)", lambda n: n.since_step < GIVE_UP - .05, lambda n: n.since_step,
                        when=lambda n: n.mode == "stand", until=lambda n: n.mode == "walk" or n.since_step >= GIVE_UP - .05, within=2.)]

    def reset(self, n):
        n.since_step = 0.

    def begin(self, n):
        n.mode, n.stance, n.since_step, n.heading, n.turn = "stand", FIRST_STANCE, 0., n.rpy[2], 0.
        self.from_height = n.pos[2]

    def run(self, n):
        left, right = (complex(*f[:2]) for f in n.foot)
        middle, forward = (left + right) / 2, rect(1, n.heading)
        side = 1 if n.stance == 0 else -1
        goal = middle + forward * AHEAD
        if n.since_step > SETTLE:
            first = complex(*n.foot[n.stance][:2]) + forward * AHEAD - 1j * side * forward * WIDTH / (exp(n.fall_rate * STEP_TIME) + 1)
            goal = goal + (first - goal) * clip((n.since_step - SETTLE) / SHIFT, 0, 1)
        n.off_plan = n.capture - goal
        press = (n.capture + n.off_plan * PUSH - middle) / forward
        n.cop = middle + forward * complex(clip(press.real, -.05, .11), clip(press.imag, -.14, .14))
        rise = clip(n.since_step / RISE, 0, 1)
        n.height = self.from_height + (HEIGHT - self.from_height) * rise * rise * (3 - 2 * rise)
        n.toe, n.heel, n.half_width = SOLE
        n.carries, n.swings = (1, 1), -1

    def done(self, n):
        return n.since_step > SETTLE + SHIFT and abs((n.off_plan / rect(1, n.heading)).imag) < .02 or n.since_step > GIVE_UP
