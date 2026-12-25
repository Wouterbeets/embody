"""Walking controller: virtual ground wrench on the stance leg, LIP foot placement + IK on the swing leg."""
import math
import os
import sys
from math import sin, cos, atan2, sqrt, exp, hypot, pi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from adapt import Adapter  # noqa: E402

LT, LS = 0.48, 0.36
HY, HZ = 0.105, -0.05
SOLE = 0.06
G = 9.81
MB, MT, MSH, MF = 41.6, 6.1, 4.1, 1.6
MTOT = MB + 2 * (MT + MSH + MF)
TMAX = (60., 95., 240., 240., 190., 120.)
LO = [math.radians(a) for a in (-15, -45, -5, -75, -28, -25)]
HI = [math.radians(a) for a in (15, 45, 115, 55, 28, 25)]

P = dict(T=0.34, v=2.1, z=0.885, W=0.04, clr=0.09, kz=7000., dz=700.,
         kp=600., dp=60., ffs=.8, kr=600., dr=60., ky=200., dy=20., lean=0.03, comz=0.2,
         ki=0.05, acc=0.8, cx0=-0.01, cx1=0.07, w=3.3, kvx=0.2, kvy=0.21, mzl=60., ymin=0.135, sd=0.92, acc2=0.06, late=0.15, vice=1.05, wa=1.52, kf=4.0, envth=0.45, fmr=1.0)
EXP = [dict(T=.31,mzl=35.,ky=150.,dy=16.,fmr=.7,v=1.5,acc=1.0,acc2=.2,kvx=.23,ymin=.14,envth=.45)]
EXPT = []
KP = (40., 60., 400., 900., 800., 120.)
KD = (1.5, 2.5, 20., 60., 55., 5.)


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def rpy(r, p, y):
    """columns of Rz(y)Ry(p)Rx(r)"""
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    return ((cy * cp, sy * cp, -sp),
            (cy * sp * sr - sy * cr, sy * sp * sr + cy * cr, cp * sr),
            (cy * sp * cr + sy * sr, sy * sp * cr - cy * sr, cp * cr))


def lin(c, x, y, z):
    a, b, d = c
    return (a[0] * x + b[0] * y + d[0] * z, a[1] * x + b[1] * y + d[1] * z, a[2] * x + b[2] * y + d[2] * z)


def rotz(c, a):
    s, k = sin(a), cos(a)
    return (lin(c, k, s, 0), lin(c, -s, k, 0), c[2])


def rotx(c, a):
    s, k = sin(a), cos(a)
    return (c[0], lin(c, 0, k, s), lin(c, 0, -s, k))


def roty(c, a):
    s, k = sin(a), cos(a)
    return (lin(c, k, 0, -s), c[1], lin(c, s, 0, k))


class Leg:
    """forward kinematics in the world, from the pelvis"""

    def __init__(self, pos, R, side, q):
        hip = add(pos, lin(R, 0, side * HY, HZ))
        c1 = rotz(R, q[5])
        c2 = rotx(c1, q[4])
        c3 = roty(c2, q[3])
        knee = add(hip, c3[2], -LT)
        c4 = roty(c3, q[2])
        ank = add(knee, c4[2], -LS)
        c5 = roty(c4, q[1])
        c6 = rotx(c5, q[0])
        self.hip, self.knee, self.ank, self.foot = hip, knee, ank, c6
        self.axes = (c5[0], c4[1], c3[1], c2[1], c1[0], R[2])
        self.pts = (ank, ank, knee, hip, hip, hip)
        self.ct = add(hip, c3[2], -LT * 0.5)
        self.cs = add(knee, c4[2], -LS * 0.5)
        self.cf = add(ank, lin(c6, 0.023, 0, -0.03))

    def grav(self):
        """torques that hold the leg's own weight"""
        out = []
        f = (0, 0, -MF * G)
        s = (0, 0, -MSH * G)
        t = (0, 0, -MT * G)
        for j in range(6):
            p, a = self.pts[j], self.axes[j]
            m = cross(add(self.cf, p, -1), f)
            if j >= 2:
                m = add(m, cross(add(self.cs, p, -1), s))
            if j >= 3:
                m = add(m, cross(add(self.ct, p, -1), t))
            out.append(-dot(a, m))
        return out

    def push(self, cop, F, mz):
        out = []
        for j in range(6):
            m = cross(add(cop, self.pts[j], -1), F)
            out.append(-dot(self.axes[j], (m[0], m[1], m[2] + mz)))
        return out


