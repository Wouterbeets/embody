import math
import os
import sys
from math import sin, cos, atan2, sqrt, exp, acos, asin

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reader import Reader

G = 9.81
L1 = L2 = 0.40
HIPY = 0.105
HIPZ = -0.061
SOLE = 0.06
TMAX = (90., 140., 180., 180., 110., 80.) * 2
QLO = [math.radians(a) for a in (-25, -28, -75, -5, -45, -25)] * 2
QHI = [math.radians(a) for a in (25, 28, 55, 115, 45, 25)] * 2
MT, MTH, MSH, MF = 31.0, 4.5, 3.0, 1.2
MTOT = MT + 2 * (MTH + MSH + MF)

P = dict(vmax=1.42, acc=0.8, T=0.27, width=0.18, zp=0.865, lift=0.07, torso=0.20, cop0=0.03,
         kpz=5000., kdz=500., kpr=600., kdr=50., kpp=600., kdp=50., kpy=90., kdy=12., lean=0.03,
         kcx=0.7, kcy=0.7, warm=0.8, ki=0.2, wmin=0.155, ff=1.0, impx=0.118, impy=0.13, impc=0.015, kflat=120., mzf=0.042, lzf=0.7, yrate=0.8, kdel=0.15, xff=0.05, tbias=0.25)


def clip(x, a, b):
    return a if x < a else b if x > b else x


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def mm(A, B):
    return [[A[i][0] * B[0][j] + A[i][1] * B[1][j] + A[i][2] * B[2][j] for j in range(3)] for i in range(3)]


def mv(A, v):
    return [A[i][0] * v[0] + A[i][1] * v[1] + A[i][2] * v[2] for i in range(3)]


def mtv(A, v):
    return [A[0][i] * v[0] + A[1][i] * v[1] + A[2][i] * v[2] for i in range(3)]


def rx(a):
    c, s = cos(a), sin(a)
    return [[1., 0., 0.], [0., c, -s], [0., s, c]]


def ry(a):
    c, s = cos(a), sin(a)
    return [[c, 0., s], [0., 1., 0.], [-s, 0., c]]


def rz(a):
    c, s = cos(a), sin(a)
    return [[c, -s, 0.], [s, c, 0.], [0., 0., 1.]]


def rpy(r, p, y):
    return mm(rz(y), mm(ry(p), rx(r)))


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def leg_fk(R, q, side):
    """World-frame geometry relative to the pelvis origin."""
    hip = mv(R, [0., side * HIPY, HIPZ])
    R0 = mm(R, rz(q[0]))
    R1 = mm(R0, rx(q[1]))
    R2 = mm(R1, ry(q[2]))
    R3 = mm(R2, ry(q[3]))
    R4 = mm(R3, ry(q[4]))
    R5 = mm(R4, rx(q[5]))
    col = lambda M, j: [M[0][j], M[1][j], M[2][j]]
    knee = [hip[i] - L1 * R2[i][2] for i in range(3)]
    ank = [knee[i] - L2 * R3[i][2] for i in range(3)]
    ay = col(R2, 1)
    axes = [col(R, 2), col(R0, 0), ay, ay, ay, col(R4, 0)]
    pts = [hip, hip, hip, knee, ank, ank]
    cth = [hip[i] - 0.18 * R2[i][2] for i in range(3)]
    csh = [knee[i] - 0.18 * R3[i][2] for i in range(3)]
    cft = [ank[i] + 0.035 * R5[i][0] - 0.03 * R5[i][2] for i in range(3)]
    return dict(hip=hip, knee=knee, ank=ank, axes=axes, pts=pts, cth=cth, csh=csh, cft=cft, Rf=R5)


