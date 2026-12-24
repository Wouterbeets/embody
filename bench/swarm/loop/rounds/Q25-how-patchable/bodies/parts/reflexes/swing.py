"""SWING: carry the free foot from where it left the ground to the foothold, and say when it has landed.

reads   foot stance heading turn foothold foot_yaw clearance phase step_time since_step contact
writes  swing_acc (m/s2, rad/s2) foot_error; lift(): since_step phase step_time foothold lifted_at
starts  lift(): the other foot has landed, or standing up is done
ends    landed(): contact late in the swing, or 0.15 s overdue
"""
from cmath import rect
from math import atan2, cos, hypot, pi, sin

from contract import DT, Promise, clip
from stride import STEP_TIME

LIFT = .075                 # m, top of the path
PRESS_IN = .012             # m below the floor at the end, so that it does touch
SEARCH = .32                # m/s downwards when the floor is late
OVERDUE = .15               # s
TRACK, TRACK_D = 500, 40    # 1/s2, 1/s: along the ground
TRACK_UP, TRACK_UP_D = 600, 45
LEVEL, LEVEL_D = 700, 45
TOES, TOES_D = 500, 40


class Swing:
    PROMISES = [
        Promise("swing: foot follows its path (m off)", lambda n: hypot(*n.foot_error[:2]) < .06, lambda n: hypot(*n.foot_error[:2]),
                when=lambda n: n.mode == "walk" and .92 < n.phase < 1. and n.steps > 1),
        Promise("swing: the foot lands less than 0.06 s late", lambda n: n.since_step < STEP_TIME + .06, lambda n: n.since_step,
                when=lambda n: n.mode == "walk" and .2 < n.since_step < .21, until=lambda n: n.since_step < .1 or n.since_step >= STEP_TIME + .06, within=1.),
    ]

    def reset(self, n):
        n.foot_error, n.foothold, n.step_time = (0, 0, 0), None, STEP_TIME
        self.overdue = 0.

    def lift(self, n):
        foot = n.foot[1 - n.stance]
        n.since_step, n.phase, n.step_time, n.foothold, n.lifted_at = 0., 0., STEP_TIME, None, foot[:2]
        self.from_height, self.from_yaw = foot[2], atan2(foot[9], foot[6])

    def run(self, n):
        foot, T, s = n.foot[1 - n.stance], n.step_time, n.phase
        side, toes = 1 if n.stance == 0 else -1, rect(1, n.foot_yaw)
        # share of the way: place, speed, acceleration; the same for the bow around the standing leg
        w = pi / T
        go, go_v, go_a = .5 - .5 * cos(pi * s), .5 * w * sin(pi * s), .5 * w ** 2 * cos(pi * s) if s < 1 else 0.
        up, up_v, up_a = 16 * s * s * (1 - s) ** 2, 32 * s * (1 - s) * (1 - 2 * s) / T, 32 * (1 - 6 * s + 6 * s * s) / T ** 2
        bow = -side * 1j * toes * (.025 + .08 * max(0., side * n.turn) + n.clearance)
        acc = []
        for i, (goal, b) in enumerate(((n.foothold.real, bow.real), (n.foothold.imag, bow.imag))):
            d = goal - n.lifted_at[i]
            acc.append(d * go_a + b * up_a + TRACK * (n.lifted_at[i] + d * go + b * up - foot[i]) + TRACK_D * (d * go_v + b * up_v - foot[3 + i]))
        if s < 1:
            self.overdue = 0.
            z = LIFT * up - PRESS_IN * s ** 8 + self.from_height * (1 - s) ** 3
            z_v, z_a = (LIFT * 32 * s * (1 - s) * (1 - 2 * s) - 8 * PRESS_IN * s ** 7) / T, LIFT * up_a
        else:
            self.overdue += DT
            z, z_v, z_a = -PRESS_IN - SEARCH * self.overdue, -SEARCH, 0
        acc.append(clip(z_a + TRACK_UP * (z - foot[2]) + TRACK_UP_D * (z_v - foot[5]), -150, 150))
        off = (complex(foot[0], foot[1]) - n.foothold) / toes
        n.foot_error = off.real, off.imag, foot[2] - z                          # ahead, left, above
        turn = (n.foot_yaw - self.from_yaw + pi) % (2 * pi) - pi
        yaw_off = (self.from_yaw + turn * go - atan2(foot[9], foot[6]) + pi) % (2 * pi) - pi
        n.swing_acc = [*acc, LEVEL * foot[11] - LEVEL_D * foot[15], -LEVEL * foot[8] - LEVEL_D * foot[16], TOES * yaw_off - TOES_D * (foot[17] - turn * go_v)]

    def landed(self, n):
        near = n.phase > .93 or n.phase > .6 and hypot(*n.foot_error[:2]) < .22
        return n.contact[1 - n.stance] and near or n.since_step > STEP_TIME + OVERDUE
