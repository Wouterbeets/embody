import ctypes, json, math, os, subprocess, tempfile
import numpy as np
from math import sin, cos, exp, sqrt, atan2, pi, hypot

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 0.002
NAMES = [a + b for a in ("r_", "l_") for b in ("ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw")]
P = dict(
    T=0.27, W=0.14, PASS=0.16, TM=0.57, H=0.865, V=1.6, TZ=1.12, TX=1.12, AY=0.0, KV=0.0, STR=0.0, ACC=1.15, KCOP=2.0, XF=0.105, XB=0.024, YC=0.04, FC=-0.025,
    BUMP=0.075, VW=1.45, KP=500., KD=40., KPZ=600., KDZ=45., TD=0.005, MASS=41.6, CX=0.0, CZ=0.20,
    WTR=20., WYAW=1., KPY=80., KDY=14., WZ=100., WCOP=40., SWMAX=300., WSXY=1.0, WLAT=5.0, WROT=0.8, WTAU=0.3, MUZ=0.05, MUX=0.48, MUY=0.34,
    TURN=0.9, PACE=1)


def build():
    src = os.path.join(HERE, "wbc.c")
    last = None
    for d in (HERE, tempfile.gettempdir()):
        out = os.path.join(d, "wbc_%d_%d.so" % (os.getpid(), int.from_bytes(os.urandom(4), "big")))
        try:
            subprocess.run(["cc", "-O2", "-w", "-shared", "-fPIC", "-o", out, src, "-lm"], check=True)
            lib = ctypes.CDLL(out)
            try:
                os.remove(out)
            except OSError:
                pass
            return lib
        except Exception as e:
            last = e
    raise last


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def clip(x, a, b):
    return a if x < a else b if x > b else x


def flat(m, pre=""):
    o = {}
    for k, v in m.items():
        if isinstance(v, dict):
            o.update(flat(v, pre + k + "."))
        else:
            o[pre + k] = v
    return o