def ik(pos, R, side, ank, fyaw, fpitch, yaw, roll, pitch):
    hip = add(pos, lin(R, 0, side * HY, HZ))
    d = add(ank, hip, -1)
    d = (dot(R[0], d), dot(R[1], d), dot(R[2], d))
    psi = clamp(wrap(fyaw - yaw), LO[5] + .03, HI[5] - .03)
    c, s = cos(psi), sin(psi)
    dx, dy, dz = c * d[0] + s * d[1], -s * d[0] + c * d[1], min(d[2], -0.2)
    phi = clamp(atan2(dy, -dz), LO[4] + .02, HI[4] - .02)
    b = hypot(dy, dz)
    L2 = clamp(dx * dx + b * b, 0.42 ** 2, 0.837 ** 2)
    k = math.acos(clamp((L2 - LT * LT - LS * LS) / (2 * LT * LS), -1, 1))
    th = atan2(-dx, b) - atan2(LS * sin(k), LT + LS * cos(k))
    th = clamp(th, LO[3] + .03, HI[3] - .03)
    ap = clamp(fpitch - pitch - th - k, LO[1] + .03, HI[1] - .03)
    ar = clamp(-(phi + roll * cos(psi)), LO[0] + .02, HI[0] - .02)
    return [ar, ap, k, th, phi, psi]


def cs(s):
    return 0.5 - 0.5 * cos(pi * clamp(s, 0., 1.))


def mj(s):
    s = clamp(s, 0., 1.)
    return s * s * s * (10 - 15 * s + 6 * s * s)


