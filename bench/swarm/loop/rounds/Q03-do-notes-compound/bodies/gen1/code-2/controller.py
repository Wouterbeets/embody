"""Reference walker ported to Python, plus steering, attitude-bias estimation, firmware translation."""
import math
import json
from pathlib import Path

P = dict(T=132.701, phi0=.0672, kphiv=.1073, vd=.8685, kphid=.1854, kn1=1.1288, kn2=.3357, phk=.4478, psi0=.0841,
         klat=.07, p0=-.0265, kp=5.5919, dp=.6602, kr=4.2889, dr=1.3884, knst=.361, swk=9.1785, swd=.3448, kk=15.4926, kd=.2,
         ak=3.8163, ad=.05, t0=150, kyaw=2., mint=.572, kdl=.5519, ff=.3725, dyaw=.2, av=.8008, ap=3.9708, ar=1.,
         filt=.0551, com=.126, kff=-.0802, kz=15.8279, z0=.864,
         turn=.6, bias=1., crab=0., sw=None, sh=0., fast=-.025, kphf=-.02, slow=.09, sk=.54, sp=.265, sht=100, ylim=.9, tstart=500, cycle=None, dead=.03, air=1, dqy=0.)
_f = Path(__file__).resolve().parent / "p.json"
if _f.exists():
    P.update(json.loads(_f.read_text()))

NAMES = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
D = math.pi / 180


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def clip(v, a):
    return a if v > a else -a if v < -a else v


def dz(v, d, a):
    return clip(v - clip(v, d), a)


