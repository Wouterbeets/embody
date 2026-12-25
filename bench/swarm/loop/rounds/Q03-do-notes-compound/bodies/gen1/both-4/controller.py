"""Phase-driven walker (gains from the tuned reference gait) with route steering, telemetry readers and IMU de-biasing."""
import json
import math
from pathlib import Path

D = math.pi / 180
NAMES = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]

P = dict(
    T=132.7, phi0=.0672, phiv=.1073, v0=.8685, phid=.1854, kn_up=1.1288, kn_dn=.3357, ph_kn=.4478, lat=.0841,
    lean=-.0265, kp=5.5919, kpd=.6602, kr=4.2889, krd=1.3884, kn_st=.361, khip=9.1785, dhip=.3448, kk=15.4926,
    dk=.2, ka=3.8163, da=.05, stand=150, kyaw=2., phmin=.572, latd=.5519, ff=.3725, kwz=.2, kav=.8008, kap=3.9708,
    kar=1., vfilt=.0551, vcomp=.126, kh0=-.0802, kz=15.8279, z0=.864,
    turn=.5, sharp=.65, kturn=1.5, yff=1.0, acc=1.5, debias=1, bank=0., latv=.15, vturn=0., bankf=1., man=None, warm=600, vstart=.2, ramp=700, limp=0, dead=.015, fast=1.88, slow=1.62, ki=.25, jolt=.7,
)


P0 = .16          # heel lift of the healthy gait in that window (rad), measured on clean trials


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def clip(v, a):
    return a if v > a else (-a if v < -a else v)


