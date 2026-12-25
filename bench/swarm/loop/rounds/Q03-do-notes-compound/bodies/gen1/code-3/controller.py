"""Reference-walker gait, rewritten around a slewed heading: steers to the waypoint, reads both telemetry formats."""
from collections import deque
from math import sin, cos, tan, atan2, hypot, pi, exp

P = dict(rate=0.7, vref=0.8685, T=132.701, kv=0.1073, phi0=0.0672, kd=0.1854, khip=15.8279, klat=0.12, kff=0.1, bias=1, lean=.0265, va=.8685, ka=.8008, kst=.361, kn1=1.1288, kn2=.3357, tk=.4478, tsw=.572)
P0 = dict(P)
SCHED = None
FAST = dict(phi0=.03, kd=.14, va=1.0, rate=.85)     # reached between FT0 and FT1 ticks after each start
FT0, FT1 = 700, 1700
D = pi / 180
NAMES = [a + "_" + b for a in "lr" for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def cl(v, a=1.0):
    return a if v > a else -a if v < -a else v


SIDES = (("l", "left"), ("r", "right"))
JN = ("hipyaw", "hiproll", "hippitch", "knee", "anklepitch", "ankleroll")


def flat(o, path, out):
    """Leaves of a nested message, as (lower-case path, value)."""
    if isinstance(o, dict):
        for k, v in o.items():
            flat(v, path + "/" + str(k).lower(), out)
    else:
        out.append((path, o))
    return out


def vec(L, names, n=3):
    """A vector by any of its names, in rad / m, or None."""
    for nm in names:
        for p, v in L:
            t = p.rsplit("/", 1)[1]
            if (t == nm or t.startswith(nm + "_")) and isinstance(v, (list, tuple)) and len(v) >= n:
                k = D if "deg" in t or "dps" in t else 0.001 if t.endswith("_mm") or t.endswith("mmps") else 1.0
                return [float(a) * k for a in v]
    return None


def sca(L, name):
    for p, v in L:
        t = p.rsplit("/", 1)[1]
        if (t == name or t.startswith(name + "_")) and isinstance(v, (int, float)):
            return float(v) * (D if "deg" in t or "dps" in t else 0.001 if t.endswith("_mm") else 1.0)
    raise KeyError(name)


def generic(s):
    L = flat(s, "", [])
    d = {}
    p = vec(L, ("pos", "position", "xyz", "p"))
    base = [(a, b) for a, b in L if "joint" not in a and "motor" not in a]
    jl = [(a, b) for a, b in L if "joint" in a or "motor" in a]
    p = vec(base, ("pos", "position", "xyz", "p")) or [sca(base, k) for k in "xyz"]
    v = vec(base, ("vel", "velocity", "v", "lin_vel")) or [sca(base, k) for k in ("vx", "vy", "vz")]
    e = vec(base, ("rpy", "euler", "attitude", "orientation")) or [sca(base, k) for k in ("roll", "pitch", "yaw")]
    g = vec(base, ("gyro", "omega", "angvel", "ang_vel", "w", "rates")) or [sca(base, k) for k in ("wx", "wy", "wz")]
    d["x"], d["y"], d["z"] = p[:3]
    d["vx"], d["vy"], d["vz"] = v[:3]
    d["roll"], d["pitch"], d["yaw"] = e[:3]
    d["wx"], d["wy"], d["wz"] = g[:3]
    q = vec(jl or L, ("pos", "q", "position", "angle", "angles"), 12)
    dq = vec(jl or L, ("vel", "dq", "velocity", "qd", "speed"), 12)
    if q is None or dq is None:
        q, dq = [], []
        for sd in SIDES:
            for n in JN:
                got = [None, None]
                for a, b in jl:
                    c = a.replace("_", "").split("/")
                    if any(t in (sd[0] + n, sd[1] + n, n + sd[0], n + sd[1]) for t in c) or (n in c and (sd[0] in c or sd[1] in c)):
                        t = a.rsplit("/", 1)[1]
                        got[1 if ("vel" in t or "dps" in t or t in ("dq", "qd")) else 0] = b * (D if "deg" in t or "dps" in t else 1.0)
                q.append(got[0] + 0.0)
                dq.append(got[1] + 0.0)
    d["q"], d["dq"] = q, dq
    c = [0, 0]
    for a, b in L:
        if "feet" in a or "foot" in a or "contact" in a:
            t = a.rsplit("/", 1)[1]
            if isinstance(b, (list, tuple)):
                c = [int(b[0] > 0), int(b[1] > 0)]
            elif t[0] == "l":
                c[0] = int(b > 0)
            elif t[0] == "r":
                c[1] = int(b > 0)
    d["contact"] = c
    d["goal"] = vec(L, ("goal", "waypoint", "target", "wp"), 2)
    st = [b for a, b in L if isinstance(b, str) and a.rsplit("/", 1)[1] in ("state", "status", "mode")]
    d["status"] = "down" if any(b.lower() in ("down", "fallen", "fall") for b in st) else "ok"
    return d


def decode(s):
    return s if "q" in s and "roll" in s and "goal" in s else generic(s)


class Controller:
    def __init__(self):
        self.note = None
        self.br = self.bp = 0.0      # attitude bias estimates
        self.er = self.ep = 0.0      # stance-foot attitude minus imu, slow average
        self.r0 = self.p0 = 0.0      # the same, learned while healthy
        self.gb = [0.0, 0.0, 0.0]
        self.n = 0
        self.jr = self.jp = self.Ia = self.Ib = self.Ea = self.Eb = 0.0
        self.J, self.arm = deque(maxlen=24), None
        self.last = None
        self.reset()

    def reset(self):
        self.tick = 0
        self.gb = [0.0, 0.0, 0.0]
        self.tp = 0
        self.walking = False
        self.sw = 1
        self.h = None
        self.vf = self.lf = self.lb = 0.0
        self.hr = self.k = self.fs = 0.0
        self.calm = 0
        self.shaken = self.away = False
        self.want = 0.0
        self.prev = None

    def act(self, s):
        try:
            s = decode(s)
            if s["status"] != "ok":
                self.reset()
                self.note = "off"
                return [0.0] * 12
            return self.step(s)
        except (KeyError, TypeError, IndexError) as e:
            self.note = "err " + repr(e)[:80]
            return None

    def jump(self, s):
        """An angle that steps while the gyro saw no rotation is a sensor offset: measure the step and subtract it."""
        a, b, wy, wz = s["roll"], s["pitch"], s["wy"], s["wz"]
        if self.tick < 600 or self.n < 4900 or abs(a) > .35 or abs(b) > .35:
            self.J.clear()
            self.Ia = self.Ib = 0.0
            self.Ea, self.Eb = a - self.jr, b - self.jp
            self.arm = None
            return
        ea, eb = self.Ea, self.Eb       # own attitude, mostly gyro, so that the offset does not leak into the rates
        ra = (s["wx"] + (wy * sin(ea) + wz * cos(ea)) * tan(eb)) / 500
        rb = (wy * cos(ea) - wz * sin(ea)) / 500
        self.Ia += ra
        self.Ib += rb
        self.Ea += ra + .004 * (a - self.jr - ea)
        self.Eb += rb + .004 * (b - self.jp - eb)
        J = self.J
        J.append((a - self.Ia, b - self.Ib))
        if len(J) < 24:
            return
        L = list(J)
        new = [sum(v[i] for v in L[12:]) / 12 for i in (0, 1)]
        if self.arm is None:
            old = [sum(v[i] for v in L[:12]) / 12 for i in (0, 1)]
            if hypot(new[0] - old[0], new[1] - old[1]) > .03:
                self.arm = [old, 12]
            return
        self.arm[1] -= 1
        if self.arm[1] <= 0:
            da, db = new[0] - self.arm[0][0], new[1] - self.arm[0][1]
            if .045 < hypot(da, db) < .25:
                self.jr = cl(self.jr + da, .2)
                self.jp = cl(self.jp + db, .2)
                self.prev = None
            self.arm = None
            J.clear()

    def step(self, s):
        if SCHED:
            i = int(self.n / 2500) - 1
            if 0 <= i < len(SCHED):
                P.update(SCHED[i])
        # a shaken robot goes back to the slower, sturdier gait for a while
        if self.tick < FT0 or (self.tick > 1200 and self.shaken):
            self.k = max(0.0, self.k - .01)
            self.calm = 0
        else:
            self.calm += 1
            if self.calm > 300 or self.tick < 1200:
                self.k = min(1.0, self.k + 1 / (FT1 - FT0))
        k = self.k
        for n, v in FAST.items():
            P[n] = P0[n] + k * (v - P0[n])
        q, dq, c = s["q"], s["dq"], s["contact"]
        x, y, z = s["x"], s["y"], s["z"]
        self.jump(s)
        rr, pr = s["roll"] - self.jr, s["pitch"] - self.jp
        yaw = s["yaw"]
        if self.prev and self.k == 1:
            for i, (a, k) in enumerate(((rr, "wx"), (pr, "wy"), (yaw, "wz"))):
                self.gb[i] += (s[k] - wrap(a - self.prev[i]) * 500 - self.gb[i]) * .001
        self.prev = (rr, pr, yaw)
        if self.n > 4000 and P["bias"]:
            self.br += (cl(self.er - cl(self.er, .008), .25) - self.br) * .005
            e = self.ep - self.p0
            self.bp += (cl(e - cl(e, .05), .08) - self.bp) * .005
        roll, pitch = rr - self.br, pr - self.bp
        wx, wy, wz = (s[k] - (b - cl(b, .03)) for k, b in zip(("wx", "wy", "wz"), self.gb))
        self.tick += 1
        self.n += 1
        # heading
        if self.h is None:
            self.h = yaw
        gx, gy = s["goal"][0] - x, s["goal"][1] - y
        want = wrap(atan2(gy, gx) - self.h) if hypot(gx, gy) > 0.3 else 0.0
        R = 1.25 * max(self.fs, .8) / P["rate"]     # a goal inside the turning circle: walk on until it is outside
        fx, fy = cos(self.h) * gx + sin(self.h) * gy, abs(-sin(self.h) * gx + cos(self.h) * gy)
        self.want = want
        far = hypot(fx, fy - R)
        self.away = abs(want) > .3 and far < (1.15 * R if self.away else R - .85)
        if self.away:
            want = 0.0
        hr = cl(want * 2.0, P["rate"]) if self.tick > 700 else 0.0
        ye = wrap(yaw - self.h)
        if hr * self.lb < 0:
            hr *= max(0.0, 1.15 - abs(self.lb) / 1.2) if abs(self.lb) > .18 else 1.0
        if hr * ye < 0:
            hr *= max(0.0, 1.25 - abs(ye) / .8) if abs(ye) > .2 else 1.0
        self.hr += (hr - self.hr) * .01
        hr = self.hr
        if abs(ye) > .8:
            self.h += ye * .01
        self.h = wrap(self.h + hr / 500)
        ch, sh = cos(self.h), sin(self.h)
        ye = wrap(yaw - self.h)
        fv = ch * s["vx"] + sh * s["vy"] - 0.126 * wy
        lv = -sh * s["vx"] + ch * s["vy"] + 0.126 * wx
        self.vf += (fv - self.vf) * 0.0551
        self.lf += (lv - self.lf) * 0.0551
        self.lb += (lv - self.lb) * .004
        self.fs += (self.vf - self.fs) * .006
        self.shaken = abs(ye) > .45 or abs(roll) > .12 or abs(pitch) > .14 or self.fs < 1.25 or self.fs > 2.2 or abs(self.want) > .9 or abs(self.lb) > .4
        fv, lv = self.vf, self.lf
        u = [0.0] * 12
        if not self.walking:
            qd = (0, 0, -.26, .54, -.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - .1 * dq[i]
            for o in (0, 6):
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - .1 * wx
                u[o + 4] += 13.9 * pitch + .54 * wy + 5 * fv
                u[o + 5] += -.56 * roll + .77 * wx - .72 * lv
            if self.tick >= 150:
                self.walking = True
                self.tp = 0
                self.sw = 1
                self.xt, self.yt = x, y
        else:
            self.tp += 1
            tp, sw = self.tp, self.sw
            so, to = 6 * sw, 6 * (1 - sw)
            side = 1 if sw == 0 else -1
            T = P["T"]
            ph = min(1.0, tp / T)
            dx, dy = x - self.xt, y - self.yt
            d, dl = ch * dx + sh * dy, -sh * dx + ch * dy
            phid = P["phi0"] + P["kd"] * d + P["kv"] * (fv - P["vref"])
            psid = side * .0841 + .5519 * dl + P["klat"] * self.lb - P["kff"] * hr * fv
            kn = P["kn1"] if ph < P["tk"] else P["kn2"]
            ka = -(pitch + q[so + 2] + q[so + 3])
            kar = -(roll + q[so + 1])
            K, B = 9.1785, .3448
            u[so] = K * (.13 * hr - q[so]) - B * dq[so]
            u[so + 1] = K * (psid - roll - q[so + 1]) - B * dq[so + 1]
            u[so + 2] = K * (-phid - pitch - q[so + 2]) - B * dq[so + 2]
            u[so + 3] = K * (kn - q[so + 3]) - B * dq[so + 3]
            u[so + 4] = 3.8163 * (ka - q[so + 4]) - .05 * dq[so + 4]
            u[so + 5] = 3.8163 * (kar - q[so + 5]) - .05 * dq[so + 5]
            u[to + 2] = 5.5919 * (pitch + P["lean"]) + .6602 * wy - .3725 * u[so + 2]
            u[to + 1] = 4.2889 * roll + 1.3884 * wx - .3725 * u[so + 1]
            u[to] = 2 * ye + .2 * (wz - hr)
            u[to + 3] = 15.4926 * (P["kst"] + cl(1.0 * max(0.0, tp / T - .85), .4) - q[to + 3]) - .2 * dq[to + 3] - .0802 + P["khip"] * (z - .864)
            u[to + 4] = P["ka"] * (fv - P["va"]) + 3.9708 * pitch - .05 * dq[to + 4] - 7 * max(0.0, q[to + 4] - .2)     # no launching off the toes
            u[to + 5] = roll - .05 * dq[to + 5]
            if c[1 - sw] and .25 < ph < .75:
                if abs(self.hr) < .15 and abs(ye) < .3 and abs(rr) < .2:
                    self.er += (rr + q[to + 1] + q[to + 5] - self.er) * .003
                if self.k == 1 and abs(ye) < .15 and abs(self.hr) < .3 and abs(pr) < .2:
                    self.ep += (pr + q[to + 2] + q[to + 3] + q[to + 4] - self.ep) * .003
                if self.n < 4900:
                    self.p0 = self.ep
            if (tp > P["tsw"] * T and c[sw]) or tp > 1.6 * T:
                self.steplen = d
                self.xt, self.yt = x, y
                self.sw = 1 - sw
                self.tp = 0
        self.note = [round(v, 3) for v in (self.h, ye, fv, self.lb, self.er, self.ep, self.gb[0], self.gb[1], self.gb[2])] + [round(self.jr, 3), round(self.jp, 3), round(self.k, 2), int(self.away), self.sw, self.tp]
        return [cl(v) for v in u]
