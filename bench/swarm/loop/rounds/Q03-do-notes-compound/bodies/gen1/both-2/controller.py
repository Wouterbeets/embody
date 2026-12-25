"""Heading-frame SIMBICON walker with telemetry adapter and foot-flat attitude check."""
import json
import math
from pathlib import Path

P = dict(T=132.701, c0=0.0672, cv=0.1073, v0=0.8685, cd=0.1854, kn1=1.1288, kn2=0.3357, sw=0.4478, ps=0.0841, plv=0.0,
         p0=-0.0265, hp=5.5919, hd=0.6602, rp=4.2889, rd=1.3884, kst=0.361, wp=9.1785, wd=0.3448, sp=15.4926, sd=0.2,
         ap=3.8163, ad=0.05, t0=150, yp=2.0, tmin=0.572, pdl=0.5519, yd=0.2, ff=0.3725, av=0.8008, app=3.9708, ar=1.0,
         vlp=0.0551, wyc=0.126, kff=-0.0802, kz=15.8279, z0=0.864,
         turn=0.8, tk=2.5, lead=0.7, plh=0.08, ramp=900.0, R=2.2, miss=0.75, dcal=-0.03, vt=1.76, ki=0.35, dmax=0.4, dt0=1800, dist=0.12, drop=1.0, rb=1.0, pb=1.0, pb0=0.014, pw=0.006, vturn=0.2)
f = Path(__file__).resolve().parent / "params.json"
if f.exists():
    P.update(json.loads(f.read_text()))


def cl(v, a):
    return a if v > a else (-a if v < -a else v)


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