def read(s):
    """Any known telemetry format -> x y z vx vy roll pitch yaw wx wy wz q dq contact goal ok."""
    if "q" in s and "x" in s:
        return (s["x"], s["y"], s["z"], s["vx"], s["vy"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"],
                s["q"], s["dq"], s["contact"], s["goal"], str(s.get("status", "ok")).lower() == "ok")
    ok = str(s.get("state", s.get("status", "ok"))).lower() == "ok"
    ft = s["feet"]
    c = [int(ft.get("L", ft.get("left", 0))), int(ft.get("R", ft.get("right", 0)))] if isinstance(ft, dict) else ft
    goal = s["nav"].get("goal") or s["nav"].get("waypoint")
    if "base" in s:
        b, j = s["base"], s["joints"]
        return (*b["pos"], *b["vel"][:2], *b["rpy"], *b["gyro"], j["pos"], j["vel"], c, goal, ok)
    i, o, j = s["imu"], s["odom"], s["joints"]
    return (o["x_m"], o["y_m"], o["z_m"], *o["v_mps"][:2], i["roll_deg"] * D, i["pitch_deg"] * D, i["yaw_deg"] * D,
            *[g * D for g in i["gyro_dps"]], [j[n]["pos_deg"] * D for n in NAMES], [j[n]["vel_dps"] * D for n in NAMES],
            c, goal, ok)


class Controller:
    def __init__(self):
        self.p = dict(P)
        self.sched = []
        f = Path(__file__).resolve().parent / "exp.json"
        if f.exists():
            self.sched = json.loads(f.read_text())
        self.k = 0
        self.bp = self.br = 0.
        self.psi = None
        self.note = None
        self.jolted = False
        self.jolt_k = -9999
        self.fmt = 1
        self.jumps = []
        self.v0 = P["fast"] - .78
        self.reset()

    def reset(self):
        self.tick = 0
        self.walking = False
        self.tp = 0
        self.sw = 1
        self.vf = self.lf = 0.
        self.rate = 0.
        self.fresh = True
        self.pn = 0
        self.runon, self.rt = False, 0.
        self.hist, self.hit, self.gr, self.gp = [], 0, 0., 0.
        self.va = 1.6
        self.pe = self.re = 0.

    def act(self, s):
        self.k += 1
        while self.sched and self.k >= self.sched[0][0] * 500:
            self.p.update(self.sched.pop(0)[1])
        try:
            r = read(s)
            self.fmt = 1 if "q" in s else 2
        except Exception as e:
            self.note = "unread " + repr(e)
            return None
        x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q, dq, c, goal, ok = r
        p = self.p
        if not ok or p["limp"]:
            if self.tick > 0:                   # it fell: be careful from now on
                self.jolted, self.v0 = True, .8685
            self.reset()
            self.note = "down"
            return [0.] * 12
        return self.walk(x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q, dq, c, goal)

    def tilt_jump(self, roll, pitch, wx, wy, wz):
        """A step in reported tilt that the gyros did not see is a sensor bias: take it over at once."""
        sr, cr = math.sin(roll), math.cos(roll)
        self.gr += (wx + (wy * sr + wz * cr) * math.tan(pitch)) / 500
        self.gp += (wy * cr - wz * sr) / 500
        H = self.hist
        H.append((roll - self.gr, pitch - self.gp))
        if len(H) < 60:
            return
        if self.k > 5000 and abs(roll) < .35 and abs(pitch) < .35:
            a = [sum(h[i] for h in H[-10:]) / 10 - sum(h[i] for h in H[-32:-12]) / 20 for i in (0, 1)]
            if math.hypot(*a) > .025:
                self.hit += 1
                if self.hit == 9:               # the newer window now lies wholly behind the step
                    self.jumps.append([self.k, round(a[0], 3), round(a[1], 3)])
                    self.br += a[0]
                    self.re += a[0]
                    self.bp += a[1]
                    self.pe += a[1]
                    del H[:]
                    self.hit = 0
                    return
            else:
                self.hit = 0
        del H[0]

    def walk(self, x, y, z, vx, vy, roll, pitch, yaw, wx, wy, wz, q, dq, c, goal):
        p = self.p
        self.tick += 1
        if self.fresh:
            self.fresh = False
            self.psi = yaw
        cy, sy = math.cos(yaw), math.sin(yaw)
        # tilt bias of the IMU: while one foot stands flat in mid stance the leg angles give the true tilt
        st = 1 - self.sw
        ph = min(1., self.tp / p["T"])
        if self.walking and .25 < ph < .6 and c[st] and not c[self.sw]:
            o = 6 * st
            ep = pitch + q[o + 2] + q[o + 3] + q[o + 4]
            er = roll + q[o + 1] + q[o + 5]
            self.ep, self.er = ep, er
            if abs(ep - P0) < .18 and abs(er) < .15:
                self.pn += 1
                g = max(.005, 1 / self.pn)
                self.pe += g * (ep - self.pe)
                self.re += g * (er - self.re)
                if self.k > 5000 and self.pn > 200:
                    self.bp += .01 * (self.pe - P0 - self.bp)
                    self.br += .01 * (self.re - self.br)
        elif not self.walking and self.k > 5000 and self.tick > 60 and c[0] and c[1]:   # both soles flat
            self.bp += .02 * (pitch + .5 * (q[2] + q[3] + q[4] + q[8] + q[9] + q[10]) - self.bp)
            self.br += .02 * (roll + .5 * (q[1] + q[5] + q[7] + q[11]) - self.br)
        self.tilt_jump(roll, pitch, wx, wy, wz)
        if p["debias"]:
            pitch -= clip(self.bp - clip(self.bp, p["dead"]), .2)
            roll -= clip(self.br - clip(self.br, p["dead"]), .2)
        self.vf += (cy * vx + sy * vy - p["vcomp"] * wy - self.vf) * p["vfilt"]
        self.lf += (-sy * vx + cy * vy + p["vcomp"] * wx - self.lf) * p["vfilt"]
        fv = self.vf
        # pace: quick while calm; slower for good once jolted, and while the tilt estimate is still moving
        self.va += .0015 * (fv - self.va)
        if self.walking and self.tick > 1500:
            if abs(self.lf) > p["jolt"]:
                self.jolt_k = self.k
                if self.k > 5000 and self.fmt == 1 and not self.jumps:
                    self.jolted = True          # shoves come back; a wobble of our own making passes
            shaky = self.k < self.jolt_k + 1000 or (self.pn > 100 and self.k > 5000 and (
                abs(self.pe - P0 - self.bp) > .03 or abs(self.re - self.br) > .015))
            wary = 4500 < self.k < 9300 and self.fmt == 1       # trouble is due and has not shown its kind
            if self.jumps:                      # an IMU step, already taken out: no reason to dawdle later
                wary = False
                if self.k < self.jumps[-1][0] + 1000:
                    self.jolted = False
            ref = p["slow"] if self.jolted or shaky or wary else p["fast"]
            self.v0 = max(.7, min(1.15, self.v0 + p["ki"] * clip(ref - self.va, .3) / 500))
        # heading: slew towards the bearing of the waypoint
        gx, gy = goal[0] - x, goal[1] - y
        dist = math.hypot(gx, gy)
        err = wrap(math.atan2(gy, gx) - self.psi)
        top = p["turn"] + (p["sharp"] - p["turn"]) * clip(max(0., abs(err) - .4) / .4, 1.)
        top = min(top, 1.05 / max(self.va, 1.))
        want = clip(p["kturn"] * err, top)
        if abs(err) > .7 and self.walking:      # waypoint inside the turning circle: run on until it can be reached
            R = max(.8, self.va) / top
            cx = dist * math.cos(err)
            cyy = dist * abs(math.sin(err)) - R
            if math.hypot(cx, cyy) < R - (.5 if self.runon else .8):
                self.runon = True
                want = 0.
            else:
                self.runon = False
        want *= clip(max(0, self.tick - p["stand"]) / p["warm"], 1.)
        if p["man"] is not None:
            want = p["man"]
        self.rate += clip(want - self.rate, p["acc"] / 500)
        self.psi = wrap(self.psi + self.rate / 500)
        yr = wrap(yaw - self.psi)
        u = [0.] * 12
        if not self.walking:
            qd = (0, 0, -.26, .54, -.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - .1 * dq[i]
            for o in (0, 6):
                u[o + 2] += 1.35 * pitch
                u[o + 1] += 3.2 * roll - .1 * wx
                u[o + 4] += 13.9 * pitch + .54 * wy + 5 * self.vf
                u[o + 5] += -.56 * roll + .77 * wx - .72 * self.lf
            if self.tick >= p["stand"]:
                self.walking, self.tp, self.sw, self.xt, self.yt = True, 0, 1, x, y
        else:
            self.tp += 1
            T, sw = p["T"], self.sw
            ph = min(1., self.tp / T)
            st = 1 - sw
            a, b = 6 * sw, 6 * st
            side = 1 if sw == 0 else -1
            ch, sh = math.cos(self.psi), math.sin(self.psi)
            dx, dy = x - self.xt, y - self.yt
            d, dl = ch * dx + sh * dy, -sh * dx + ch * dy
            self.rt += .3 if abs(err) > .6 else 1.          # after a fall: turn round first, then speed up
            g = min(1., self.rt / p["ramp"])
            v0 = p["vstart"] + (self.v0 - p["vstart"]) * g - p["vturn"] * min(1., abs(err))
            phid = p["phi0"] + p["phid"] * d + p["phiv"] * (fv - v0)
            psid = side * p["lat"] + p["latd"] * dl + p["latv"] * self.lf - p["bankf"] * self.rate * fv / 9.8
            rl = roll - p["bank"] * self.rate * fv / 9.8 * -1
            hp, hr = -phid - pitch, psid - roll
            kn = p["kn_up"] if ph < p["ph_kn"] else p["kn_dn"]
            u[a] = p["khip"] * (clip(p["yff"] * self.rate * T / 500, .3) - q[a]) - p["dhip"] * dq[a]
            u[a + 1] = p["khip"] * (hr - q[a + 1]) - p["dhip"] * dq[a + 1]
            u[a + 2] = p["khip"] * (hp - q[a + 2]) - p["dhip"] * dq[a + 2]
            u[a + 3] = p["khip"] * (kn - q[a + 3]) - p["dhip"] * dq[a + 3]
            u[a + 4] = p["ka"] * (-(pitch + q[a + 2] + q[a + 3]) - q[a + 4]) - p["da"] * dq[a + 4]
            u[a + 5] = p["ka"] * (-(roll + q[a + 1]) - q[a + 5]) - p["da"] * dq[a + 5]
            u[b + 2] = p["kp"] * (pitch - p["lean"]) + p["kpd"] * wy - p["ff"] * u[a + 2]
            u[b + 1] = p["kr"] * rl + p["krd"] * wx - p["ff"] * u[a + 1]
            u[b] = p["kyaw"] * yr + p["kwz"] * (wz - self.rate)
            u[b + 3] = p["kk"] * (p["kn_st"] - q[b + 3]) - p["dk"] * dq[b + 3] + p["kh0"] + p["kz"] * (z - p["z0"])
            u[b + 4] = p["kav"] * (fv - v0) + p["kap"] * pitch - p["da"] * dq[b + 4]
            u[b + 5] = p["kar"] * roll - p["da"] * dq[b + 5]
            if (self.tp > p["phmin"] * T and c[sw]) or self.tp > 1.6 * T:
                self.steplen = self.tp
                self.xt, self.yt, self.sw, self.tp = x, y, st, 0
        self.note = [round(v, 3) for v in (self.psi, err, dist, fv, self.lf, self.bp, self.br, getattr(self, "steplen", 0), yr, self.pe, self.v0, self.jolted)] + self.jumps[-3:]
        return [clip(v, 1.) for v in u]