def flatten(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            flatten(v, path + "." + str(k).lower(), out)
    else:
        out[path] = o


def translate(s):
    """New-firmware telemetry -> the documented layout."""
    if "q" in s and "roll" in s:
        return s
    fw = s.get("fw")
    if fw == "3.1":
        i, o, j = s["imu"], s["odom"], s["joints"]
        g = [v * D for v in i["gyro_dps"]]
        v, p = o["v_mps"], [o["x_m"], o["y_m"], o["z_m"]]
        a = [i["roll_deg"] * D, i["pitch_deg"] * D, i["yaw_deg"] * D]
        q, dq = [j[n]["pos_deg"] * D for n in NAMES], [j[n]["vel_dps"] * D for n in NAMES]
        c, goal = [s["feet"]["left"], s["feet"]["right"]], s["nav"]["waypoint"]
    elif fw == "2.0":
        b, j = s["base"], s["joints"]
        p, v, a, g, q, dq = b["pos"], b["vel"], b["rpy"], b["gyro"], j["pos"], j["vel"]
        c, goal = [s["feet"]["L"], s["feet"]["R"]], s["nav"]["goal"]
    else:
        raise KeyError(fw)
    return dict(t=s["seq"], x=p[0], y=p[1], z=p[2], vx=v[0], vy=v[1], vz=v[2], roll=a[0], pitch=a[1], yaw=a[2],
                wx=g[0], wy=g[1], wz=g[2], q=q, dq=dq, contact=[int(c[0]), int(c[1])], goal=goal, status=s["state"].lower())


class Controller:
    def __init__(self):
        self.note = None
        self.up = 0                      # ticks since standing up
        self.base = [.003, .23]             # clean-time offset of the flat-foot attitude
        self.att = [.003, .23]              # slow average of imu attitude minus flat-foot attitude
        self.gb = [0., 0., 0.]           # gyro bias
        self.fix = None                  # known attitude bias [roll, pitch], from a jump or from standing still
        self.ybias = 0.
        self.jumps = 0
        self.crab = 0.                   # course minus heading
        self.n = 0
        self.hist = []
        self.cyc = 0
        self.reset()

    def reset(self):
        self.up = 0
        self.cum, self.ang, self.lag, self.trig = [], [0., 0., 0.], None, None
        self.sb = [0., 0., 0]
        self.walking = False
        self.vf = self.lf = 0.
        self.tp, self.sw = 0, 1
        self.xtd = self.ytd = 0.
        self.yd = None
        self.b = self.sl = 0.
        self.esc = False

    def act(self, s):
        try:
            s = translate(s)
        except Exception as e:
            self.note = json.dumps(s) + repr(e)
            return None
        if s["status"] != "ok":
            if self.up:
                self.cyc += 1
                old = [h for h in self.hist if h[0] < self.n - 1000]
                self.hist = old[-3:]
                if old:
                    self.att, self.gb = list(old[-1][1]), list(old[-1][2])
                self.crab = 0.
            self.reset()
            self.note = "down"
            return [0.] * 12
        try:
            return self.walk(s)
        except Exception as e:
            self.note = repr(e)
            return None

    def flat(self, q, o):
        """Roll and pitch of the pelvis if the foot of leg o is flat on level ground."""
        y, r, p, a = q[o], q[o + 1], q[o + 2] + q[o + 3] + q[o + 4], q[o + 5]
        ca, sa = math.cos(a), math.sin(a)
        v = (math.sin(p) * ca, -sa, math.cos(p) * ca)
        cr, sr = math.cos(r), math.sin(r)
        v = (v[0], cr * v[1] - sr * v[2], sr * v[1] + cr * v[2])
        cy, sy = math.cos(y), math.sin(y)
        v = (cy * v[0] - sy * v[1], sy * v[0] + cy * v[1], v[2])
        return math.atan2(v[1], v[2]), -math.asin(clip(v[0], 1.))

    def jump(self, s):
        """A step in the attitude that the gyro did not see is a new sensor bias."""
        r, p = s["roll"], s["pitch"]
        g = s["wy"] * math.sin(r) + s["wz"] * math.cos(r)
        cp = max(.3, math.cos(p))
        rate = (s["wx"] + math.tan(clip(p, 1.2)) * g, s["wy"] * math.cos(r) - s["wz"] * math.sin(r), g / cp)
        if self.lag:
            for k in range(3):
                self.ang[k] += (rate[k] + self.lag[k]) * .001
        if self.cum and s["t"] != self.last + 1:
            self.cum, self.trig = [], None          # ticks were lost
        self.lag, self.last = rate, s["t"]
        raw = (r, p, s["yaw"])
        c = []
        for k in range(3):
            v = raw[k] - self.ang[k]
            c.append(self.cum[-1][k] + wrap(v - self.cum[-1][k]) if self.cum else v)
        self.cum.append(c)
        if len(self.cum) < 14 or self.up < 160 or s["t"] < 4750 or self.jumps >= 2:
            return
        self.cum = self.cum[-14:]
        new = [sum(a[k] for a in self.cum[-5:]) / 5 for k in range(3)]
        if self.trig is None:
            old = [sum(a[k] for a in self.cum[:6]) / 6 for k in range(3)]
            if max(abs(new[k] - old[k]) for k in range(3)) > .04:
                self.trig = (self.up, old)
        elif self.up >= self.trig[0] + 8:
            d = [new[k] - self.trig[1][k] for k in range(3)]
            if max(abs(v) for v in d) > .04:
                self.jumps += 1
                f = self.fix or [0., 0.]
                self.fix = [clip(f[0] + d[0], .4), clip(f[1] + d[1], .4)]
                self.ybias = clip(self.ybias + (d[2] if abs(d[2]) > .025 else 0.), .8)
            self.cum, self.trig = [], None

    def stand(self, s):
        """Both feet are flat just after being stood up, so the legs tell the true attitude."""
        if 20 <= self.up <= 130:
            a, b = self.flat(s["q"], 0), self.flat(s["q"], 6)
            self.sb[0] += s["roll"] - (a[0] + b[0]) / 2
            self.sb[1] += s["pitch"] - (a[1] + b[1]) / 2
            self.sb[2] += 1
            if self.sb[2] >= 20:
                m = [self.sb[0] / self.sb[2], self.sb[1] / self.sb[2]]
                self.fix = [clip(v, .4) for v in m] if max(abs(v) for v in m) > .03 else [0., 0.]

    def walk(self, s):
        W = P
        self.up += 1
        self.n += 1
        if W["sw"]:
            for k, (a, b) in W["sw"].items():
                W[k] = a + (b - a) * clip(max(0., (s["t"] / 500. - 4) / 34), 1.)
        if W["cycle"]:
            if self.up == 1:
                W.update(W["cycle"][self.cyc % len(W["cycle"])])
            if self.up > W["cyclen"]:
                self.note = "limp"
                return [0.] * 12
        if self.n % 250 == 0:
            self.hist = self.hist[-8:] + [(self.n, list(self.att), list(self.gb))]
        q, dq, c = s["q"], s["dq"], s["contact"]
        t = s["t"] / 500.
        x, y, z = s["x"], s["y"], s["z"]
        if t > 9.:
            self.stand(s)
        self.jump(s)
        roll, pitch, yaw = s["roll"], s["pitch"], wrap(s["yaw"] - self.ybias)
        wx, wy, wz = s["wx"], s["wy"], s["wz"]
        # slow estimates
        if self.up > 500:
            k = .002
            self.gb[0] += k * (clip(wx, 1.5) - self.gb[0]) * .7
            self.gb[1] += k * (clip(wy, 1.5) - self.gb[1]) * .7
            if t < 9.8:
                self.gb0 = list(self.gb)
        gb0 = getattr(self, "gb0", [0., 0., 0.])
        if W["bias"] and t >= 9.8:
            wx -= dz(self.gb[0] - gb0[0], .02, .6)
            wy -= dz(self.gb[1] - gb0[1], .02, .6)
            if self.fix:
                roll -= self.fix[0]
                pitch -= self.fix[1]
        if W["bias"] and t >= 9.8 and not self.fix:
            roll -= dz(self.att[0] - self.base[0], W['dead'], .3)
            pitch -= dz(self.att[1] - self.base[1], W['dead'], .3)
        cy, sy = math.cos(yaw), math.sin(yaw)
        fv = cy * s["vx"] + sy * s["vy"] - W["com"] * wy
        lv = -sy * s["vx"] + cy * s["vy"] + W["com"] * wx
        self.vf += (fv - self.vf) * W["filt"]
        self.lf += (lv - self.lf) * W["filt"]
        fv, lv = self.vf, self.lf
        u = [0.] * 12
        if self.up > 750 and fv > .6:
            self.crab += .001 * (clip(math.atan2(lv, fv), .8) - self.crab)
        gx, gy = s["goal"][0] - x, s["goal"][1] - y
        want = math.atan2(gy, gx) - W["crab"] * self.crab
        # a waypoint inside the turning circle would be orbited for ever: walk straight on first, then turn round
        dist, be = math.hypot(gx, gy), abs(wrap(want - yaw))
        if self.esc:
            self.esc = dist < 3.4 and be > .6
        else:
            self.esc = dist < 2.4 and be > 1.15 and self.up > 500
        if self.esc:
            want = self.yd if self.yd is not None else yaw
        if self.yd is None:
            self.yd = yaw
        if not self.walking:
            f = clip(max(0., (self.up - W["t0"] + W["sht"]) / W["sht"]), 1.)
            a = W["sh"] * f * f
            qd = (0, -a, -W['sp'], W['sk'], W['sk'] / -2, a) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - .1 * dq[i]
            for o in (0, 6):
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - .1 * wx
                u[o + 4] += 13.9 * pitch + .54 * wy + 5 * (cy * s["vx"] + sy * s["vy"])
                u[o + 5] += -.56 * roll + .77 * wx - .72 * (-sy * s["vx"] + cy * s["vy"])
            if self.up >= W["t0"]:
                self.walking, self.tp, self.sw, self.xtd, self.ytd = True, 0, 1, x, y
        else:
            self.tp += 1
            err = wrap(want - self.yd)
            if self.up > W["tstart"]:
                self.yd = wrap(self.yd + clip(err * .01, W["turn"] / 500 * clip(max(0., (1. - abs(lv)) / .5), 1.)))
            self.yd = wrap(yaw + clip(wrap(self.yd - yaw), .9))
            ye = wrap(yaw - self.yd)
            tp, sw = self.tp, self.sw
            st = 1 - sw
            so, to = 6 * sw, 6 * st
            side = 1 if sw == 0 else -1
            T = W["T"]
            ph = min(tp / T, 1.)
            if .3 < ph < .75 and c[st] and self.up > 400:
                fr, fp = self.flat(q, to)
                self.att[0] += .004 * (clip(s["roll"] - fr, .5) - self.att[0])
                self.att[1] += .004 * (clip(s["pitch"] - fp, .5) - self.att[1])
                if t < 9.8:
                    self.base = list(self.att)
            dx, dy = x - self.xtd, y - self.ytd
            cd, sd = math.cos(self.yd), math.sin(self.yd)
            d, dl = cd * dx + sd * dy, -sd * dx + cd * dy
            vd = W["vd"]
            # speed up while calm, back to the plain gait when disturbed or far off course
            if abs(roll) > .13 or abs(pitch) > .15 or abs(wrap(want - yaw)) > 1.1:
                self.b = max(0., self.b - .01)
            elif abs(wrap(want - yaw)) > .35 or abs(lv) > .5:
                self.b = max(0., self.b - .003)
            elif self.up > 800:
                self.b = min(1., self.b + .001)
            aim = clip(max(0., (be - .45) / .6), 1.) if self.up > 700 and not self.esc else 0.
            if self.up > 500 and not self.esc and dist > .8:
                # curvature needed to pass within 0.6 m of the waypoint, from the actual course
                ce = abs(wrap(want - yaw - clip(math.atan2(lv, max(fv, .3)), .6)))
                kap = 2 * max(0., dist * math.sin(min(ce, 1.57)) - .6) / dist ** 2
                aim = max(aim, clip(max(0., (1.7 - .5 / max(kap, .01)) / .8), 1.))
            self.sl += .004 * (aim - self.sl)
            phid = W["phi0"] + (W["kphid"] + self.b * W["kphf"]) * d + W["kphiv"] * (fv - vd)
            psid = side * W["psi0"] + W["kdl"] * dl + W["klat"] * lv * clip(max(0., (self.up - 400) / 400), 1.)
            hp, hr = -phid - pitch, psid - roll
            kn = W["kn1"] if ph < W["phk"] else W["kn2"]
            ka = -(pitch + q[so + 2] + q[so + 3])
            kar = -(roll + q[so + 1])
            k, b = W["swk"], W["swd"]
            u[so] = k * (0 - q[so]) - b * dq[so]
            u[so + 1] = k * (hr - q[so + 1]) - b * dq[so + 1]
            u[so + 2] = k * (hp - q[so + 2]) - b * dq[so + 2]
            u[so + 3] = k * (kn - q[so + 3]) - b * dq[so + 3]
            u[so + 4] = W["ak"] * (ka - q[so + 4]) - W["ad"] * dq[so + 4]
            u[so + 5] = W["ak"] * (kar - q[so + 5]) - W["ad"] * dq[so + 5]
            u[to] = W["kyaw"] * clip(ye, W["ylim"]) * (c[st] or W["air"]) + W["dyaw"] * wz - W["dqy"] * dq[to]
            u[to + 1] = W["kr"] * roll + W["dr"] * wx - W["ff"] * u[so + 1]
            u[to + 2] = W["kp"] * (pitch - W["p0"] - self.b * W["fast"] - self.sl * W["slow"]) + W["dp"] * wy - W["ff"] * u[so + 2]
            u[to + 3] = W["kk"] * (W["knst"] - q[to + 3]) - W["kd"] * dq[to + 3] + W["kff"] + W["kz"] * (z - W["z0"])
            u[to + 4] = W["av"] * (fv - vd) + W["ap"] * pitch - W["ad"] * dq[to + 4]
            u[to + 5] = W["ar"] * roll - W["ad"] * dq[to + 5]
            if (tp > W["mint"] * T and c[sw]) or tp > 1.6 * T:
                self.xtd, self.ytd, self.sw, self.tp = x, y, st, 0
            self.steps = getattr(self, 'steps', 0) + 1
        if self.n % 50 == 1 or self.note is None or self.note == "down":
            self.note = " ".join("%.3f" % v for v in (fv, lv, wrap(want - yaw), self.crab, self.att[0], self.att[1], self.base[0],
                                                    self.base[1], self.gb[0], self.gb[1], z, roll, pitch, *(self.fix or (9, 9)), self.ybias))
        return [clip(v, 1.) for v in u]
