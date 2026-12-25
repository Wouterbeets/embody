"""Find a steady sideways push (wind) from one stride's balance of forces.

Over a full stride the pelvis gains the speed that the lean over the feet gives it, g/h times the distance from the foot to the
centre of mass, and nothing else. What is left over is a push from outside, as an acceleration in world axes.
"""
import math

G, HEIGHT = 9.81, .9
MASS = 48.4
AHEAD = .25         # m/s2 that a healthy stride seems to be pushed forward
CLEAR = .8          # m/s2 that the push must exceed in the middle one of the last strides to be believed
GONE = .4           # m/s2 under which it is forgotten again
STRIDES = 5
MOST = 1.3
SLOWEST = .04       # share of a new stride in the estimate once many have been seen


def median(v):
    v = sorted(v)
    return v[len(v) // 2]


class Wind:
    def __init__(self):
        self.push, self.found = [0., 0.], False
        self.restart()

    def restart(self):
        """After a fall. What was found stays."""
        self.strides, self.begun, self.since, self.speeds = [], [None, None], [0, 0], []
        self.total, self.time = [0., 0., 0.], 0

    def look(self, s, u):
        """This tick's state and the last command in; the outside push in world axes out."""
        roll, pitch, yaw, q = s["roll"], s["pitch"], s["yaw"], s["q"]
        c, d = math.cos(yaw), math.sin(yaw)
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
        # the smaller part is mostly error of the estimate
        most = max(map(abs, self.push))
        return [v if abs(v) > .7 * most else 0. for v in self.push] if self.found else [0., 0.]

    def _stride(self, k, c, d):
        now = [sum(v[i] for v in self.speeds) / len(self.speeds) for i in (0, 1)] + self.total + [self.time]
        old, self.begun[k] = self.begun[k], now
        if old is None or not 150 < now[5] - old[5] < 400 or now[4] == old[4]:
            return
        T, n = .002 * (now[5] - old[5]), now[4] - old[4]
        out = [(now[i] - old[i]) / T - G / HEIGHT * (now[2 + i] - old[2 + i]) / n - AHEAD * (c, d)[i] for i in (0, 1)]
        self.strides = (self.strides + [out])[-STRIDES:]
        self.last = out
        if len(self.strides) < STRIDES:
            return
        mid = [median([v[i] for v in self.strides]) for i in (0, 1)]
        size = math.hypot(*mid)
        self.size = size
        if size > MOST:
            mid = [v * MOST / size for v in mid]
        if self.found:
            self.found = math.hypot(*self.push) > GONE
            self.count += 1
            w = max(SLOWEST, 1 / self.count)
            self.push = [p + w * (m - p) for p, m in zip(self.push, mid)]
        elif size > CLEAR:
            self.found, self.push, self.count = True, mid, 3