JN = [a + "_" + b for a in "lr" for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
D = math.pi / 180


def adapt(s):
    if "q" in s and "x" in s:
        return s
    if "odom" in s and "x_m" in s["odom"]:
        i, o, j = s["imu"], s["odom"], s["joints"]
        r = dict(x=o["x_m"], y=o["y_m"], z=o["z_m"], roll=i["roll_deg"] * D, pitch=i["pitch_deg"] * D, yaw=i["yaw_deg"] * D)
        r["vx"], r["vy"], r["vz"] = o["v_mps"]
        r["wx"], r["wy"], r["wz"] = (v * D for v in i["gyro_dps"])
        r["q"] = [j[n]["pos_deg"] * D for n in JN]
        r["dq"] = [j[n]["vel_dps"] * D for n in JN]
        r["contact"] = [int(s["feet"]["left"]), int(s["feet"]["right"])]
        r["goal"] = s["nav"]["waypoint"]
        r["status"] = str(s["state"]).lower()
        return r
    if "base" in s:
        b, j = s["base"], s["joints"]
        r = dict(zip(("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz"),
                     list(b["pos"]) + list(b["vel"]) + list(b["rpy"]) + list(b["gyro"])))
        r["q"], r["dq"] = j["pos"], j["vel"]
        r["contact"] = [int(s["feet"]["L"]), int(s["feet"]["R"])]
        r["goal"] = s["nav"]["goal"]
        r["status"] = str(s["state"]).lower()
        return r
    raise KeyError("format")


class Controller:
    def __init__(self):
        self.note = None
        self.seen = None
        self.n = 0
        self.jumps = 0
        self.pushed = 0
        self.bp = self.br = self.pp = 0.0
        self.A, self.B = 0.014 * 2.0, 2.0
        self.reset()

    def reset(self):
        self.tick = 0
        self.sp0 = self.sr0 = 0.0
        self.walking = False
        self.g = dict(P)
        self.a = self.hr = 0.0
        self.h = None
        self.wvx = self.wvy = 0.0
        self.vf = self.lf = 0.0
        self.sw, self.tp = 1, 0
        self.xtd = self.ytd = 0.0

    def act(self, s):
        self.n += 1
        k = str(sorted(s.keys()))
        if k != self.seen:
            self.seen = k
            self.raw = self.n
        try:
            return self.step(adapt(s))
        except (KeyError, TypeError, IndexError):
            self.note = "RAW " + json.dumps(s, default=str)
            return [0.0] * 12

    def pitch_bias(self, s, o, p, wy, k):
        """The stance toe stands still, so the legs tell the pelvis velocity; its angle to the reported one is the pitch error."""
        q, dq = s["q"], s["dq"]
        a1 = p + q[o + 2]
        a2 = a1 + q[o + 3]
        a3 = a2 + q[o + 4]
        w1 = wy + dq[o + 2]
        w2 = w1 + dq[o + 3]
        w3 = w2 + dq[o + 4]
        X = Z = 0.0
        for px, pz, a, w in ((0.0, -0.06, p, wy), (0.0, -0.4, a1, w1), (0.0, -0.4, a2, w2), (0.15, -0.06, a3, w3)):
            c, n = math.cos(a), math.sin(a)
            X += w * (pz * c - px * n)
            Z -= w * (px * c + pz * n)
        X, Z = -X, -Z
        y = s["yaw"]
        mx = math.cos(y) * s["vx"] + math.sin(y) * s["vy"]
        mz = s["vz"]
        if mx < 0.8 or abs(X - mx) > 0.8:
            return
        self.A += (X * mz - Z * mx - self.A) * k
        self.B += (X * mx + Z * mz - self.B) * k
        self.pp += (cl(math.atan2(self.A, self.B) - P["pb0"], 0.25) - self.pp) * 0.008

    def step(self, s):
        if s["status"] != "ok":
            self.reset()
            self.note = "off"
            return [0.0] * 12
        g = self.g
        x, y, z = s["x"], s["y"], s["z"]
        roll, pitch, yaw = s["roll"], s["pitch"], s["yaw"]
        wx, wy, wz = s["wx"], s["wy"], s["wz"]
        q, dq, c = s["q"], s["dq"], s["contact"]
        self.tick += 1
        if self.h is None:
            self.h = yaw
        # a sudden jump of the attitude that the gyro did not feel is a sensor fault: take it into the bias at once
        rp = math.cos(roll) * wy - math.sin(roll) * wz
        rr = wx + math.tan(cl(pitch, 1.0)) * (math.sin(roll) * wy + math.cos(roll) * wz)
        if self.tick == 1:
            self.gp, self.gr, self.jp, self.jr, self.jc = pitch, roll, 0.0, 0.0, 0
        self.gp += rp * 0.002
        self.gr += rr * 0.002
        self.jp += (pitch - self.gp - self.jp) * 0.1
        self.jr += (roll - self.gr - self.jr) * 0.1
        jump = None
        if self.jc == 0:
            self.gp += (pitch - self.gp) * 0.004
            self.gr += (roll - self.gr) * 0.004
            if self.tick > 100 and max(abs(self.jp), abs(self.jr)) > 0.03 and abs(pitch) < 0.4 and abs(roll) < 0.4:
                self.jc = 40
                self.jumps += 1
        else:
            self.jc -= 1
            if self.jc == 0:
                self.pp += self.jp
                self.br += self.jr
                self.A = math.tan(self.pp + g["pb0"]) * self.B
                self.gp, self.gr, self.jp, self.jr = pitch, roll, 0.0, 0.0
            else:
                jump = (self.gp, self.gr)
        # attitude bias from flat stance foot
        fp = fr = 0.0
        if jump is None and self.walking and 0.35 * g["T"] < self.tp and c[1 - self.sw] and not c[self.sw]:
            o = 6 * (1 - self.sw)
            fp = pitch + q[o + 2] + q[o + 3] + q[o + 4]
            fr = roll + q[o + 1] + q[o + 5]
            if abs(fp) < 0.5 and abs(fr) < 0.3 and abs(roll) < 0.2 and self.jumps:
                self.bp += (fp - self.bp) * 0.002
                self.br += (fr - self.br) * 0.004
            if self.jumps and self.tp > 20 and z > 0.78 and abs(pitch) < 0.3:
                self.pitch_bias(s, o, pitch, wy, g["pw"])
        if self.tick <= 12:             # just stood up: the body is upright, so the reading is the bias
            self.sp0 += pitch / 12
            self.sr0 += roll / 12
            if self.tick == 12 and self.n > 5000 and abs(self.sp0) < 0.3 and abs(self.sr0) < 0.3:
                self.br = self.sr0
                self.pp = self.sp0
                self.A, self.B = math.tan(self.sp0 + g["pb0"]) * 2.0, 2.0
        if jump:
            pitch, roll = jump
        roll -= g["rb"] * self.br
        pitch -= g["pb"] * self.pp
        # cruise speed: slow integrator on the speed reference, let go quickly after a disturbance
        if self.walking and self.tick > g["dt0"]:
            if abs(pitch) > g["dist"] or abs(roll) > g["dist"]:
                self.a -= g["drop"] * 0.002
            else:
                self.a += cl(g["ki"] * (g["vt"] - g["vturn"] * min(1.0, abs(self.hr) / 0.8) - math.hypot(self.wvx, self.wvy)), 0.1) * 0.002
            if self.jc == 0 and max(abs(pitch), abs(roll)) > g["dist"]:
                self.pushed += 1
            if self.tp > 135 or z < 0.855:      # a long hop or a sagging leg: something is wrong, slow down for good
                self.pushed += 16
            if self.n < 4900:                   # the first 10 s are always clean
                self.pushed = 0
            self.a = max(-0.1, min(g["dcal"] if self.pushed > 15 else g["dmax"], self.a))
            g["v0"] = P["v0"] + self.a
        # heading
        gx, gy = s["goal"][0] - x, s["goal"][1] - y
        want = math.atan2(gy, gx)
        e = wrap(want - self.h)
        if self.walking:
            self.wvx += (s["vx"] - self.wvx) * 0.006
            self.wvy += (s["vy"] - self.wvy) * 0.006
            sp = math.hypot(self.wvx, self.wvy)
            ce = wrap(want - math.atan2(self.wvy, self.wvx)) if sp > 0.5 else 0.0
            # do not swap sides when the goal is behind
            self.hr = cl(g["tk"] * (e + g["lead"] * cl(ce, 1.2)), g["turn"] * cl((self.tick - g["t0"]) / (g["ramp"] if self.n < 5000 else 1500.0), 1.0) ** (1.5 if self.n < 5000 else 2.0))
            # a goal inside the turning circle would be orbited for ever: walk on until it can be reached
            if sp > 0.5 and abs(ce) > 0.5:
                k = math.copysign(g["R"], ce) / sp
                if math.hypot(gx + k * self.wvy, gy - k * self.wvx) < g["R"] - g["miss"]:
                    self.hr = 0.0
            if abs(pitch) > 0.15 or abs(roll) > 0.15:
                self.hr *= 0.3
            self.h += self.hr * 0.002
        yaw = wrap(yaw - self.h)
        cy, sy = math.cos(yaw + self.h), math.sin(yaw + self.h)
        fv0 = cy * s["vx"] + sy * s["vy"]
        lv0 = -sy * s["vx"] + cy * s["vy"]
        fv = fv0 - g["wyc"] * wy
        lv = lv0 + g["wyc"] * wx
        self.vf += (fv - self.vf) * g["vlp"]
        self.lf += (lv - self.lf) * g["vlp"]
        fv, lv = self.vf, self.lf
        u = [0.0] * 12
        if not self.walking:
            qd = (0, 0, -0.26, 0.54, -0.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i]
            for o in (0, 6):
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - 0.1 * wx
                u[o + 4] += 13.9 * pitch + 0.54 * wy + 5 * fv0
                u[o + 5] += -0.56 * roll + 0.77 * wx - 0.72 * lv0
            if self.tick >= g["t0"]:
                self.walking = True
                self.tp, self.sw = 0, 1
                self.xtd, self.ytd = x, y
        else:
            self.tp += 1
            sw = self.sw
            st = 1 - sw
            so, to = 6 * sw, 6 * st
            side = 1 if sw == 0 else -1
            T = g["T"]
            ph = min(1.0, self.tp / T)
            ch, sh = math.cos(self.h), math.sin(self.h)
            dx, dy = x - self.xtd, y - self.ytd
            d, dl = ch * dx + sh * dy, -sh * dx + ch * dy
            phid = g["c0"] + g["cd"] * d + g["cv"] * (fv - g["v0"])
            psid = side * g["ps"] + g["pdl"] * dl + g["plv"] * lv + g["plh"] * (-sh * self.wvx + ch * self.wvy)
            hp, hr = -phid - pitch, psid - roll
            kn = g["kn1"] if ph < g["sw"] else g["kn2"]
            ka = -(pitch + q[so + 2] + q[so + 3])
            kar = -(roll + q[so + 1])
            wp, wd = g["wp"], g["wd"]
            u[so] = -wp * q[so] - wd * dq[so]
            u[so + 1] = wp * (hr - q[so + 1]) - wd * dq[so + 1]
            u[so + 2] = wp * (hp - q[so + 2]) - wd * dq[so + 2]
            u[so + 3] = wp * (kn - q[so + 3]) - wd * dq[so + 3]
            u[so + 4] = g["ap"] * (ka - q[so + 4]) - g["ad"] * dq[so + 4]
            u[so + 5] = g["ap"] * (kar - q[so + 5]) - g["ad"] * dq[so + 5]
            u[to + 2] = g["hp"] * (pitch - g["p0"]) + g["hd"] * wy - g["ff"] * u[so + 2]
            u[to + 1] = g["rp"] * roll + g["rd"] * wx - g["ff"] * u[so + 1]
            u[to] = g["yp"] * yaw + g["yd"] * wz
            u[to + 3] = g["sp"] * (g["kst"] - q[to + 3]) - g["sd"] * dq[to + 3] + g["kff"] + g["kz"] * (z - g["z0"])
            u[to + 4] = g["av"] * (fv - g["v0"]) + g["app"] * pitch - g["ad"] * dq[to + 4]
            u[to + 5] = g["ar"] * roll - g["ad"] * dq[to + 5]
            if (self.tp > g["tmin"] * T and c[sw]) or self.tp > 1.6 * T:
                self.xtd, self.ytd = x, y
                self.sw = st
                self.tp = 0
        self.note = [round(v, 3) for v in (self.h, e, fv, lv, self.bp, self.br, self.tp, self.sw, self.a, self.pp, self.jumps, self.pushed)]
        return [cl(v, 1.0) for v in u]