class Controller:
    def __init__(self):
        self.p = P
        self.lib = build()
        A = lambda n: np.zeros(n)
        self.s, self.o, self.inn, self.cmd, self.qdd, self.dbg = A(36), A(34), A(40), A(12), A(18), A(9)
        ptr = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_double))
        self.ps, self.po, self.pi, self.pc, self.pq, self.pd = map(ptr, (self.s, self.o, self.inn, self.cmd, self.qdd, self.dbg))
        self.mass_add = 0.0
        self.setpar()
        self.kf = [1.0, 1.0]
        self.offr = self.offp = 0.0
        self.tilt = None
        self.win = []
        self.jump = 0
        self.fwdoff = 0.0
        self.note = ""
        self.ev = []
        self.raw = None
        self.n = 0
        self.last = [0.0] * 12
        self.goal = None
        self.prog = 0.0
        self.gd = None
        self.down = False
        self.falls = 0
        self.push = None
        self.V = 0.0
        self.launch()

    def setpar(self):
        p = self.p
        k = 1 + self.mass_add / p["MASS"]
        a = np.array([p["MASS"] + self.mass_add, p["CX"], 0, p["CZ"], 1.5 * k, 1.35 * k, .47 * k])
        self.lib.setpar(a.ctypes.data_as(ctypes.POINTER(ctypes.c_double)))

    def launch(self):
        self.mode = "stand"
        self.tm = 0.0
        self.V = 0.0
        self.r = 0.0
        self.yref = None
        self.qdd[:] = 0
        self.acchist = []
        self.dist = 0.0
        self.win = []
        self.tilt = None
        self.jump = 0
        self.disturb = 0.0

    # ---------- message
    def parse(self, m):
        if "q" in m and "roll" in m and "vx" in m:
            return ([m["x"], m["y"], m["z"]], [m["roll"], m["pitch"], m["yaw"]], [m["vx"], m["vy"], m["vz"]], [m["wx"], m["wy"], m["wz"]],
                    list(m["q"]), list(m["dq"]), [int(c) for c in m["contact"]], list(m["goal"]), str(m.get("status", "ok")).lower())
        if self.raw is None:
            self.raw = json.dumps(m, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x))
        d = math.pi / 180
        if "base" in m:
            b = m["base"]
            return (list(b["pos"]), list(b["rpy"]), list(b["vel"]), list(b["gyro"]), list(m["joints"]["pos"]), list(m["joints"]["vel"]),
                    [int(m["feet"]["L"]), int(m["feet"]["R"])], list(m["nav"]["goal"]), str(m.get("state", "ok")).lower())
        i, o, j = m["imu"], m["odom"], m["joints"]
        return ([o["x_m"], o["y_m"], o["z_m"]], [i["roll_deg"] * d, i["pitch_deg"] * d, i["yaw_deg"] * d], list(o["v_mps"]), [g * d for g in i["gyro_dps"]],
                [j[n]["pos_deg"] * d for n in NAMES], [j[n]["vel_dps"] * d for n in NAMES],
                [int(m["feet"]["left"]), int(m["feet"]["right"])], list(m["nav"]["waypoint"]), str(m.get("state", "ok")).lower())

    # ---------- tilt
    def imu(self, rpy, w):
        r, p = rpy[0] - self.offr, rpy[1] - self.offp
        sr, cr, cp, tp = sin(r), cos(r), cos(p), math.tan(p)
        dr = w[0] + (sr * w[1] + cr * w[2]) * tp
        dp = cr * w[1] - sr * w[2]
        if self.tilt is None:
            self.tilt = [r, p]
        else:
            self.tilt[0] += dr * DT
            self.tilt[1] += dp * DT
        self.win.append((r - self.tilt[0], p - self.tilt[1]))
        if len(self.win) > 24:
            self.win.pop(0)
            a = [sum(x[i] for x in self.win[-8:]) / 8 - sum(x[i] for x in self.win[:8]) / 8 for i in (0, 1)]
            if max(abs(a[0]), abs(a[1])) > 0.02:
                self.jump += 1
                if self.jump >= 9:
                    self.offr += a[0]
                    self.offp += a[1]
                    self.ev.append("imu %.3f %.3f @%.2f" % (a[0], a[1], self.n * DT))
                    r -= a[0]
                    p -= a[1]
                    self.win = []
                    self.tilt = None
                    self.jump = 0
            else:
                self.jump = 0
        return r, p, dr, dp

    # ---------- main
    def act(self, m):
        self.n += 1
        try:
            return self._act(m)
        except Exception as e:
            self.ev.append("EXC " + repr(e)[:200])
            self.note = " | ".join(self.ev[-3:]) + (" RAW " + self.raw if self.raw else "")
            return [float(c) for c in self.last]

    def b0(self, side, V, T, w, r):
        """capture point start relative to the pivot (heading frame); side=+1 when the other leg is to the left"""
        E = exp(w * T)
        c, s = cos(r * T), sin(r * T)
        det = (E - c) ** 2 + s * s
        S = V * T
        return ((E - c) * S / det, s * S / det + side * self.p["W"] / (E + 1))

    def _act(self, m):
        p = self.p
        pos, rpy, v, wb, q, dq, con, goal, status = self.parse(m)
        if status != "ok":
            if not self.down:
                self.falls += 1
                self.ev.append("FALL@%.2f" % (self.n * DT))
            self.down = True
            self.gd = None
            self.note = " | ".join(self.ev[-4:])
            self.last = [0.0] * 12
            return self.last
        if self.down:
            self.down = False
            self.launch()
        r, pt, dr, dp = self.imu(rpy, wb)
        td = p["TD"]
        s = self.s
        dy = (sin(r) * wb[1] + cos(r) * wb[2]) / max(.3, cos(pt))
        s[0:3] = pos
        s[3], s[4], s[5] = r + dr * td, pt + dp * td, rpy[2] + dy * td
        s[6:9] = v
        s[9:12] = wb
        s[12:24] = q
        s[24:36] = dq
        s[0:3] += s[6:9] * td
        s[12:24] += s[24:36] * td
        s[6:9] += self.qdd[0:3] * td
        s[24:36] += self.qdd[6:18] * td
        self.lib.kin(self.ps, self.po)
        o = self.o.tolist()
        self.nav(pos, rpy[2], goal)
        out = self.walk(o, s.tolist(), con, rpy[2], v)
        self.last = out
        return out

    def nav(self, pos, yaw, goal):
        d = hypot(goal[0] - pos[0], goal[1] - pos[1])
        if self.goal is not None and (abs(goal[0] - self.goal[0]) + abs(goal[1] - self.goal[1])) > 0.3:
            self.gd = None
        self.goal = goal
        if self.gd is not None:
            self.prog += self.gd - d
        self.gd = d
        self.bear = wrap(atan2(goal[1] - pos[1], goal[0] - pos[0]) - yaw)
        self.gdist = d
        self.bearw = atan2(goal[1] - pos[1], goal[0] - pos[0])

    def speed(self):
        p = self.p
        be = abs(self.bear)
        V = p["V"] * clip(1.15 - 0.6 * be, 0.45, 1)
        if be > 0.6:
            # turning circle through within .75 m of the goal
            R = max(0.3, (self.gdist) / (2 * max(.2, sin(min(be, pi / 2)))))
            V = min(V, max(0.5, R * p["TURN"] * 1.1))
        t = self.n * DT
        if p["PACE"] and t > 10 and t < 39.5:
            V = min(V, max(1.4, (81.5 - self.prog) / (40 - t) / 0.93))
        if min(self.kf) < .75:
            V = min(V, p["VW"])
        elif self.push is not None:
            # pushes come 8 s apart: meet the next one at a slower walk
            u = (t - self.push) % 8.0
            if t - self.push > 4 and (u > 6.6 or u < .5) and t - self.push < 17.5:
                V = min(V, 1.25)
        return V

    def walk(self, o, s, con, yaw, vraw):
        p = self.p
        self.tm += DT
        com, vcom, Lc, mt = o[0:3], o[3:6], o[6:9], o[9]
        F = [o[10:22], o[22:34]]  # right, left: pos vel ang rpy
        self.dyn = (mt, com[2], com, vcom, Lc)
        if self.yref is None:
            self.yref = yaw
        h = com[2]
        w = sqrt(9.81 / clip(h, .6, 1.0))
        inn = self.inn
        self.yref += self.r * DT
        ye = wrap(yaw - self.yref)
        if abs(ye) > .3:
            self.yref += (ye - math.copysign(.3, ye)) * .05
        self.disturb = max(0, self.disturb - DT)
        zref = p["H"]
        sw = [0.0] * 7
        if self.mode == "stand":
            t = self.tm
            k = clip((t - .1) / .5, 0, 1)
            k = k * k * (3 - 2 * k)
            zref = .945 + (p["H"] - .945) * k
            if t < DT * 1.5:
                self.first = 1  # stance leg of the first step: left
            st = self.first
            piv = [[f[0] + p["FC"] * cos(f[11]), f[1] + p["FC"] * sin(f[11])] for f in F]
            mid = [(piv[0][i] + piv[1][i]) / 2 for i in (0, 1)]
            c2 = clip((t - .25) / .35, 0, 1)
            sx, sy = piv[st]
            ox, oy = piv[1 - st]
            d = hypot(ox - sx, oy - sy)
            E = exp(w * p["T"])
            tgt = [sx + (ox - sx) / d * (p["W"] / (E + 1)) , sy + (oy - sy) / d * (p["W"] / (E + 1))]
            ref = [mid[i] + (tgt[i] - mid[i]) * c2 for i in (0, 1)]
            P0 = mid
            L = [Lc[0] + mt * ((com[1] - P0[1]) * vcom[2] - com[2] * vcom[1]), Lc[1] + mt * (com[2] * vcom[0] - (com[0] - P0[0]) * vcom[2])]
            xi = [com[0] + L[1] / (mt * h) / w, com[1] - L[0] / (mt * h) / w]
            cop = [xi[i] + 1.5 * (xi[i] - ref[i]) for i in (0, 1)]
            # keep inside the feet
            cy, sy_ = cos(self.yref), sin(self.yref)
            dx, dyy = cop[0] - mid[0], cop[1] - mid[1]
            a, b = clip(dx * cy + dyy * sy_, -.02, .11), clip(-dx * sy_ + dyy * cy, -d / 2 - .03, d / 2 + .03)
            cop = [mid[0] + a * cy - b * sy_, mid[1] + a * sy_ + b * cy]
            err = [xi[0] - ref[0], xi[1] - ref[1]]
            self.xi = xi
            if (t > .62 and abs(err[0]) + abs(err[1]) < .03) or t > 1.0:
                self.mode = "walk"
                self.newstep(st, F, w, xi)
            mode = 2
        if self.mode == "walk":
            st = self.st
            f = F[st]
            g = F[1 - st]
            self.t += DT
            t = self.t
            T = self.T
            side = 1 if st == 0 else -1
            yf = f[11]
            piv = [f[0] + p["FC"] * cos(yf), f[1] + p["FC"] * sin(yf)]
            L = [Lc[0] + mt * ((com[1] - piv[1]) * vcom[2] - com[2] * vcom[1]), Lc[1] + mt * (com[2] * vcom[0] - (com[0] - piv[0]) * vcom[2])]
            xi = [com[0] + L[1] / (mt * h) / w, com[1] - L[0] / (mt * h) / w]
            self.xi = xi
            # touchdown?
            tgt = self.tgt
            dt_ = hypot(g[0] - tgt[0], g[1] - tgt[1])
            hit = con[0] if st == 0 else con[1]
            if (hit and (t > .93 * T or (t > .6 * T and dt_ < .22 and g[2] < .09))) or t > T + .15:
                self.stepnote(hit, dt_, f, g)
                self.newstep(1 - st, F, w, xi)
                st = self.st
                f, g = g, f
                t, T = 0.0, self.T
                side = -side
                yf = f[11]
                piv = [f[0] + p["FC"] * cos(yf), f[1] + p["FC"] * sin(yf)]
            ew = exp(w * t)
            bx, by = self.b
            c, sn = cos(self.psi), sin(self.psi)
            ref = [piv[0] + ew * (c * bx - sn * by), piv[1] + ew * (sn * bx + c * by)]
            err = [xi[0] - ref[0], xi[1] - ref[1]]
            cf, sf = cos(yf), sin(yf)
            ex, ey = err[0] * cf + err[1] * sf, -err[0] * sf + err[1] * cf
            KC = p["KCOP"]
            XF, XB, YC = p["XF"], p["XB"], p["YC"]
            if self.kf[st] < .75:
                XF = min(XF, .10)
            cx, cyy = clip(KC * ex, -XB, XF), clip(KC * ey, -YC, YC)
            cop = [piv[0] + cf * cx - sf * cyy, piv[1] + sf * cx + cf * cyy]
            self.err = (ex, ey)
            if self.push is None and hypot(ex, ey) > .17 and self.n * DT > 9.95 and min(self.kf) > .9:
                self.push = self.n * DT - .15
                self.ev.append("PUSH@%.2f" % self.push)
            if hypot(ex, ey) > .10 and self.n * DT > 5:
                self.disturb = 1.0
            # predict touchdown for this T
            def place(T):
                n = max(0, int((T - t) / .01 + .5))
                a, b = ex, ey
                if n:
                    k = w * max(0., T - t) / n
                    for _ in range(n):
                        a += k * (a - clip(KC * a, -XB, XF))
                        b += k * (b - clip(KC * b, -YC, YC))
                eT = exp(w * T)
                X = piv[0] + eT * (c * bx - sn * by) + cf * a - sf * b
                Y = piv[1] + eT * (sn * bx + c * by) + sf * a + cf * b
                pe = self.psi + self.r * T
                nb = self.b0(-side, self.Vn, p["T"], w, self.rn)
                ce, se = cos(pe), sin(pe)
                X -= ce * nb[0] - se * nb[1]
                Y -= se * nb[0] + ce * nb[1]
                dx, dy = X - piv[0], Y - piv[1]
                return dx * ce + dy * se + self.fwdoff, -dx * se + dy * ce, ce, se, pe
            T0 = p["T"]
            Tn = T0
            for k in range(3):
                Tn = T0 * (1 - .04 * k)
                fx, fy, ce, se, pe = place(max(Tn, t))
                if fx < .66 and fy * side < .34:
                    break
            self.T += clip(Tn - self.T, -.3 * DT, .1 * DT) if t > .02 else (Tn - self.T) * .3
            T = self.T
            fx, fy, ce, se, pe = place(max(T, t))
            fx = clip(fx, -.45, .69)
            fy = side * clip(fy * side, .125, .40)
            nt = [piv[0] + fx * ce - fy * se - p["FC"] * ce, piv[1] + fx * se + fy * ce - p["FC"] * se]
            a = 1.0 if t == 0 else 1 / 8.
            if T - t > .03 or t == 0:
                self.tgt = [self.tgt[i] + a * (nt[i] - self.tgt[i]) for i in (0, 1)] if t else nt
            tgt = self.tgt
            self.fx = fx
            # swing path
            tau = t / T
            x0 = self.g0
            tz = tau / (p["TZ"] + self.stretch)
            if tz < 1:
                Tz = T * (p["TZ"] + self.stretch)
                bz = 16 * p["BUMP"] * tz * tz * (1 - tz) ** 2
                dbz = 16 * p["BUMP"] * (2 * tz * (1 - tz) ** 2 - 2 * tz * tz * (1 - tz)) / Tz
                ddbz = 16 * p["BUMP"] * (2 - 12 * tz + 12 * tz * tz) / Tz / Tz
                sz = .5 - .5 * cos(pi * tz)
                zd, vzd, azd = x0[2] + (.057 - x0[2]) * sz + bz, (.057 - x0[2]) * .5 * pi / Tz * sin(pi * tz) + dbz, ddbz
            else:
                zd, vzd, azd = .057 - .8 * (t - T * (p["TZ"] + self.stretch)), -.8, 0.
            tx = tau / p["TX"]
            Tx = T * p["TX"]
            if tx < 1:
                m_ = p["TM"]
                if tx < m_:
                    k = pi / 2 / m_
                    sc, ds, dds = m_ * (1 - cos(k * tx)), m_ * k / Tx * sin(k * tx), m_ * k * k / Tx / Tx * cos(k * tx)
                else:
                    k = pi / 2 / (1 - m_)
                    u = k * (1 - tx)
                    sc, ds, dds = 1 - (1 - m_) * (1 - cos(u)), (1 - m_) * k / Tx * sin(u), -(1 - m_) * k * k / Tx / Tx * cos(u)
            else:
                sc, ds, dds = 1., 0., 0.
            D = [tgt[0] - x0[0], tgt[1] - x0[1]]
            # bow outward around the standing leg
            lat0 = side * (-(x0[0] - f[0]) * sn + (x0[1] - f[1]) * c)
            lat1 = side * (-(tgt[0] - f[0]) * sn + (tgt[1] - f[1]) * c)
            bow = side * clip(p["PASS"] - .5 * (lat0 + lat1), 0, .12)
            sb, dsb, ddsb = (sin(pi * tx) ** 2, pi / Tx * sin(2 * pi * tx), 2 * pi * pi / Tx / Tx * cos(2 * pi * tx)) if tx < 1 else (0., 0., 0.)
            nx, ny = -sn * bow, c * bow
            pd = [x0[0] + sc * D[0] + sb * nx, x0[1] + sc * D[1] + sb * ny]
            vd = [ds * D[0] + dsb * nx, ds * D[1] + dsb * ny]
            ad = [dds * D[0] + ddsb * nx, dds * D[1] + ddsb * ny]
            # heel up as the shin of the swing leg tips forward: the ankle bends only 45 degrees
            js = 12 + 6 * (1 - st)
            fade = clip((1 - tau) / .3, 0, 1)
            sp = (s[4] + s[js + 3] + s[js + 2] - .60) * fade
            if 0 < sp < .8:
                sw[5] = sp
                sw[6] = clip(s[js + 15] + s[js + 14], -8, 8) * fade
            elif sp >= .8:
                sw[5] = .8
            zd += .09 * sin(sw[5])
            vzd += .09 * cos(sw[5]) * sw[6]
            # far behind its path: keep the foot up a little longer, so that it does not land short
            if .8 < tau < 1.15 and p["STR"] > 0:
                lag = hypot(tgt[0] - g[0], tgt[1] - g[1]) - (1 - sc) * hypot(D[0], D[1])
                self.stretch += clip(clip((lag - .12) * p["STR"], 0, .30) - self.stretch, 0, 6 * DT)
            for i in (0, 1):
                sw[i] = ad[i] + p["KP"] * (pd[i] - g[i]) + p["KD"] * (vd[i] - g[3 + i])
            k = hypot(sw[0], sw[1])
            if k > p["SWMAX"]:
                sw[0] *= p["SWMAX"] / k
                sw[1] *= p["SWMAX"] / k
            sw[2] = azd + p["KPZ"] * (zd - g[2]) + p["KDZ"] * (vzd - g[5])
            sw[3], sw[4] = pe, self.r
            zref = p["H"] - clip((fx - .60) * .5, 0, .04) + (.035 if min(self.kf) < .75 else 0)
            mode = st
            inn[19] = 5 + 10 * clip((tau - .5) / .3, 0, 1)
            self.sidx = st
        self.zerr = zref - s[2]
        climb = clip(6.8 * (zref - s[2]), -.5, .3)
        az = clip(22 * (climb - vcom[2]), -9, 12)
        wz = p["WZ"]
        if mode < 2 and self.kf[mode] < .75:
            # a weak knee can only just carry the body: let it sag, the other leg lifts it again
            az = min(az, .5)
            wz = 30.
        soft = .6 if self.disturb > 0 else 1.
        inn[0] = mode
        yt, yr = self.yref, self.r
        if mode < 2:
            A = p["AY"] * self.V * (1 if mode == 0 else -1)
            k = pi / self.T
            u = min(self.t * k, pi)
            yt += -A * cos(u) + A * k * k * cos(u) / p["KPY"]
            yr += A * k * sin(u)
        inn[1], inn[2], inn[3] = yt, yr, az
        inn[4], inn[5] = cop
        inn[6:9] = sw[0:3]
        inn[9], inn[10], inn[32], inn[33] = sw[3], sw[4], sw[5], sw[6]
        inn[11], inn[12], inn[13], inn[14] = 160 * soft, 24 * sqrt(soft), p["KPY"], p["KDY"]
        inn[15], inn[16], inn[17], inn[18] = p["WTR"], p["WYAW"], wz, p["WCOP"]
        inn[20], inn[21], inn[22] = p["WSXY"], p["WROT"], p["WTAU"]
        inn[34], inn[35] = p["WLAT"], self.psi if mode < 2 else 0.0
        inn[23], inn[24], inn[25] = p["MUZ"], p["MUX"], p["MUY"]
        inn[26], inn[27], inn[28], inn[29], inn[30], inn[31] = self.kf[0], self.kf[1], .08, 300., 400., 35.
        self.lib.solve(self.pi, self.pc, self.pq, self.pd)
        cmd = self.cmd.tolist()
        dbg = self.dbg.tolist()
        if not all(map(math.isfinite, cmd)):
            self.ev.append("NAN")
            self.qdd[:] = 0
            return self.last
        self.knee(mode, cmd, dbg, vcom[2], s)
        if self.n % 10 == 0:
            e = getattr(self, "err", (0, 0))
            self.hist = getattr(self, "hist", [])
            self.hist.append("%d:%.3f e%+.3f%+.3f c%+.3f%+.3f/%+.3f z%.3f g%+.2f V%.2f sat%03x it%d fp%+.2f mz%+.0f/%.0f sw%+.2f,%+.2f,%.3f yaw%+.2f/%+.2f r%+.2f" % (
                mode, getattr(self, "t", 0), e[0], e[1], *self.coplog(F, dbg, cop, mode), s[2], self.gap(F, mode), self.V, int(dbg[2]), dbg[0], F[1 - min(mode, 1)][10], dbg[6], dbg[3], sw[0], F[1 - min(mode, 1)][0] - s[0], F[1 - min(mode, 1)][2] - .06,
                wrap(F[min(mode, 1)][11] - self.yref), ye, self.r))
            self.hist = self.hist[-5:]
        if self.n % 25 == 0:
            self.note = "\n".join(self.hist) + "\nkf%.2f,%.2f kr%.2f,%.2f m%.1f off%.3f prog%.1f " % (self.kf[0], self.kf[1], *getattr(self, "kraw", (1, 1)), self.mass_add, self.fwdoff, self.prog) + \
                " | ".join(self.steps[-4:] if hasattr(self, "steps") else []) + " ## " + " | ".join(self.ev[-3:]) + (" RAW " + self.raw if self.raw and self.n % 250 < 50 else "")
        return cmd

    def gap(self, F, mode):
        a, b = F[min(mode, 1)], F[1 - min(mode, 1)]
        return abs(-(b[0] - a[0]) * sin(a[11]) + (b[1] - a[1]) * cos(a[11]))

    def coplog(self, F, dbg, cop, mode):
        f = F[min(mode, 1)]
        c, s = cos(f[11]), sin(f[11])
        dx, dy = dbg[4] - f[0], dbg[5] - f[1]
        return dx * c + dy * s - self.p["FC"], -dx * s + dy * c, (cop[0] - f[0]) * c + (cop[1] - f[1]) * s - self.p["FC"]

    def stepnote(self, hit, d, f, g):
        self.steps = getattr(self, "steps", [])
        self.steps.append("st%d s%.2f t%.3f/%.3f hit%d d%.2f fx%.2f e%+.3f%+.3f" % (self.st, self.stretch, self.t, self.T, hit, d, self.fx, self.err[0], self.err[1]))
        self.steps = self.steps[-6:]
        if abs(self.err[0]) < .12:
            self.fwdoff = clip(self.fwdoff + .3 * clip(self.err[0], -.05, .05) * .5, -.04, .10)

    def newstep(self, st, F, w, xi):
        p = self.p
        self.st = st
        self.t = 0.0
        self.stretch = 0.0
        self.T = self.p["T"]
        g = F[1 - st]
        self.g0 = g[0:3]
        self.tgt = g[0:2]
        self.psi = self.yref
        if self.first is not None:
            self.rn = 0.0
        self.r = self.rn
        be = wrap(self.bearw - self.yref - self.r * self.T)
        lim = min(p["TURN"], 0.8 / max(.5, self.V))
        if self.disturb > 0:
            lim *= .6
        self.rn = self.r + clip(clip(2.2 * be, -lim, lim) - self.r, -.3, .3)
        if self.first is not None:
            self.first = None
            self.Vn = 0.1
        self.V = self.Vn
        # let the reference take over most of a speed error instead of braking it at once
        f = F[st]
        yf = f[11]
        pv = [f[0] + p["FC"] * cos(yf), f[1] + p["FC"] * sin(yf)]
        mt, h, com, vcom, Lc = self.dyn
        L = [Lc[0] + mt * ((com[1] - pv[1]) * vcom[2] - com[2] * vcom[1]), Lc[1] + mt * (com[2] * vcom[0] - (com[0] - pv[0]) * vcom[2])]
        x = [com[0] + L[1] / (mt * h) / w - pv[0], com[1] - L[0] / (mt * h) / w - pv[1]]
        e0 = x[0] * cos(self.yref) + x[1] * sin(self.yref) - self.b0(1 if st == 0 else -1, self.V, p["T"], w, self.r)[0]
        if e0 > .10:
            de = e0 - .08
            self.V = clip(self.V + clip(p["KV"] * de * (exp(w * p["T"]) - 1) / p["T"], -.4, .6), 0.05, 2.5)
        self.Vn = self.V + clip(self.speed() - self.V, -1.0 * self.T, p["ACC"] * self.T)
        self.b = self.b0(1 if st == 0 else -1, self.V, self.p["T"], w, self.r)
        self.acchist = []

    def knee(self, mode, cmd, dbg, vz, s):
        if mode == 2 or self.t < .05:
            self.acchist = []
            return
        j = 2 + 6 * mode
        fk = self.kf[mode]
        self.acchist.append((vz, dbg[7], dbg[8] * cmd[j] * 240., fk))
        if len(self.acchist) > 17:
            self.acchist.pop(0)
        if len(self.acchist) == 17 and s[12 + j] > .4:
            a = self.acchist
            # torque reaches the body about 3 ticks (delay + lag) later than it was asked
            dv = a[-1][0] - a[2][0]
            pred = sum(x[1] for x in a[0:14]) * DT
            sens = sum(x[2] for x in a[0:14]) * DT
            self.kraw = getattr(self, "kraw", [1., 1.])
            if sens > .15:
                fe = fk + (dv - pred) / sens
                self.kraw[mode] += .03 * (clip(fe, .2, 1.3) - self.kraw[mode])
                self.useknee()

    def useknee(self):
        a, b = self.kraw
        if self.n > 4900 and abs(a - b) < .2 and abs(self.zerr) < .06:
            self.mass_add = clip(self.mass_add + 800 * DT * (self.zerr - .001), 0, 13)
            if self.n % 25 == 0:
                self.setpar()
        lo = min(a, b)
        self.kf = [1.0, 1.0]
        if lo < .75 and self.n > 4500:
            i = 0 if a < b else 1
            self.kf[i] = clip(self.kraw[i], .36, 1.)
