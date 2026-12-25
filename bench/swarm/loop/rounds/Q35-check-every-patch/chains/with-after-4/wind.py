"""Find a steady push from outside (wind), or a load that hangs on one side, from one stride's balance of forces.

Over a full stride the pelvis gains the speed that the lean over the feet gives it, g/h times the distance from the foot to the
centre of mass, and nothing else. What is left over is a push from outside, or a centre of mass that is not where it was. Both are given as an acceleration.
"""
import math

G, HEIGHT = 9.81, .9
MASS = 48.4
AHEAD = .25         # m/s2 that a healthy stride seems to be pushed forward
WIND, LOAD = 1.1, .55       # m/s2, the sizes met so far
GUESSES = ((None, 0.), ("wind", WIND), ("wind", -WIND), ("side", LOAD), ("side", -LOAD))
SPREAD = .3         # twice the variance of one stride's reading
FADE, KEPT = .93, .97       # how much of the evidence is still there a stride later, before and after a push is found
HEALTHY = 0.        # evidence needed to leave the first guess
STAY = 3.           # and to change any
DEEPEST, SHALLOW = 20., 4.  # no guess falls further behind than this once a push is found, and before
SEEN = .85          # share of its size that a push shows before the robot leans against it


class Wind:
    def __init__(self):
        self.push, self.side, self.kind = [0., 0.], 0., None
        self.strides, self.odds, self.guess = [], [0.] * len(GUESSES), 0
        self.restart()

    def restart(self):
        """After a fall. What was found stays."""
        self.begun, self.since, self.speeds = [None, None], [0, 0], []
        self.total, self.time = [0., 0., 0.], 0

    def look(self, s, u):
        """This tick's state and the last command in; the wind in world axes and the pull of a side load to the left out."""
        roll, pitch, yaw, q = s["roll"], s["pitch"], s["yaw"], s["q"]
        c, d = math.cos(yaw), math.sin(yaw)
        if abs(roll) > .35 or abs(pitch) > .35:     # falling: no stride to judge by
            self.begun = [None, None]
        cx, cy, feet = 31 * .15 * math.sin(pitch), -31 * .15 * math.sin(roll), []
        for k in (0, 1):
            hr, hp, kn = q[6 * k + 1], q[6 * k + 2], q[6 * k + 3]
            a, b = pitch + hp, pitch + hp + kn
            x1, x2, l1, l2, sr = -.4 * math.sin(a), -.4 * math.sin(b), .4 * math.cos(a), .4 * math.cos(b), math.sin(roll + hr)
            cx += 4.5 * .45 * x1 + 3 * (x1 + .45 * x2) + 1.2 * (x1 + x2 + .03)
            cy += sr * (4.5 * .45 * l1 + 3 * (l1 + .45 * l2) + 1.2 * (l1 + l2))
            feet.append((x1 + x2 + .23 * (u[6 * k + 4] if u else 0), (1 - 2 * k) * .105 + sr * (l1 + l2)))
        for k in (0, 1):
            if s["contact"][k]:
                dx, dy = cx / MASS - feet[k][0], cy / MASS - feet[k][1]
                self.total[0] += c * dx - d * dy
                self.total[1] += d * dx + c * dy
                self.total[2] += 1
        self.time += 1
        self.speeds = (self.speeds + [(s["vx"], s["vy"])])[-9:]
        for k in (0, 1):
            if s["contact"][k]:
                if self.since[k] >= 25:
                    self._stride(k, c, d)
                self.since[k] = 0
            else:
                self.since[k] += 1
        return self.push, self.side

    def _stride(self, k, c, d):
        now = [sum(v[i] for v in self.speeds) / len(self.speeds) for i in (0, 1)] + self.total + [self.time]
        old, self.begun[k] = self.begun[k], now
        if old is None or not 150 < now[5] - old[5] < 400 or now[4] == old[4]:
            return
        T, n = .002 * (now[5] - old[5]), now[4] - old[4]
        out = [(now[i] - old[i]) / T - G / HEIGHT * (now[2 + i] - old[2 + i]) / n - AHEAD * (c, d)[i] for i in (0, 1)]
        self.strides = (self.strides + [(out[0], out[1], c * out[0] + d * out[1], c * out[1] - d * out[0])])[-1:]
        self._judge()

    def _judge(self):
        """Wind keeps its direction in the world, a load on one side keeps its direction in the body."""
        x, y, ahead, left = self.strides[-1]
        for h, (kind, size) in enumerate(GUESSES):
            off = x * x + (y - SEEN * size) ** 2 if kind == "wind" else ahead * ahead + (left - SEEN * size) ** 2
            self.odds[h] = (KEPT if self.guess else FADE) * self.odds[h] - min(1., off) / SPREAD
        top = max(self.odds)
        self.odds = [max(o, top - (DEEPEST if self.guess else SHALLOW)) for o in self.odds]
        best = max(range(len(GUESSES)), key=lambda h: self.odds[h] + (HEALTHY if h == 0 and not self.guess else 0) + (STAY if h == self.guess else 0))
        self.guess = best
        self.kind, size = GUESSES[best]
        self.push, self.side = [0., size if self.kind == "wind" else 0.], size if self.kind == "side" else 0.
