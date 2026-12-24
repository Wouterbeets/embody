"""ROUTE: turn the next waypoint into a wanted speed and turn rate.

reads   goal pos heading steps weak slow
writes  speed turn
starts  with the first step; full turning only after 6 steps
ends    with a fall
"""
from math import atan2, pi

from contract import DT, Promise, clip

TOP_SPEED = 2.2             # m/s straight ahead
TOP_SPEED_WEAK = 1.95       # m/s with a weak knee
TURN_GAIN = 2.5             # rad/s per rad off course
TURN_MAX = .7               # rad/s
SIDE_ACC = 1.1              # m/s2: speed times turn rate stays below it
SPEED_CHANGE = .8           # m/s2
TURN_CHANGE = 2.            # rad/s2
WARM_UP = 6                 # steps


def off_course(n):
    a = atan2(n.goal[1] - n.pos[1], n.goal[0] - n.pos[0]) - n.heading
    return (a + pi) % (2 * pi) - pi


class Route:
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
        speed = (TOP_SPEED + (TOP_SPEED_WEAK - TOP_SPEED) * n.weak) * clip(1.15 - .6 * abs(off), .45, 1.) * (1 - .15 * n.slow)
        most = min(TURN_MAX, SIDE_ACC / max(speed, .5))
        turn = clip(TURN_GAIN * off, -most, most) * clip(n.steps / WARM_UP, 0, 1) * (1 - .7 * n.slow)
        n.turn += clip(turn - n.turn, -TURN_CHANGE * DT, TURN_CHANGE * DT)
        n.speed += clip(speed - n.speed, -SPEED_CHANGE * DT, SPEED_CHANGE * DT)