def leg_ik(R, tgt, Rfw, side):
    """tgt: ankle relative to pelvis in world axes; Rfw: foot orientation in world."""
    d = mtv(R, tgt)
    d = [d[0], d[1] - side * HIPY, d[2] - HIPZ]
    Rf = [[sum(R[k][i] * Rfw[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    r = mtv(Rf, [-d[0], -d[1], -d[2]])
    D = sqrt(r[0] ** 2 + r[1] ** 2 + r[2] ** 2)
    Dm = clip(D, 0.30, 0.797)
    q5 = atan2(r[1], r[2])
    q3 = math.pi - acos(clip((L1 * L1 + L2 * L2 - Dm * Dm) / (2 * L1 * L2), -1, 1))
    q4 = atan2(-L1 * sin(q3), L2 + L1 * cos(q3)) - atan2(r[0], sqrt(r[1] ** 2 + r[2] ** 2))
    H = mm(mm(Rf, rx(-q5)), ry(-q4 - q3))
    q1 = asin(clip(H[2][1], -1, 1))
    q0 = atan2(-H[0][1], H[1][1])
    q2 = atan2(-H[2][0], H[2][2])
    return [q0, q1, q2, q3, q4, q5]


JI = (0.09, 0.18, 0.20, 0.14, 0.09, 0.085)   # armature plus the links' own inertia
FIRST = (0, 0, 0, 1, 2, 2)
COMS = (('cth', MTH), ('csh', MSH), ('cft', MF))


class Controller:
    def __init__(self):
        self.reader = Reader()
        self.p = dict(P)
        self.note = []
        self.fz_i = 0.0
        self.off = [0., 0.]
        self.bias = [0., 0.]
        self.lx = 0.
        self.te = 0.92 * self.p['T']
        self.delta = [[0., 0.], [0., 0.]]
        self.xip = None
        self.ly = [0., 0.]
        self.reset(None)

    def reset(self, s):
        self.on = False
        self.st = 0
        self.nstep = 0
        self.vc = 0.0
        self.tb = 0.0
        self.vf = [0., 0., 0.]
        self.liftoff = None
        self.fz_i = 0.0
        self.veli = [0., 0.]
        self.wide = 0.
        self.vavg = 0.
        self.verr = [0., 0., 0]
        self.pred = self.cur = self.res = self.xip = None

    def act(self, s):
        try:
            return self.act0(s)
        except Exception as e:
            self.note = 'EXC ' + repr(e) + ' ' + repr(s)
            return [0.0] * 12

    def act0(self, s):
        s = self.reader.read(s)
        if s is None:
            return None
        if s['status'] != 'ok':
            self.on = False
            return [0.0] * 12
        if not self.on:
            self.reset(s)
            self.on = True
            self.ydes = s['yaw']
            self.vf = [s['vx'], s['vy'], s['vz']]
            self.yf = s['yaw']
            self.t0 = s['t']
        return self.walk(s)

    def switch(self, s, legs):
        self.pred = getattr(self, 'cur', None)
        self.te += 0.1 * (clip(self.tb, 0.8 * self.p['T'], 1.05 * self.p['T']) - self.te)
        self.res = None
        if self.xip and self.nstep > 1:
            x0, x1, tb, st, om = self.xil
            if tb - self.xip[2] > 0.1:
                k = self.p['kdel'] / (exp(om * (tb - self.xip[2])) - 1)
                d = self.delta[st]
                d[0] = clip(d[0] + k * clip(x0 - self.xip[0], -.08, .08), -0.02, 0.02)
                d[1] = clip(d[1] + k * clip(x1 - self.xip[1], -.08, .08), -0.05, 0.05)
                self.delta[1 - st][1] = d[1]
        self.xip = None
        self.st = 1 - self.st
        self.tb = 0.0
        self.nstep += 1
        self.liftoff = None

    def walk(self, s):
        P = self.p
        dt = 0.002
        t = (s['t'] - self.t0) * dt
        roll, pitch, yaw = s['roll'] - self.bias[0], s['pitch'] - self.bias[1], s['yaw']
        R = rpy(roll, pitch, yaw)
        q, dq = s['q'], s['dq']
        a = 0.35
        self.vf = [v + a * (n - v) for v, n in zip(self.vf, (s['vx'], s['vy'], s['vz']))]
        vx, vy, vz = self.vf
        w = [s['wx'], s['wy'], s['wz']]
        legs = [leg_fk(R, q[:6], 1), leg_fk(R, q[6:], -1)]
        Tt = P['T']
        con = s['contact']
        self.tb += dt
        if t > P['warm']:
            sw = 1 - self.st
            if (self.tb > 0.6 * Tt and con[sw]) or (self.tb > Tt + 0.12 and con[sw]):
                self.switch(s, legs)
        else:
            self.tb = 0.0
        st, sw = self.st, 1 - self.st
        sd = 1 if st == 0 else -1           # stance side
        A, B = legs[st], legs[sw]
        # the sole of a loaded foot lies flat, so any tilt it seems to have is an error of the tilt sensor
        if con[st] and (t <= P['warm'] or 0.05 < self.tb < 0.75 * self.te):
            f = A['Rf']
            c, k = cos(yaw), sin(yaw)
            ty = asin(clip(c * f[0][2] + k * f[1][2], -1, 1))
            tx = -asin(clip(-k * f[0][2] + c * f[1][2], -1, 1))
            if abs(tx) < 0.3 and abs(ty) < 0.3:
                self.bias[0] = clip(self.bias[0] + dt / P['tbias'] * tx, -0.35, 0.35)
                self.bias[1] = clip(self.bias[1] + dt / P['tbias'] * ty, -0.35, 0.35)
        # centre of mass relative to pelvis
        com = [MT * P['torso'] * R[i][2] for i in range(3)]
        for L in legs:
            for i in range(3):
                com[i] += MTH * L['cth'][i] + MSH * L['csh'][i] + MF * L['cft'][i]
        com = [c / MTOT for c in com]
        # direction and speed
        gx, gy = s['goal'][0] - s['x'], s['goal'][1] - s['y']
        gd = max(1e-3, sqrt(gx * gx + gy * gy))
        gdir = atan2(gy, gx)
        dy = wrap(gdir - self.ydes)
        self.ydes = wrap(self.ydes + clip(1.5 * dy, -P['yrate'], P['yrate']) * dt * clip(1.0 - 6. * self.wide, 0.1, 1.))
        yerr = wrap(gdir - yaw)
        vt = P['vmax'] * clip(1.25 - 0.9 * abs(yerr), 0.3, 1.0)
        if t < P['warm'] + 0.3:
            vt = 0.
        vt *= clip(1.1 - 4. * self.wide, 0.4, 1.)
        self.vc += clip(vt - self.vc, -1.5 * dt, P['acc'] * dt)
        cg, sg = cos(gdir), sin(gdir)
        cy, sy = cos(self.ydes), sin(self.ydes)
        vdx, vdy = self.vc * cy, self.vc * sy
        self.vavg += dt / 0.4 * (cos(self.ydes) * vx + sin(self.ydes) * vy - self.vavg)
        zp = P['zp'] - 0.015 * clip(self.vavg, 0., 1.9) ** 2 if t > 0.3 else 0.9
        h = zp + 0.12
        om = sqrt(G / h)
        # --- vertical force
        ez = zp - s['z']
        if not (con[0] or con[1]):
            self.fz_i *= 0.99
        else:
            self.fz_i = clip(self.fz_i + 600. * ez * dt, -100., 250.)
        Fz = clip(MTOT * G + self.fz_i + P['kpz'] * ez - P['kdz'] * vz, 100., 1300.)
        # --- torso moments (in heading frame, then world)
        cyw, syw = cos(yaw), sin(yaw)
        pd = P['lean'] * self.vc
        Mx = clip(P['kpr'] * (0 - roll) - P['kdr'] * w[0], -140, 140)
        My = clip(P['kpp'] * (pd - pitch) - P['kdp'] * w[1], -160, 160)
        Mz = clip(P['kpy'] * wrap(self.ydes - yaw) - P['kdy'] * (w[2]), -50, 50)
        tau = [0.0] * 12
        Te = self.te
        eT = exp(om * Te)
        Lx = self.vc * Te
        bx = (Lx + P['impx'] * 1.2 * self.vc) / (eT - 1)
        by = (P['width'] + 0.04) / (1 + eT)
        # work in the desired-heading frame, relative to stance foot centre of pressure
        cop0 = P['cop0']
        fw = A['Rf']
        px = A['ank'][0] + cop0 * fw[0][0]
        py = A['ank'][1] + cop0 * fw[1][0]
        dx, dyy = com[0] - px, com[1] - py
        cx_, cy_ = cy * dx + sy * dyy, -sy * dx + cy * dyy
        vfx, vfy = cy * vx + sy * vy, -sy * vx + cy * vy
        dl = self.delta[st]
        cx_ += dl[0]
        cy_ += dl[1]
        xi = [cx_ + vfx / om, cy_ + vfy / om]
        if t <= P['warm']:
            # both feet: hold the middle
            ca = [0., 0.]
            mid = [0.5 * (A['ank'][i] + B['ank'][i]) for i in range(2)]
            dx, dyy = com[0] + vx / om - mid[0], com[1] + vy / om - mid[1]
            ex = cyw * dx + syw * dyy - 0.03
            ey = -syw * dx + cyw * dyy
            cpx = clip(cop0 + 1.6 * ex, -0.05, 0.12)
            share = clip(0.5 + sd * 1.6 * ey / 0.21, 0.1, 0.9)
            self.support(tau, legs[st], st, com, Fz * share, Mx * .5, My * .5, Mz * .5, cpx, 0., yaw, w)
            self.support(tau, legs[sw], sw, com, Fz * (1 - share), Mx * .5, My * .5, Mz * .5, cpx, 0., yaw, w)
            return self.out(tau, s)
        tl = max(Te - self.tb, 0.0)
        e = exp(om * tl)
        # foot pressure correction toward the nominal capture point
        nomx, nomy = bx * eT, -sd * by * eT
        ex = xi[0] * e - nomx
        ey = xi[1] * e - nomy
        g = 1 - exp(-om * max(tl, 0.08))
        cpx = clip(P['kcx'] * ex, -0.045, 0.05)
        cpy = clip(P['kcy'] * ey, -0.028, 0.028)
        # unseen shift of the mass centre: how the capture point ran against the model during this step
        if self.tb < 0.08:
            self.xip = None
        elif self.xip is None:
            self.xip = [xi[0], xi[1], self.tb]
        else:
            self.xip[0] += om * dt * (self.xip[0] - cpx)
            self.xip[1] += om * dt * (self.xip[1] - cpy)
        self.xil = (xi[0], xi[1], self.tb, st, om)
        # predicted capture point at landing with this pressure
        xe = [xi[0] * e - cpx * (e - 1), xi[1] * e - cpy * (e - 1)]
        if self.pred and self.res is None and self.tb >= 0.06:
            # where the capture point really was after the landing, against the prediction made just before
            em = exp(-om * self.tb)
            m = [self.stp[0] + xi[0] * em, self.stp[1] + xi[1] * em] if 0 else [xi[0] * em, xi[1] * em]
            wx, wy = px + s['x'], py + s['y']
            gx0 = cy * wx + sy * wy + m[0]
            gy0 = -sy * wx + cy * wy + m[1]
            p0 = self.pred
            self.res = [gx0 - (cy * p0[0] + sy * p0[1]), gy0 - (-sy * p0[0] + cy * p0[1])]
            dxr = clip(self.res[0] - p0[5], -.1, .1)
            dyr = clip(self.res[1] - p0[6], -.1, .1)
            self.lx = clip(self.lx + 0.2 * dxr, -0.12, 0.12)
            self.ly[p0[7]] = clip(self.ly[p0[7]] + 0.2 * dyr, -0.07, 0.07)
            self.steps = (getattr(self, 'steps', []) + [[self.nstep, st] + [round(v, 3) for v in (p0[4], p0[2], p0[3], self.res[0], self.res[1], self.vc, m[0], m[1], self.lx, self.ly[0], self.ly[1], vfx, yaw, self.bias[0], self.bias[1], self.delta[0][0], self.delta[0][1], self.delta[1][0], self.delta[1][1])]])[-4:]
        # slow learning of placement offsets from mean speed error
        self.veli = [self.veli[0] + (vfx - self.vc) * dt, self.veli[1] + vfy * dt]
        if self.nstep >= 8:
            self.off[0] = clip(self.off[0] + P['ki'] * (vfx - self.vc) * dt, -0.10, 0.15)
        # speed at landing, part of which the impact takes away
        lvx = om * (xe[0] - self.comend(cx_, vfx, om, tl, cpx))
        lvy = om * (xe[1] - self.comend(cy_, vfy, om, tl, cpy))
        self.cur = [px + s['x'] + cy * xe[0] - sy * xe[1], py + s['y'] + sy * xe[0] + cy * xe[1], lvx, lvy, self.tb]
        # what the landing does to the capture point: learned from the steps so far
        rx_ = -P['impx'] * lvx + self.lx
        ry_ = -P['impy'] * lvy + sd * P['impc'] + self.ly[st]
        self.cur += [rx_, ry_, st]
        fx = xe[0] + rx_ - bx + self.off[0] + P['xff'] * self.vc + 0.15 * clip(self.vavg - 1.2 * self.vc - 0.05, 0., 1.)
        fy = xe[1] + ry_ - sd * by + self.off[1]
        self.wide += dt / 0.4 * (max(0., abs(fy) - 0.30) - self.wide)
        fx = clip(fx, -0.55, 0.75)
        fy = -sd * clip(-sd * fy, P['wmin'], 0.55)
        # target ankle (relative to pelvis now, world axes; the pelvis moves with v)
        tx = px + cy * fx - sy * fy - cop0 * cy
        ty = py + sy * fx + cy * fy - cop0 * sy
        # --- swing leg
        if self.liftoff is None:
            self.liftoff = [B['ank'][0] + s['x'], B['ank'][1] + s['y'], B['ank'][2] + s['z'], ]
            f = B['Rf']
            self.lp = asin(clip(-f[2][0], -1, 1))
            self.lyaw = atan2(f[1][0], f[0][0])
        qd = []
        HH = 0.008
        kin = []
        for k in (-1, 0, 1):
            dk = k * HH
            tb = max(self.tb + dk, 0.)
            u = clip(tb / (Tt * 0.93), 0, 1)
            m = u * u * u * (10 - 15 * u + 6 * u * u)
            X = self.liftoff[0] + (tx + s['x'] - self.liftoff[0]) * m
            Y = self.liftoff[1] + (ty + s['y'] - self.liftoff[1]) * m
            u2 = clip(tb / Tt, 0, 1)
            zt = SOLE - 0.005
            Z = self.liftoff[2] * (1 - m) + zt * m + P['lift'] * 16 * (u2 * (1 - u2)) ** 2
            if tb > Tt:
                Z -= 0.5 * (tb - Tt)
            fyaw = self.lyaw + wrap(self.ydes + clip(1.5 * wrap(gdir - self.ydes), -.2, .2) - self.lyaw) * m
            fp = self.lp * (1 - m) - 0.05 * self.vc * m * (1 - u2)
            Rw = mm(rz(fyaw), ry(fp))
            if k:
                Rk = rpy(roll + w[0] * dk, pitch + w[1] * dk, yaw + w[2] * dk)
            else:
                Rk = R
                aerr = [B['ank'][0] + s['x'] - X, B['ank'][1] + s['y'] - Y]
                Z0 = Z
            qk = leg_ik(Rk, [X - s['x'] - dk * vx, Y - s['y'] - dk * vy, Z - s['z'] - dk * vz], Rw, -sd)
            qd.append(qk)
            L = leg_fk(Rk, qk, -sd)
            kin.append([L['cth'], L['csh'], L['cft']])
        acc = [[clip((kin[2][b][i] - 2 * kin[1][b][i] + kin[0][b][i]) / (HH * HH), -90, 90) for i in range(3)] for b in range(3)]
        KP = (250., 800., 900., 650., 200., 130.)
        KD = (7., 32., 36., 18., 4., 3.)
        o = 6 * sw
        react = [0., 0., 0.]
        for j in range(6):
            qt = clip(qd[1][j], QLO[j] + .02, QHI[j] - .02)
            v = clip((qd[2][j] - qd[0][j]) / (2 * HH), -14, 14)
            qa = clip((qd[2][j] - 2 * qd[1][j] + qd[0][j]) / (HH * HH), -250, 250)
            ff = JI[j] * qa
            aa, pp = B['axes'][j], B['pts'][j]
            for b in range(FIRST[j], 3):
                c, ac = COMS[b]
                m = cross([B[c][i] - pp[i] for i in range(3)], acc[b])
                ff += ac * (aa[0] * m[0] + aa[1] * m[1] + aa[2] * m[2])
            pdj = KP[j] * (qt - q[o + j]) + KD[j] * (v - dq[o + j]) + P['ff'] * ff
            pdj = clip(pdj, -TMAX[j], TMAX[j])
            tau[o + j] = pdj + 1.8 * dq[o + j]
            if j < 3:
                for i in range(3):
                    react[i] += pdj * B['axes'][j][i]
        self.grav(tau, B, sw)
        # torso reaction to the swing hip
        Rh = [cyw * react[0] + syw * react[1], -syw * react[0] + cyw * react[1]]
        ramp = clip(self.tb / 0.03, 0.3, 1.)
        lz = 0.
        for b in range(3):
            c, ac = COMS[b]
            lz += ac * ((B[c][0] - com[0]) * acc[b][1] - (B[c][1] - com[1]) * acc[b][0])
        self.support(tau, A, st, com, Fz, Mx + 0.8 * Rh[0], My + 0.8 * Rh[1], Mz + P['lzf'] * lz, cop0 + cpx, cpy, yaw, w)
        i5 = 6 * st
        fr, fpt = A['Rf'][2][1], -A['Rf'][2][0]
        tau[i5 + 5] -= clip(P['kflat'] * fr + 2.0 * dq[i5 + 5], -25, 25)
        if self.tb < 0.6 * Tt:
            tau[i5 + 4] -= clip(P['kflat'] * fpt + 2.0 * (dq[i5 + 2] + dq[i5 + 3] + dq[i5 + 4]), -30, 30)
        self.dbg = [st, self.nstep, self.tb, self.vc, vfx, vfy, fx, fy, ex, ey, self.off[0], self.off[1], self.fz_i, yaw, w[2], lz, con[0], con[1], cy*aerr[0]+sy*aerr[1], -sy*aerr[0]+cy*aerr[1], Z0, B['ank'][2]+s['z'], A['ank'][2]+s['z'], A['Rf'][2][0], A['Rf'][2][1], self.fc[0], self.fc[1], self.fc[2], w[2] + dq[6 * st], atan2(A['Rf'][1][0], A['Rf'][0][0]), self.ydes, q[6 * st], cpx]
        return self.out(tau, s)

    @staticmethod
    def comend(x, v, om, t, c):
        return c + (x - c) * math.cosh(om * t) + v / om * math.sinh(om * t)

    def grav(self, tau, L, i0):
        for j in range(6):
            m = 0.
            for c, mass, last in ((L['cth'], MTH, 2), (L['csh'], MSH, 3), (L['cft'], MF, 5)):
                if j <= last:
                    p, a = L['pts'][j], L['axes'][j]
                    rxx, ryy = c[0] - p[0], c[1] - p[1]
                    # torque of weight about axis: a . (r x (0,0,-mg))
                    m += mass * G * (-a[0] * ryy + a[1] * rxx)
            tau[6 * i0 + j] -= m

    def support(self, tau, L, i0, com, Fz, Mx, My, Mz, cpx, cpy, yaw, w):
        """Stance leg torques for a wanted vertical force, moment about the centre of mass and pressure point."""
        cyw, syw = cos(yaw), sin(yaw)
        rw = [L['ank'][i] - com[i] for i in range(3)]
        r = [cyw * rw[0] + syw * rw[1], -syw * rw[0] + cyw * rw[1], rw[2]]
        # pressure point relative to ankle -> ankle moments (sole is 0.06 lower)
        rs = [r[0] + cpx, r[1] + cpy, r[2] - SOLE]
        Fx = (My + rs[0] * Fz) / rs[2]
        Fy = (rs[1] * Fz - Mx) / rs[2]
        lim = self.mu * Fz if hasattr(self, 'mu') else 0.7 * Fz
        Fx = clip(Fx, -lim, lim)
        Fy = clip(Fy, -lim, lim)
        mz = clip(Mz - (rs[0] * Fy - rs[1] * Fx), -self.p['mzf'] * Fz, self.p['mzf'] * Fz)
        self.fc = [mz / Fz, Fx / Fz, Fy / Fz]
        F = [cyw * Fx - syw * Fy, syw * Fx + cyw * Fy, Fz]
        cp = [L['ank'][0] + cyw * cpx - syw * cpy, L['ank'][1] + syw * cpx + cyw * cpy, L['ank'][2] - SOLE]
        for j in range(6):
            p, a = L['pts'][j], L['axes'][j]
            m = cross([cp[0] - p[0], cp[1] - p[1], cp[2] - p[2]], F)
            tau[6 * i0 + j] = -(a[0] * m[0] + a[1] * m[1] + a[2] * (m[2] + mz))
        self.grav(tau, L, i0)

    def out(self, tau, s):
        q, dq = s['q'], s['dq']
        u = []
        for j in range(12):
            t = tau[j]
            if q[j] < QLO[j] + 0.03:
                t += 300 * (QLO[j] + 0.03 - q[j])
            elif q[j] > QHI[j] - 0.03:
                t -= 300 * (q[j] - QHI[j] + 0.03)
            u.append(clip(t / TMAX[j], -1., 1.))
        if s['t'] % 5 == 0 and hasattr(self, 'dbg'):
            self.hist = (getattr(self, 'hist', []) + [[round(v, 3) for v in self.dbg + [s['z'], s['roll'], s['pitch']]]])[-10:]
            self.note = str(self.hist) + '|' + str(getattr(self, 'steps', []))
        return u