class Controller:
    def __init__(self):
        self.p = dict(P)
        self.ad = Adapter()
        self.good = [0.0] * 12
        self.dbg = 0
        self.note = [0]
        self.falls = 0
        self.br = self.bp = 0.0
        self.slip = 0.1
        self.icek = 0.0
        self.env = 0.0
        self.down = False
        self.reset()

    def reset(self):
        self.t0 = None
        self.vcmd = 0.0
        self.ivx = 0.0
        self.ivy = 0.0
        self.iz = 0.0
        self.sv = self.sn = 0
        self.vf = None
        self.steps = 0
        self.td = (0, 0, 0)
        self.err = (0, 0)
        self.p.update(EXP[self.falls % len(EXP)])
        self.hd = None
        self.hr = 0.0
        self.excm = 0.0
        self.lvx = self.lvy = 0.0
        self.anc = None
        self.env = 0.0

    def act(self, s):
        try:
            f = self.ad(s)
            r = self.act0(f)
            self.good = r
            if f is not s and self.dbg < 3:
                self.dbg += 1
            return r
        except Exception as e:
            self.note = repr(e) + ' ' + repr(s)
            return self.good

    def act0(self, s):
        if s["status"] != "ok":
            if not self.down:
                self.falls += 1
            self.down = True
            self.reset()
            return [0.0] * 12
        self.down = False
        p = self.p
        if EXPT:
            i = int(s['t'] / 2000)
            p.update(EXPT[i % len(EXPT)])
        dt = 0.002
        t = s["t"] * dt
        q, dq = [float(a) for a in s["q"]], [float(a) for a in s["dq"]]
        roll, pitch, yaw = s["roll"] - self.br, s["pitch"] - self.bp, s["yaw"]
        pos = (s["x"], s["y"], s["z"])
        R = rpy(roll, pitch, yaw)
        ww = lin(R, s["wx"], s["wy"], s["wz"])
        legs = {-1: Leg(pos, R, -1, q[0:6]), 1: Leg(pos, R, 1, q[6:12])}
        con = {1: s["contact"][0], -1: s["contact"][1]}
        T = p["T"]
        w = p["w"]
        vx, vy, vz = s["vx"], s["vy"], s["vz"]
        # heading
        gx, gy = s["goal"][0] - pos[0], s["goal"][1] - pos[1]
        gdir = atan2(gy, gx)
        if self.hd is None:
            self.hd = yaw
        e = wrap(gdir - self.hd)
        wm = clamp(p['wa'] - 0.6 * self.vcmd, 0.35, 1.0) * (1 - 0.35 * self.icek)
        self.hr += clamp(clamp(2.0 * e, -wm, wm) - self.hr, -2.5 * dt, 2.5 * dt)
        self.hd = wrap(self.hd + self.hr * dt)
        self.hd = wrap(yaw + clamp(wrap(self.hd - yaw), -0.9, 0.9))
        hd = self.hd
        ch, sh = cos(hd), sin(hd)
        turn = abs(wrap(gdir - hd))
        self.lvx += (vx - self.lvx) * dt / 0.35
        self.lvy += (vy - self.lvy) * dt / 0.35
        if hypot(self.lvx, self.lvy) > 0.5:     # still drifting past the waypoint: slow down before turning in
            turn = max(turn, 0.9 * abs(wrap(gdir - atan2(self.lvy, self.lvx))))
        vgoal = p["v"] * clamp(1.17 - 0.5 * turn, 0.35, 1.0)
        self.env = max(self.env * (1 - dt / 1.2), abs(wrap(yaw - hd)))
        ic = self.icek
        vgoal = min(vgoal, p['v'] * (1 - ic) + min(p['v'], p['vice']) * ic, max(0.6, p['v'] - 2.0 * (self.env - p['envth'])))
        self.vcmd += clamp(vgoal - self.vcmd, -2 * dt, (p['acc'] if self.vcmd < 1.0 else p['acc2']) * dt)
        vX, vY = ch * vx + sh * vy, -sh * vx + ch * vy
        if self.t0 is None:
            self.t0 = t - 0.3 * T
            self.st = -1
            self.lift = legs[1].ank
            self.lp = 0.0
        self.sv += vX
        self.sn += 1
        # phase and switching
        ph = (t - self.t0) / T
        st, sw = self.st, -self.st
        if (ph > 0.8 and con[sw] and self.zref < 0.03 and (self.err[0] > -p['late'] or ph > 1.15)) or ph > 1.35:
            self.st, st, sw = sw, sw, st
            self.t0 = t
            phe = ph
            ph = 0.0
            self.lift = legs[sw].ank
            f = legs[sw].foot
            self.lp = atan2(-f[0][2], hypot(f[0][0], f[0][1]))
            self.steps += 1
            self.td = (round(self.err[0], 3), round(self.err[1], 3), round(phe, 2))
            va = self.sv / max(1, self.sn)
            self.sv = self.sn = 0
            self.ivx = clamp(self.ivx + p['ki'] * (self.vcmd - va), -0.05, 0.3)
        L, S = legs[st], legs[sw]
        # a flat stance foot shows the true vertical: learn the attitude bias from it; watch it for sliding too
        if 0.2 < ph < 0.75 and con[st]:
            fz = L.foot[2]
            c, d = cos(yaw), sin(yaw)
            ep, er = c * fz[0] + d * fz[1], d * fz[0] - c * fz[1]
            if abs(ep) < 0.25 and abs(er) < 0.25:
                self.bp = clamp(self.bp + clamp(ep, -.1, .1) * dt / 0.4, -0.3, 0.3)
                self.br = clamp(self.br + clamp(er, -.1, .1) * dt / 0.4, -0.3, 0.3)
            if self.anc is None or self.anc[3] != self.steps:
                self.anc = (t, L.ank[0], L.ank[1], self.steps)
            elif t - self.anc[0] > 0.1:
                v_ = hypot(L.ank[0] - self.anc[1], L.ank[1] - self.anc[2]) / (t - self.anc[0])
                self.slip += 0.17 * (min(v_, 1.2) - self.slip)
                self.anc = (t, L.ank[0], L.ank[1], self.steps)
        ice = self.icek = clamp((self.slip - 0.17) / 0.16, 0, 1)
        tr = max(0.0, (1 - ph)) * T
        # predicted touchdown state, heading frame, relative to stance pivot
        c0 = clamp(p["cx0"] + (p["cx1"] - p["cx0"]) * ph, -0.045, 0.09)
        px, py = pos[0] - L.ank[0], pos[1] - L.ank[1]
        X, Y = ch * px + sh * py, -sh * px + ch * py
        Xp = X - 0.03
        C, Sg = math.cosh(w * tr), math.sinh(w * tr)
        X1, VX1 = Xp * C + vX / w * Sg, Xp * w * Sg + vX * C
        Y1, VY1 = Y * C + vY / w * Sg, Y * w * Sg + vY * C
        vd = self.vcmd
        ct = 1 / math.tanh(w * T / 2)
        fx = X1 + vd * T / 2 + p['kvx'] * (VX1 - vd * T / 2 * w * ct) - self.ivx
        exc = VX1 - vd * T / 2 * w * ct
        fx += 0.1 * max(0.0, exc - self.excm - 0.2) if self.steps > 6 else 0.0  # pushed from behind: step further out
        self.excm += (exc - self.excm) * dt / 2.5
        fy = Y1 + sw * p['W'] / 2 + p['kvy'] * (VY1 - sw * p['W'] / 2 * w / ct)
        fx = clamp(fx, X1 - 0.25, X1 + 0.55)
        fy = clamp(fy, Y1 + (0.0 if sw > 0 else -0.45), Y1 + (0.45 if sw > 0 else 0.0))
        fy = max(fy, p['ymin']) if sw > 0 else min(fy, -p['ymin'])
        tx = L.ank[0] + ch * fx - sh * fy
        ty = L.ank[1] + sh * fx + ch * fy
        # swing trajectory at three instants -> q, dq, ddq references
        H = 0.012
        cy_, sy_ = cos(yaw), sin(yaw)
        wr, wp, wyaw = cy_ * ww[0] + sy_ * ww[1], -sy_ * ww[0] + cy_ * ww[1], ww[2]
        Rk = [rpy(roll + wr * d, pitch + wp * d, yaw + wyaw * d) for d in (-H, 0., H)]
        qs = []
        for k in range(3):
            pk = ph + (k - 1 + 0.4) * H / T
            sk = cs((pk - 0.02) / p['sd'])
            zc = p['clr'] * sin(pi * clamp(pk, 0, 1) ** 1.3) ** 2
            z = self.lift[2] * (1 - mj(pk / 0.6)) + SOLE * mj(pk / 0.6) + zc
            if pk > 0.95:
                z -= (pk - 0.95) * T * 0.5
            dk = (k - 1) * H
            ax, ay = self.lift[0] + (tx - self.lift[0]) * sk, self.lift[1] + (ty - self.lift[1]) * sk
            gap = p['ymin'] - sw * (-sh * (ax - L.ank[0]) + ch * (ay - L.ank[1]))
            if gap > 0 and 0 < pk < 1:
                gap = min(gap, 0.15) * sw * sin(pi * pk)
                ax -= sh * gap
                ay += ch * gap
            ank = (ax, ay, z)
            if k == 1:
                self.zref = z - SOLE
                ex, ey = S.ank[0] - ank[0], S.ank[1] - ank[1]
                self.err = (ch * ex + sh * ey, -sh * ex + ch * ey)
            fp = self.lp * (1 - mj(pk / 0.4)) - 0.12 * mj((pk - .15) / 0.4)
            qs.append(ik((pos[0] + vx * dk, pos[1] + vy * dk, pos[2] + vz * dk), Rk[k], sw, ank, hd, fp, yaw + wyaw * dk, roll + wr * dk, pitch + wp * dk))
        o = 0 if sw < 0 else 6
        g = S.grav()
        ts, tin = [], []
        ref = [(clamp((qs[2][j] - qs[0][j]) / (2 * H), -12, 12),
                clamp((qs[2][j] - 2 * qs[1][j] + qs[0][j]) / (H * H), -150, 150)) for j in range(6)]
        k = q[o + 2]
        w1, w2 = ref[3][0] + wp, ref[3][0] + ref[2][0] + wp
        a1, a2 = ref[3][1], ref[3][1] + ref[2][1]
        cc, cs_ = 0.646 * cos(k), 0.646 * sin(k)
        fk = 0.41 * a2 + cc * a1 + cs_ * w1 * w1 + 0.08 * ref[2][1]
        fh = 1.78 * a1 + 0.41 * a2 + cc * (a1 + a2) - cs_ * (w2 * w2 - w1 * w1) + 0.08 * a1
        ff = [0.08 * ref[0][1], 0.09 * ref[1][1], fk, fh, 2.4 * ref[4][1], 0.12 * ref[5][1]]
        for j in range(6):
            r = qs[1][j]
            rd = ref[j][0]
            a = KP[j] * (r - q[o + j]) + KD[j] * (rd - dq[o + j]) + p['ffs'] * ff[j] + 1.8 * dq[o + j]
            a = clamp(a, -TMAX[j], TMAX[j])
            ts.append(a + g[j])
            tin.append(a)
        # reaction of the swing hip on the trunk
        mr = (0., 0., 0.)
        for j in (3, 4, 5):
            mr = add(mr, S.axes[j], tin[j])
        # whole body com
        bc = add(pos, R[2], p["comz"])
        cx = [MB * bc[i] + sum(MT * l.ct[i] + MSH * l.cs[i] + MF * l.cf[i] for l in (L, S)) for i in range(3)]
        com = tuple(a / MTOT for a in cx)
        # stance: height, attitude
        zd = p["z"]
        self.iz = clamp(self.iz + 1500 * (zd - pos[2]) * dt, -150, 400)
        Fz = MTOT * G + p["kz"] * (zd - pos[2]) - p["dz"] * vz + self.iz
        Fz = clamp(Fz, 150., 1700.)
        mroll = p["kr"] * (0 - roll) - p["dr"] * wr
        mpit = p["kp"] * (p["lean"] - pitch) - p["dp"] * wp
        mroll, mpit = clamp(mroll, -200, 200), clamp(mpit, -200, 200)
        Mx = cy_ * mroll - sy_ * mpit + 0.8 * mr[0]
        My = sy_ * mroll + cy_ * mpit + 0.8 * mr[1]
        Mz = p["ky"] * wrap(hd - yaw) - p["dy"] * (ww[2] - self.hr) + p['fmr'] * mr[2]
        # centre of pressure: rolls heel to toe; sideways it holds the lateral lip orbit
        yref = -st * p["W"] / 2
        cyo = clamp(0.25 * (Y - yref) + 0.25 * vY * (1 if ph > .3 else .5) * 0.3, -0.035, 0.035)
        cop = add(L.ank, lin(L.foot, c0, cyo, -SOLE))
        r = add(cop, com, -1)
        Fy = (r[1] * Fz - Mx) / r[2]
        Fx = (My + r[0] * Fz) / r[2]
        h = hypot(Fx, Fy)
        lim = (0.75 - 0.3 * ice) * Fz
        if h > lim:
            Fx *= lim / h
            Fy *= lim / h
        ml = p['mzl'] * (1 - 0.55 * ice)
        mz = clamp(Mz - (r[0] * Fy - r[1] * Fx), -ml, ml)
        wf = ww[2] + dq[(0 if st < 0 else 6) + 5]
        mz = clamp(mz + p['kf'] * wf, -ml, ml)
        tl = L.push(cop, (Fx, Fy, Fz), mz)
        gl = L.grav()
        a = 0 if st < 0 else 6
        tau = [0.0] * 12
        for j in range(6):
            tau[o + j] = ts[j]
            tau[a + j] = tl[j] + gl[j]
        # keep the stance knee off its stop
        k = q[a + 2]
        if k < 0.12:
            tau[a + 2] += 400 * (0.12 - k) - 10 * dq[a + 2]
        self.note = [st, round(ph, 2), self.steps, round(vX, 2), round(vY, 2), round(self.vcmd, 2), round(X, 3), round(Y, 3),
                     round(fx, 3), round(fy, 3), round(Fx), round(Fy), round(Fz), round(self.ivx, 2), round(mz),
                     round(S.ank[2] - SOLE, 3), round(self.zref, 3), round(hd, 2), round(self.err[0], 3), round(self.err[1], 3), self.td, [round(tau[o + j] / TMAX[j], 2) for j in (2, 3, 4)],
                     [round(tau[a + j] / TMAX[j], 2) for j in range(6)], round(-sw * (sh * (S.ank[0] - L.ank[0]) - ch * (S.ank[1] - L.ank[1])), 3),
                     round(self.bp, 3), round(self.br, 3), round(self.slip, 2), round(self.env, 2)]
        return [clamp(tau[i] / TMAX[i % 6], -1., 1.) for i in range(12)]
