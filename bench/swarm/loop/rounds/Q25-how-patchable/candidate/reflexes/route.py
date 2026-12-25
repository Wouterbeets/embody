"""ROUTE: turn the next waypoint into a wanted speed and turn rate.

reads   goal pos heading steps weak slow slippery tired weak_hip gives lean
writes  speed turn
starts  with the first step; full turning only after 6 steps
ends    with a fall
"""
from math import atan2, pi, sin

from contract import DT, Promise, clip

TOP_SPEED = 2.2             # m/s straight ahead
TOP_SPEED_WEAK = 1.95       # m/s with a weak knee
TOP_SPEED_SLIPPERY = 1.9    # m/s with a slippery foot
TOP_SPEED_TIRED = 2.0       # m/s with motors that give only 60% at most
WEAK_HIP_AT = .35           # with a hip pitch motor that gives this share ..
TOP_SPEED_WEAK_HIP, PER_SHARE = 1.13, 2.3     # .. m/s, and so much more per share
LEAN_TIRED, LEAN_SLOWS_TIRED = .07, 3.      # the same with tired motors
LEAN, LEAN_SLOWS = .04, 7.  # rad: with a weak hip, a trunk that hangs forward more says too fast; share of the speed per rad
TURN_GAIN = 2.5             # rad/s per rad off course
TURN_MAX = .7               # rad/s
SIDE_ACC = 1.1              # m/s2: speed times turn rate stays below it
SIDE_ACC_SLIPPERY = .7      # the same with a slippery foot
SPEED_CHANGE = .8           # m/s2
TURN_CHANGE = 2.            # rad/s2
ORBIT, SLOWEST = .7, .3     # rad off course, m/s
CAUTION = 1.6, 2.           # m/s for so many seconds after a foot was found slippery
WARM_UP = 6                 # steps


def off_course(n):
    a = atan2(n.goal[1] - n.pos[1], n.goal[0] - n.pos[0]) - n.heading
    return (a + pi) % (2 * pi) - pi


class Route:
    slid = 0.                                   # s since a foot was found slippery

    PROMISES = [
        Promise("route: moves at 70% of the wanted speed (m/s)", lambda n: abs(complex(*n.com_vel[:2])) > .7 * n.speed,
                lambda n: abs(complex(*n.com_vel[:2])), when=lambda n: n.mode == "walk" and n.steps > 8, within=.3),
        Promise("route: faces the waypoint within 3 s (rad off)", lambda n: abs(off_course(n)) < .5, off_course,
                when=lambda n: n.mode == "walk" and n.steps > 8, within=3.),
    ]

    def reset(self, n):
        n.speed = n.turn = 0.

    def run(self, n):
        off = off_course(n)
        slip = max(n.slippery)
        top = min(TOP_SPEED + (TOP_SPEED_WEAK - TOP_SPEED) * n.weak, TOP_SPEED + (TOP_SPEED_SLIPPERY - TOP_SPEED) * slip, TOP_SPEED + (TOP_SPEED_TIRED - TOP_SPEED) * n.tired,
                  TOP_SPEED_WEAK_HIP + PER_SHARE * (min(n.gives[2], n.gives[8]) - WEAK_HIP_AT))
        if n.weak_hip > 0:
            top *= 1 - clip(LEAN_SLOWS * (n.lean - LEAN), 0, .4)
        elif n.tired > 0:
            top *= 1 - clip(LEAN_SLOWS_TIRED * (n.lean - LEAN_TIRED), 0, .3)
        self.slid = self.slid + DT if slip > 0 else 0.
        if 0 < self.slid < CAUTION[1]:
            top = min(top, CAUTION[0])
        speed = top * clip(1.15 - .6 * abs(off), .45, 1.) * (1 - .15 * n.slow)
        away = abs(complex(n.goal[0] - n.pos[0], n.goal[1] - n.pos[1]))
        if abs(off) > ORBIT:                    # a waypoint inside the turning circle would be circled for ever
            speed = min(speed, max(SLOWEST, TURN_MAX * away / (2 * sin(min(abs(off), pi / 2)))))
        most = min(TURN_MAX, (SIDE_ACC + (SIDE_ACC_SLIPPERY - SIDE_ACC) * slip) / max(speed, .5))
        turn = clip(TURN_GAIN * off, -most, most) * clip(n.steps / WARM_UP, 0, 1) * (1 - .7 * n.slow)
        n.turn += clip(turn - n.turn, -TURN_CHANGE * DT, TURN_CHANGE * DT)
        n.speed += clip(speed - n.speed, -SPEED_CHANGE * DT, SPEED_CHANGE * DT)
