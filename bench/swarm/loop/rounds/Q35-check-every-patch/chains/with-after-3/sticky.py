"""Find a knee that has become sticky (dry friction), from the torque it takes to move the swinging leg.

A free knee in the air needs a known torque for its motion. What it needs beyond that, along its motion, is friction.
"""
import math
from collections import deque

SPAN = 5            # ticks to each side over which acceleration is measured
SHARE = .02         # weight of each new reading
FOUND = 90.         # Nm
GONE = 40.          # Nm
UPRIGHT = .35       # rad
MOVING = 1.5        # rad/s


class Sticky:
    def __init__(self):
        self.friction, self.found = [0., 0.], [0., 0.]
        self.restart()

    def restart(self):
        """After a fall the history is broken. What was found stays until the knee moves freely."""
        self.past = deque(maxlen=2 * SPAN + 1)
        self.torque = deque(maxlen=2 * SPAN + 1)
        self.air = [0, 0]

    def look(self, s):
        """This tick's state in; how sticky each knee is, 0 or 1, out."""
        q, dq = s["q"], s["dq"]
        self.past.append((s["pitch"], q[2], q[3], dq[2], dq[3], dq[4], q[8], q[9], dq[8], dq[9], dq[10]))
        if abs(s["roll"]) > UPRIGHT or abs(s["pitch"]) > UPRIGHT:
            self.restart()                          # falling: feet that hit the floor feel like friction
            return list(self.found)
        for k in (0, 1):
            self.air[k] = 0 if s["contact"][k] else self.air[k] + 1
            if self.air[k] < 4 * SPAN or len(self.past) <= 2 * SPAN or len(self.torque) <= 2 * SPAN:
                continue
            o, mid = 1 + 5 * k, self.past[SPAN]
            a = [(self.past[-1][o + j] - self.past[0][o + j]) / (4e-3 * SPAN) for j in (2, 3, 4)]
            v = sum(p[o + 3] for p in self.past) / len(self.past)
            if abs(v) < MOVING:
                continue
            push = 180 * sum(t[k] for t in list(self.torque)[1:]) / (2 * SPAN)
            bend = mid[o + 1]
            free = (.29 * a[1] + 2.8 * v - 45 * math.sin(mid[0] + mid[o] + bend) + (.42 - .13 * math.cos(bend)) * a[0]
                    + .1 * mid[o + 2] ** 2 * math.sin(bend) + .02 * a[2] + 30)
            extra = max(-200., min(200., (push - free) * (1 if v > 0 else -1)))
            self.friction[k] += SHARE * (extra - self.friction[k])
            if self.friction[k] > FOUND:
                self.found[k] = 1.
            elif self.friction[k] < GONE:
                self.found[k] = 0.
        return list(self.found)

    def sent(self, u):
        self.torque.append((u[3], u[9]))
