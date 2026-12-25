"""Steered, retuned capture-point style walker with telemetry adapter and tilt-bias estimator."""
from math import sin, cos, atan2, pi, hypot

JN = [s + j for s in ("l_", "r_") for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
D = pi / 180
P = dict(T=132.7, vt=0.8685, dvt=0.2, slew=0.65, start=150, ff=0.09, kl=0.04, yawk=2.0, yawd=0.2, pt=-0.0265, phi0=0.0672)


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def cl(v, a=1.0):
    return a if v > a else (-a if v < -a else v)


def flat(s, path=""):
    if isinstance(s, dict):
        for k, v in s.items():
            yield from flat(v, path + "/" + str(k).lower())
    else:
        yield path, s


def pick(F, names, n=None, rad=False):
    """first field whose path contains one of the names, in order of preference; units from the key's suffix"""
    for name in names:
        for k, v in F:
            if name in k:
                f = D if rad and ("deg" in k or "dps" in k) else (0.001 if k.endswith("_mm") or k.endswith("_mmps") else 1.0)
                if isinstance(v, (list, tuple)) and (n is None or len(v) >= n):
                    return [float(a) * f for a in v]
                if n is None and isinstance(v, (int, float)):
                    return float(v) * f
    raise KeyError(names[0])


def generic(s):
    F = list(flat(s))
    st = next(str(v).lower() for k, v in F if isinstance(v, str) and k.split("/")[-1] in ("state", "status", "mode"))
    ok = st not in ("down", "fallen", "limp", "fall")
    J = [(k, v) for k, v in F if "joint" in k or "motor" in k or k in ("/q", "/dq")]
    R = [(k, v) for k, v in F if not ("joint" in k or "motor" in k or k in ("/q", "/dq"))]
    pn, vn = ("pos", "ang", "/q"), ("vel", "dq", "rate", "speed", "dps")
    if len(J) >= 24:
        q = [pick([f for f in J if n in f[0] and not any(a in f[0].split(n)[-1] for a in vn)], ("",), rad=True) for n in JN]
        dq = [pick([f for f in J if n in f[0] and any(a in f[0].split(n)[-1] for a in vn)], ("",), rad=True) for n in JN]
    else:
        q, dq = pick([f for f in J if not any(a in f[0] for a in ("vel", "/dq", "dps"))], pn, 12, True), pick(J, vn, 12, True)
    try:
        p = pick(R, ("/pos", "/position", "xyz", "/p_"), 3)
    except KeyError:
        p = [pick([f for f in R if f[0].split("/")[-1] in (a, a + "_m", a + "_mm")], ("",)) for a in "xyz"]
    v = pick(R, ("/vel", "/v_", "/v", "lin"), 2)
    try:
        e = pick(R, ("rpy", "euler", "/att"), 3, True)
    except KeyError:
        e = [pick(R, (a,), None, True) for a in ("roll", "pitch", "yaw")]
    g = pick(R, ("gyro", "omega", "/w", "ang"), 3, True)
    try:
        c = [int(a > 0) for a in pick([(k, [float(a) for a in v] if isinstance(v, list) else v) for k, v in R], ("contact", "feet", "foot"), 2)]
    except KeyError:
        c = [int(bool(v)) for k, v in R if "feet" in k or "foot" in k or "contact" in k][:2]
    goal = pick(R, ("goal", "waypoint", "target"), 2)
    return (ok, p[0], p[1], p[2], v[0], v[1], e[0], e[1], e[2], g[0], g[1], g[2], q, dq, c, goal)


def parse(s):
    if "status" not in s or "q" not in s:
        try:
            return parse3(s)
        except (KeyError, TypeError, IndexError):
            return generic(s)
    if True:
        return (s["status"] == "ok", s["x"], s["y"], s["z"], s["vx"], s["vy"], s["roll"], s["pitch"], s["yaw"],
                s["wx"], s["wy"], s["wz"], s["q"], s["dq"], s["contact"], s["goal"])


def parse3(s):
    i, o, j = s["imu"], s["odom"], s["joints"]
    g = i["gyro_dps"]
    return (s["state"] == "OK", o["x_m"], o["y_m"], o["z_m"], o["v_mps"][0], o["v_mps"][1], i["roll_deg"] * D,
            i["pitch_deg"] * D, i["yaw_deg"] * D, g[0] * D, g[1] * D, g[2] * D, [j[n]["pos_deg"] * D for n in JN],
            [j[n]["vel_dps"] * D for n in JN], [int(s["feet"]["left"]), int(s["feet"]["right"])], s["nav"]["waypoint"])


class Controller:
    def __init__(self):
        self.note = None
        self.br = 0.0
        self.bp = 0.145
        self.n = 0
        self.cr = self.cp = 0.0
        self.base = 0.145
        self.reset()

    def reset(self):
        self.tick = self.tp = 0
        self.sw = 1
        self.walking = False
        self.xtd = self.ytd = 0.0
        self.vf = self.lf = 0.0
        self.h = None
        self.cs = 0
        self.om = self.dis = self.slip = 0.0
        self.sp = self.sr = 0.0
        self.sn = 0

    def act(self, s):
        try:
            return self._act(*parse(s))
        except (KeyError, TypeError, IndexError, StopIteration, ValueError) as e:
            self.note = "ERR " + repr(e)
            return None

    def _act(self, ok, x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q, dq, c, goal):
        self.n += 1
        if not ok:
            self.reset()
            self.note = "off"
            return [0.0] * 12
        sw = self.sw
        # stance foot flat => tilt is known from the leg; its slow disagreement with the IMU is the IMU's bias
        roll0, pitch0 = roll, pitch
        if self.walking:
            to = 6 * (1 - sw)
            self.cs = self.cs + 1 if c[1 - sw] else 0
            if self.cs > 30 and self.tp > 20 and abs(dq[to + 4]) < 3 and self.vf > 1.2 and self.tick > 1000:
                ep = pitch + q[to + 2] + q[to + 3] + q[to + 4]
                er = roll + q[to + 1] + q[to + 5]
                if abs(ep) < .4 and abs(er) < .3:
                    self.bp += (ep - self.bp) * 0.002
                    self.br += (er - self.br) * 0.002
                    if self.n > 5000:
                        e = self.bp - self.base
                        self.cp += (cl(e - cl(e, .02), .15) - self.cp) * 0.004
                        self.cr += (cl(self.br, .15) - self.cr) * 0.004
        elif self.n > 5000 and self.tick > 90 and c[0] and c[1]:      # stood up again: both feet are flat
            self.sp += pitch + 0.5 * (q[2] + q[3] + q[4] + q[8] + q[9] + q[10])
            self.sr += roll + 0.5 * (q[1] + q[5] + q[7] + q[11])
            self.sn += 1
            if self.sn == 40:
                self.cp, self.cr = cl(self.sp / 40, .2), cl(self.sr / 40, .2)
                self.bp, self.br = self.base + self.cp, self.cr
        pitch -= self.cp
        roll -= self.cr
        # heading reference
        if self.h is None:
            self.h = yaw
        gd = atan2(goal[1] - y, goal[0] - x)
        dist = hypot(goal[1] - y, goal[0] - x)
        if self.walking:
            yh = yaw - self.h
            if self.vf > 0.8:
                self.slip += (cl(atan2(cos(yh) * self.lf + sin(yh) * self.vf, self.vf), 0.6) - self.slip) * 0.006
            e = wrap(gd - self.h - 0.8 * self.slip)
            v = max(self.vf, 0.0)
            need = 2 * v * abs(sin(e if abs(e) < pi / 2 else pi / 2)) / max(dist, 1.0)
            lim = min(P["slew"] if dist > 3.5 else min(0.8, max(P["slew"], 1.3 * need)), 0.15 + 0.5 * v)
            bad = 4 * max(abs(roll) - .04, 0) + 4 * max(abs(pitch) - .06, 0) + 1.5 * max(abs(wrap(yaw - self.h)) - .3, 0) + max(abs(self.lf) - .4, 0)
            self.dis += (min(bad, 2) - self.dis) * (0.02 if bad > self.dis else 0.003)
            lim *= max(0.1, 1 - 1.5 * self.dis)
            # a goal inside the turning circle is first left behind, then approached
            if abs(e) > 1.0 and dist < 3 and v > 0.8 and 2 * v * abs(sin(e if abs(e) < pi / 2 else pi / 2)) * max(dist - 0.8, 0) / dist ** 2 > 1.2 * lim:
                e = 0.0
            lim *= cl(max(self.tick - 500, 0) / 400)
            self.om += (cl(e * 4, lim) - self.om) * 0.01
            self.h = wrap(self.h + self.om / 500)
        ye = wrap(yaw - self.h)
        cy, sy = cos(yaw), sin(yaw)
        fv0 = cy * vx + sy * vy - 0.126 * wy
        lv0 = -sy * vx + cy * vy + 0.126 * wx
        self.vf += (fv0 - self.vf) * 0.0551
        self.lf += (lv0 - self.lf) * 0.0551
        fv, lv = self.vf, self.lf
        self.tick += 1
        u = [0.0] * 12
        if not self.walking:
            qd = (0, 0, -0.26, 0.54, -0.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i]
            for o in (0, 6):
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - 0.1 * wx
                u[o + 4] += 13.9 * pitch + 0.54 * wy + 5 * fv
                u[o + 5] += -0.56 * roll + 0.77 * wx - 0.72 * lv
            if self.tick >= P["start"]:
                self.walking = True
                self.tp = 0
                self.sw = 1
                self.xtd, self.ytd = x, y
        else:
            self.tp += 1
            tp, T = self.tp, P["T"]
            st = 1 - sw
            so, to = 6 * sw, 6 * st
            side = 1 if sw == 0 else -1
            ph = tp / T
            ch, sh = cos(self.h), sin(self.h)
            dx, dy = x - self.xtd, y - self.ytd
            d, dl = ch * dx + sh * dy, -sh * dx + ch * dy
            vt = P["vt"] + P["dvt"] * cl(max(self.tick - 2000, 0) / 1500) * max(0.0, 1 - 2 * self.dis)
            cye, sye = cos(ye), sin(ye)
            fr, lh = cye * fv - sye * lv, cye * lv + sye * fv
            phid = P["phi0"] + 0.1854 * d + 0.1073 * (fr - vt)
            psid = side * 0.0841 + 0.5519 * dl + P["kl"] * lh - P["ff"] * self.om * max(fv, 0)
            phid, psid = cye * phid + sye * psid, cye * psid - sye * phid
            hp, hr = -phid - pitch, psid - roll
            kn = 1.1288 if ph < 0.4478 else 0.3357
            ka = -(pitch + q[so + 2] + q[so + 3])
            kar = -(roll + q[so + 1])
            K, B = 9.1785, 0.3448
            u[so] = K * (0 - q[so]) - B * dq[so]
            u[so + 1] = K * (hr - q[so + 1]) - B * dq[so + 1]
            u[so + 2] = K * (hp - q[so + 2]) - B * dq[so + 2]
            u[so + 3] = K * (kn - q[so + 3]) - B * dq[so + 3]
            u[so + 4] = 3.8163 * (ka - q[so + 4]) - 0.05 * dq[so + 4]
            u[so + 5] = 3.8163 * (kar - q[so + 5]) - 0.05 * dq[so + 5]
            u[to + 2] = 5.5919 * (pitch - P["pt"]) + 0.6602 * wy - 0.3725 * u[so + 2]
            u[to + 1] = 4.2889 * roll + 1.3884 * wx - 0.3725 * u[so + 1]
            u[to] = P["yawk"] * ye + P["yawd"] * wz
            u[to + 3] = 15.4926 * (0.361 - q[to + 3]) - 0.2 * dq[to + 3] - 0.0802 + 15.8279 * (z - 0.864)
            u[to + 4] = 0.8008 * (fv - vt) + 3.9708 * pitch - 0.05 * dq[to + 4]
            u[to + 5] = roll - 0.05 * dq[to + 5]
            if (tp > 0.572 * T and c[sw]) or tp > 1.6 * T:
                self.xtd, self.ytd = x, y
                self.sw = st
                self.tp = 0
        self.note = [round(v, 3) for v in (ok, x, y, z, fv, lv, roll0, pitch0, ye, self.cp, self.cr, self.h, dist, self.dis)]
        return [cl(v) for v in u]
