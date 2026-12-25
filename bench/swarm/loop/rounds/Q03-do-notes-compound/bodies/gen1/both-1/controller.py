"""Step-by-step walker (gains from the reference walker) that turns its walking frame towards the goal."""
import json
import math
from pathlib import Path

from reader import Reader

P = dict(rate=0.8, pur=1.8, yk=2.8, fast=0.2, cap=1.83, tight=0.5, hard=1.05, kpsi=0.05, klean=0.03, hy=0.0, slew=3.0, stand=150, ykick=1.0, tkick=600, sway=0.0, t1=132, kst=0.15, tst=1000, v0=0.5, lag=0.45)
try:
    P.update(json.loads((Path(__file__).resolve().parent / "params.json").read_text()))
except OSError:
    pass


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def clip(v, a):
    return a if v > a else -a if v < -a else v


class Controller:
    def __init__(self):
        self.read = Reader()
        self.note = None
        self.n = 0
        self.gi = None
        self.b = [0., 0.]
        self.reset()

    def reset(self):
        self.tick = 0
        self.h = None
        self.gi = None

    def act(self, raw):
        s = self.read(raw)
        self.n += 1
        if not s["ok"]:
            self.reset()
            self.note = "off"
            return [0.] * 12
        x, y, z, wx, wy, wz = s["x"], s["y"], s["z"], s["wx"], s["wy"], s["wz"]
        q, dq, c, goal = s["q"], s["dq"], s["contact"], s["goal"]
        yaw0 = s["yaw"]
        roll, pitch = self.level(s, wx, wy, wz)
        if self.h is None:
            self.h, self.w, self.vf, self.lf, self.sw, self.tp, self.drift, self.tight, self.easy, self.va = yaw0, 0., 0., 0., 1, 0, 0., 0., 0., 0.
            self.xtd, self.ytd = x, y
        self.tick += 1
        cy, sy = math.cos(yaw0), math.sin(yaw0)
        fv = cy * s["vx"] + sy * s["vy"] - 0.0551 * 0 - 0.126 * wy
        lv = -sy * s["vx"] + cy * s["vy"] + 0.126 * wx
        self.vf += (fv - self.vf) * 0.0551
        self.lf += (lv - self.lf) * 0.0551
        fv, lv = self.vf, self.lf
        u = [0.] * 12
        if self.tick < P["stand"]:
            qd = (0, 0, -0.26, 0.54, -0.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i]
            d = P["sway"] * clip((self.tick - 90) / 30, 1.) if self.tick > 90 else 0.
            for o in (0, 6):                    # sway over the left foot, which stands first
                u[o + 1] -= 8 * d
                u[o + 5] += 8 * d
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - 0.1 * wx
                u[o + 4] += 13.9 * pitch + 0.54 * wy + 5 * fv
                u[o + 5] += -0.56 * roll + 0.77 * wx - 0.72 * lv
            return [clip(a, 1.) for a in u]
        # steer
        dx, dy = goal[0] - x, goal[1] - y
        D = math.hypot(dx, dy)
        k = self.tick - P["stand"]
        if k > 500 and fv > 0.5:                # the body often travels a little beside its heading
            v = clip(math.atan2(lv, fv) + wrap(yaw0 - self.h) + P["lag"] * self.w, .4)
            self.drift += (v - self.drift) / 1000
        err = wrap(math.atan2(dy, dx) - self.h - self.drift)
        ramp = clip((k - 300) / 700, 1.) if k > 300 else 0.
        need = 2 * max(fv, .5) * math.sin(clip(err, 1.57)) / max(D, 1.) * P["pur"]
        want = P["yk"] * err
        if abs(need) > abs(want):
            want = need
        R = max(fv, .5) / P["rate"]
        if abs(err) > .7 and math.hypot(D * math.cos(err), D * abs(math.sin(err)) - R) < R - 0.9:
            want = 0.                           # inside the turning circle: walk on, then come back
        lim = clip(abs(need) - P["rate"] + 0.2, .4) / .4 if abs(need) > P["rate"] - 0.2 and D < 4 else 0.
        lim = max(lim, clip((abs(err) - .5) / .5, 1.) if abs(err) > .5 else 0.)
        self.tight += (lim - self.tight) / 100
        want = clip(want, (P["rate"] + (P["hard"] - P["rate"]) * self.tight) * ramp)
        self.w += clip(want - self.w, P["slew"] / 500)
        self.h = wrap(self.h + self.w / 500)
        yaw = wrap(yaw0 - self.h)
        level = max(abs(self.inn[0]), abs(self.inn[1])) < .02 and abs(roll) < .06 and abs(pitch) < .06 and abs(yaw) < .4
        easy = max(0., 1 - abs(self.w) / .5) if level else 0.
        self.va += (fv - self.va) / 300         # a heavier body runs faster by itself: no hurry then
        easy *= max(0., min(1., (P["cap"] - self.va) / .1))
        self.easy += (easy - self.easy) / 400   # hurry only on a straight and steady stretch
        go = clip((k - 1000) / 1000, 1.) if k > 1000 else 0.
        vref = 0.8685 + go * (P["fast"] * self.easy - P["tight"] * self.tight - .3 * max(0., self.va - P["cap"] - .05))

        self.tp += 1
        sw, st = self.sw, 1 - self.sw
        so, to, side = 6 * sw, 6 * st, 1 if sw == 0 else -1
        T = 132.701 if k > P["t1"] else P["t1"]
        ph = min(1., self.tp / T)
        ch, sh = math.cos(self.h), math.sin(self.h)
        ex, ey = x - self.xtd, y - self.ytd
        d, dl = ch * ex + sh * ey, -sh * ex + ch * ey
        acc = self.w * max(0., fv)
        phid = 0.0672 + 0.1854 * d + 0.1073 * (fv - vref)
        if k < P["tst"]:                        # gather speed over a few steps, not at once
            phid += P["kst"] * max(0., fv - (P["v0"] + (1.65 - P["v0"]) * k / P["tst"]))
        psid = side * 0.0841 + 0.5519 * dl - P["kpsi"] * acc
        rl = roll + P["klean"] * acc
        hp, hr = -phid - pitch, psid - roll
        kn = 1.1288 if ph < 0.4478 else 0.3357
        ka, kar = -(pitch + q[so + 2] + q[so + 3]), -(roll + q[so + 1])
        u[so] = 9.1785 * (side * 0 + P["hy"] * self.w - q[so]) - 0.3448 * dq[so]
        for j, t in ((1, hr), (2, hp), (3, kn)):
            u[so + j] = 9.1785 * (t - q[so + j]) - 0.3448 * dq[so + j]
        u[so + 4] = 3.8163 * (ka - q[so + 4]) - 0.05 * dq[so + 4]
        u[so + 5] = 3.8163 * (kar - q[so + 5]) - 0.05 * dq[so + 5]
        u[to + 2] = 5.5919 * (pitch + 0.0265) + 0.6602 * wy - 0.3725 * u[so + 2]
        u[to + 1] = 4.2889 * rl + 1.3884 * wx - 0.3725 * u[so + 1]
        yk = 1 + (P["ykick"] - 1) * max(0., 1 - k / P["tkick"])
        u[to] = yk * (2 * yaw + 0.2 * (wz - self.w))
        u[to + 3] = 15.4926 * (0.361 - q[to + 3]) - 0.2 * dq[to + 3] - 0.0802 + 15.8279 * (z - 0.864)
        u[to + 4] = 0.8008 * (fv - vref) + 3.9708 * pitch - 0.05 * dq[to + 4]
        u[to + 5] = rl - 0.05 * dq[to + 5]
        if (self.tp > 0.572 * T and c[sw]) or self.tp > 1.6 * T:
            self.xtd, self.ytd, self.sw, self.tp = x, y, st, 0
        self.note = [round(a, 3) for a in (self.h, err, self.w, fv, lv, self.tp, sw, self.drift, self.tight, self.easy, self.va, *self.b, roll, pitch)]
        return [clip(a, 1.) for a in u]

    def level(self, s, wx, wy, wz):
        """Attitude from the gyro, held in place by the attitude sensor; a jump between the two is a sensor fault,
        which is then subtracted. After a fall the robot is stood up straight, so the first readings show the fault itself."""
        m = (s["roll"], s["pitch"])
        if self.gi is None:
            self.gi, self.fresh, self.inn = [0., 0.], 0, [0., 0.]
            self.sum = [0., 0.]
        g, b = self.gi, self.b
        r, p = g
        a = wy * math.sin(r) + wz * math.cos(r)
        g[0] += (wx + a * math.tan(clip(p, 1.2))) / 500
        g[1] += (wy * math.cos(r) - wz * math.sin(r)) / 500
        self.fresh += 1
        for i in (0, 1):
            if self.fresh <= 15:
                self.sum[i] += m[i] - g[i]
                if self.fresh == 15 and abs(self.sum[i] / 15 - b[i]) > 0.02:
                    b[i] = self.sum[i] / 15
                continue
            e = m[i] - b[i] - g[i]
            self.inn[i] += (e - self.inn[i]) / 12
            if abs(self.inn[i]) > 0.03:
                b[i] += self.inn[i]
                self.inn[i] = 0.
            else:
                g[i] += e / 1000
        return g[0], g[1]
