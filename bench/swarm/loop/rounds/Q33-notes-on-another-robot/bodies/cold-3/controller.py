import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from adapter import Adapter
from math import sin, cos, atan2, sqrt, exp, hypot, acos, pi

G = 9.81
A, B = 0.48, 0.36
MT, MTH, MSH, MF = 41.6, 6.1, 4.1, 1.6
MTOT = MT + 2 * (MTH + MSH + MF)
TMAX = (60., 95., 240., 240., 190., 120.)  # ankle roll, ankle pitch, knee, hip pitch, hip roll, hip yaw

P = dict(kiv=0.5, hv=0.04, vsmin=0.45, vsd=1.0, vsu=0.03, v=1.15, T=0.36, h=0.895, W=0.15, lift=0.07, tcom=0.20, pitch=0.04,
         kph=5000., kdh=600., kpt=500., kdt=50., kpr=500., kdr=50., kpy=250., kdy=20.,
         kcop=1.0, kD=160., kb=0.006, mx=5.3, mb=0.6, reacz=1.0, kfd=0.0, kfp=0.0, ccop=0.2, kpyf=0., mz=4.5, kih=8000., react=0.55, mzmax=45., lymax=220., yawrate=1.2, acc=0.5)


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def add(a, b, s=1.0):
    return (a[0]+s*b[0], a[1]+s*b[1], a[2]+s*b[2])


def wrap(a):
    return (a + pi) % (2*pi) - pi


# matrices are kept as three column vectors (ex, ey, ez) in world axes
def rotx(M, a):
    c, s = cos(a), sin(a)
    x, y, z = M
    return (x, (c*y[0]+s*z[0], c*y[1]+s*z[1], c*y[2]+s*z[2]), (c*z[0]-s*y[0], c*z[1]-s*y[1], c*z[2]-s*y[2]))


def roty(M, a):
    c, s = cos(a), sin(a)
    x, y, z = M
    return ((c*x[0]-s*z[0], c*x[1]-s*z[1], c*x[2]-s*z[2]), y, (c*z[0]+s*x[0], c*z[1]+s*x[1], c*z[2]+s*x[2]))


def rotz(M, a):
    c, s = cos(a), sin(a)
    x, y, z = M
    return ((c*x[0]+s*y[0], c*x[1]+s*y[1], c*x[2]+s*y[2]), (c*y[0]-s*x[0], c*y[1]-s*x[1], c*y[2]-s*x[2]), z)


I3 = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))


class Leg:
    """Forward kinematics relative to the pelvis point, in world axes. Index as in q: 0 ankle roll .. 5 hip yaw."""

    def __init__(self, side):
        self.side = side  # +1 left, -1 right

    def fk(self, R, q, dq):
        hip = add((R[1][0]*0.105*self.side, R[1][1]*0.105*self.side, R[1][2]*0.105*self.side), R[2], -0.05)
        R1 = rotz(R, q[5])
        R2 = rotx(R1, q[4])
        R3 = roty(R2, q[3])
        knee = add(hip, R3[2], -A)
        R4 = roty(R3, q[2])
        ank = add(knee, R4[2], -B)
        R5 = roty(R4, q[1])
        R6 = rotx(R5, q[0])
        self.hip, self.knee, self.ank, self.Rf = hip, knee, ank, R6
        self.ax = (R5[0], R4[1], R3[1], R2[1], R1[0], R[2])
        self.pj = (ank, ank, knee, hip, hip, hip)
        cth = add(hip, R3[2], -A*0.45)
        csh = add(knee, R4[2], -B*0.45)
        cf = add(add(ank, R6[2], -0.035), R6[0], 0.02)
        m2 = MSH+MF
        c2 = tuple((MSH*csh[i]+MF*cf[i])/m2 for i in range(3))
        m3 = m2+MTH
        c3 = tuple((m2*c2[i]+MTH*cth[i])/m3 for i in range(3))
        self.m, self.c = m3, c3
        self.cd = ((MF, cf), (MF, cf), (m2, c2), (m3, c3), (m3, c3), (m3, c3))
        # momentum and ankle speed relative to a pelvis that does not turn
        mv = (0., 0., 0.)
        va = (0., 0., 0.)
        for j in range(6):
            a = self.ax[j]
            m, c = self.cd[j]
            mv = add(mv, cross(a, add(c, self.pj[j], -1)), m*dq[j])
            if j > 1:
                va = add(va, cross(a, add(ank, self.pj[j], -1)), dq[j])
        self.mv, self.va = mv, va

    def grav(self, j):
        m, c = self.cd[j]
        d = add(c, self.pj[j], -1)
        # torque that holds the distal links against gravity
        return -dot(self.ax[j], (-d[1]*m*G, d[0]*m*G, 0.))


class Controller:
    def __init__(self):
        self.p = dict(P)
        self.ad = Adapter()
        self.bp = self.br = 0.0
        self.vs = 1.0
        self.ap = None
        self.nj = 0
        self.good = [(0.0, 0.0), (0.0, 0.0)]  # tilt error that held while walking well, newest last
        self.D = [0.0, 0.0]
        self.kg = [1.0, 1.0]
        self.isdown = False
        self.slip = 0.0
        self.std = True
        self.tick = -1
        self.msgn = 0
        self.msg = ''
        self.out = [0.0]*12
        self.legs = {0: Leg(1), 1: Leg(-1)}  # 0 left, 1 right, as in contact
        self.note = []
        self.reset()

    def reset(self):
        self.t0 = None
        self.vh = 0.0
        self.D0 = 0.0
        self.fi = 0.0
        self.rby = 0.0
        self.yef = 0.0

    def begin(self, s, t):
        self.t0 = t
        self.st = 1
        self.ts = t
        self.vcmd = 0.0
        self.yawd = s['yaw']
        self.first = 2
        self.lift0 = None
        self.qprev = None
        self.dqd = [0.]*6
        self.nstep = 0
        self.vx_i = 0.15
        self.tgt = None
        self.last_T = 0

    def act(self, s):
        self.tick += 1
        msg = None
        try:
            if self.std and 'status' in s and 'q' in s and 'goal' in s and len(s['q']) == 12:
                self.ad.last = s
                self.tick = s['t']
            else:
                new = self.std
                self.std = False
                s = self.ad.read(s, self.tick)
                self.ad.last = s
                if new:
                    msg = self.ad.info
            out = self.act1(s)
        except Exception as e:
            msg = repr(e)+' '+repr(s)[:900]
            out = self.out
        if msg:
            self.msg = msg
            self.msgn = 60
        if self.msgn > 0:
            self.msgn -= 1
            self.note = self.msg
        self.out = out
        return out

    def act1(self, s):
        if s['status'] != 'ok':
            self.reset()
            self.note = []
            if not self.isdown:
                self.isdown = True
                self.bp, self.br = self.good[0]
                self.D = [0.5*a for a in self.D]
                self.ap = None
                self.vs = max(0.5, self.vs-0.1)
            return [0.0]*12
        self.isdown = False
        t = s['t']/500.0
        if self.t0 is None:
            self.begin(s, t)
        return self.walk(s, t)

    def walk(self, s, t):
        p = self.p
        # a step in the angles that the rates do not explain is a sensor fault, not motion
        a_ = (s['roll'], s['pitch'], s['yaw'])
        if self.ap and s['t']-self.ap[1] == 1:
            o = self.ap[0]
            j = [wrap(a_[0]-o[0])-0.002*s['wx'], a_[1]-o[1]-0.002*s['wy']]
            if abs(j[0]) > 0.035 or abs(j[1]) > 0.035:
                self.br += clamp(j[0], -0.3, 0.3)
                self.bp += clamp(j[1], -0.3, 0.3)
                self.nj += 1
                self.good = [(g[0]+clamp(j[1], -0.3, 0.3), g[1]+clamp(j[0], -0.3, 0.3)) for g in self.good]
        self.ap = (a_, s['t'])
        roll, pitch, yaw = s['roll']-self.br, s['pitch']-self.bp, s['yaw']
        w = (s['wx'], s['wy'], s['wz'])
        q, dq = s['q'], s['dq']
        R = rotx(roty(rotz(I3, yaw), pitch), roll)
        ww = tuple(R[0][i]*w[0]+R[1][i]*w[1]+R[2][i]*w[2] for i in range(3))
        pos = (s['x'], s['y'], s['z'])
        vel = (s['vx'], s['vy'], s['vz'])
        qs = {1: [float(a) for a in q[0:6]], 0: [float(a) for a in q[6:12]]}
        dqs = {1: [float(a) for a in dq[0:6]], 0: [float(a) for a in dq[6:12]]}
        for i in (0, 1):
            self.legs[i].fk(R, qs[i], dqs[i])
        L0, L1 = self.legs[0], self.legs[1]
        # a stance foot is flat on the floor: what is left over is a tilt error of the sensor
        tau = t-self.ts
        if s['t'] % 500 == 0 and self.slip < 0.05 and self.nstep > 5:
            self.good = [self.good[1], (self.bp, self.br)]
        if 0.08 < tau < 0.26 and abs(roll) < 0.35 and abs(pitch) < 0.4 and s['contact'][self.st] and not s['contact'][1-self.st]:
            z = self.legs[self.st].Rf[2]
            c, k = cos(yaw), sin(yaw)
            self.bp = clamp(self.bp+p['kb']*clamp(c*z[0]+k*z[1], -0.12, 0.12), -0.3, 0.3)
            self.br = clamp(self.br+p['kb']*clamp(k*z[0]-c*z[1], -0.12, 0.12), -0.3, 0.3)
        ct = add((0., 0., 0.), R[2], p['tcom'])
        com = tuple((MT*ct[i]+L0.m*L0.c[i]+L1.m*L1.c[i])/MTOT for i in range(3))  # relative to pelvis
        wc = cross(ww, com)
        cv = tuple(vel[i]+wc[i]+(L0.mv[i]+L1.mv[i])/MTOT for i in range(3))

        # --- where to go
        gx, gy = s['goal'][0]-pos[0], s['goal'][1]-pos[1]
        brg = atan2(gy, gx)
        err = wrap(brg-self.yawd)
        self.yawd = wrap(self.yawd+clamp(err, -p['yawrate']*0.002, p['yawrate']*0.002))
        d = wrap(self.yawd-yaw)
        if abs(d) > 0.5:
            self.yawd = wrap(yaw+clamp(d, -0.5, 0.5))
        vt = p['v']*self.vs*(1-clamp(self.fi-30, 0, 200)/1200)*clamp(1.15-abs(wrap(brg-yaw))*0.6, 0.35, 1.0)
        self.vcmd += clamp(vt-self.vcmd, -0.002*1.0, 0.002*p['acc'])
        T = p['T']
        if self.first:
            T = 0.26 if self.first == 2 else 0.30
        om = sqrt(G/(pos[2]+com[2]))
        tau = t-self.ts
        st, sw = self.st, 1-self.st
        # --- switch of stance
        c = s['contact']
        if (tau > 0.6*T and c[sw]) or tau > 1.5*T:
            self.last_T = tau
            self.st, self.ts = sw, t
            st, sw = self.st, 1-self.st
            tau = 0.0
            self.first = max(0, self.first-1)
            self.lift0 = None
            self.nstep += 1
        S, F = self.legs[st], self.legs[sw]
        w_ = cross(ww, S.ank)
        sv = hypot(vel[0]+w_[0]+S.va[0], vel[1]+w_[1]+S.va[1])
        sw_ = abs(w[2]+dqs[st][5])
        if 0.05 < tau < 0.3 and c[st] and (sv > 0.4 or sw_ > 5.0):
            self.vs = max(p['vsmin'], self.vs-0.002*p['vsd'])
            self.slip = min(1.0, self.slip+0.01)
        else:
            self.vs = min(1.0, self.vs+0.002*p['vsu'])
            self.slip = max(0.0, self.slip-0.002*0.3)
        side = F.side  # side the swing leg is on
        if self.lift0 is None:
            self.lift0 = tuple(pos[i]+F.ank[i] for i in range(3))
            self.tgt = None
            self.qprev = None
        rem = max(T-tau, 0.0)
        cy, sy = cos(self.yawd), sin(self.yawd)

        def tob(x, y):
            return cy*x+sy*y, -sy*x+cy*y
        # DCM relative to the middle of the stance foot, body heading frame
        fo = add(S.ank, S.Rf[0], 0.02)
        kL = p['react']*p['mx']*0.8/(MTOT*0.87)
        cv = (cv[0]-kL*(F.va[0]+vel[0]), cv[1]-0.7*kL*(F.va[1]+vel[1]), cv[2])
        xi = tob(com[0]+cv[0]/om-fo[0], com[1]+cv[1]/om-fo[1])
        vb = tob(cv[0], cv[1])
        vdx, vdy = tob(self.vcmd*cos(brg), self.vcmd*sin(brg))
        vdy = clamp(vdy, -0.3, 0.3)
        # slow integral on the forward speed
        if not self.first:
            self.vx_i = clamp(self.vx_i+0.002*p['kiv']*(vdx-vb[0]), -0.3, 0.9)
        vdx += self.vx_i*min(1.0, self.vcmd)
        h = p['h']-p['hv']*clamp(self.vcmd-1.0, 0, 1)
        e = exp(om*T)
        bx = vdx*T/(e-1)
        by = vdy*T/(e-1)
        wy = p['W']/(e+1)
        # --- ankle: steer the DCM with the pressure point
        er = exp(om*tau)
        # stance foot is on side -side; the body is on the side of the swing leg
        refx, refy = bx*er, by*er+side*wy*er
        copx = clamp(0.3*p['kcop']*(xi[0]-refx)-p['ccop']*self.rby/640., -0.04, 0.06)
        copy = clamp(p['kcop']*(xi[1]-refy), -0.03, 0.03)
        # --- foot placement
        ex = exp(om*rem)
        fx = copx+(xi[0]-copx)*ex - bx
        fy = copy+(xi[1]-copy)*ex - by + side*wy
        fx = clamp(fx, -0.45, 0.72)
        fy = side*clamp(side*fy, 0.105, 0.50)
        self.fxy = (fx, fy)
        # swing foot middle -> ankle, in world
        tx = pos[0]+fo[0]+cy*(fx-0.02)-sy*fy
        ty = pos[1]+fo[1]+sy*(fx-0.02)+cy*fy
        if self.tgt is None:
            self.tgt = [tx, ty]
        k = 0.08
        self.tgt[0] += k*(tx-self.tgt[0])
        self.tgt[1] += k*(ty-self.tgt[1])
        ph = clamp(tau/(T*0.94), 0., 1.)
        mb = p['mb']
        u = (1-mb)*ph*ph*ph*(10-15*ph+6*ph*ph)+mb*ph*ph*(3-2*ph)
        l0 = self.lift0
        ax_ = l0[0]+(self.tgt[0]-l0[0])*u
        ay_ = l0[1]+(self.tgt[1]-l0[1])*u
        zg = 0.06
        ph2 = clamp(tau/T, 0., 1.)
        az_ = l0[2]+(zg-l0[2])*u + p['lift']*sin(pi*ph2)**1.0*(1.0 if ph2 < 1 else 0.)
        if tau > T:
            az_ -= 0.6*(tau-T)
        ddu = ((1-mb)*60*ph*(1-ph)*(1-2*ph)+mb*6*(1-2*ph))/(T*0.94)**2 if ph < 1 else 0.
        acf = (p['mx']*(self.tgt[0]-l0[0])*ddu, p['mx']*(self.tgt[1]-l0[1])*ddu,
               p['mz']*((zg-l0[2])*ddu-p['lift']*(pi/T)**2*sin(pi*ph2)*(1 if ph2 < 1 else 0)))
        self.ferr = tob(ax_-pos[0]-F.ank[0], ay_-pos[1]-F.ank[1])
        qd = self.ik(R, F, (ax_-pos[0], ay_-pos[1], az_-pos[2]), self.yawd-yaw, roll, pitch)
        if self.qprev is None:
            self.dqd = list(dqs[sw])
        else:
            for i in range(6):
                r = clamp((qd[i]-self.qprev[i])/0.002, -14, 14)
                self.dqd[i] += 0.15*(r-self.dqd[i])
        self.qprev = qd
        KP = (60., 60., 350., 900., 900., 150.)
        KD = (1.5, 1.5, 18., 60., 60., 5.)
        cmd = {0: [0.]*6, 1: [0.]*6}
        qq, dd = qs[sw], dqs[sw]
        rea = (0., 0., 0.)
        for j in range(6):
            pd = KP[j]*(qd[j]-qq[j])+KD[j]*(self.dqd[j]-dd[j])
            if j >= 2:
                pd += dot(F.ax[j], cross(add(F.ank, F.pj[j], -1), acf))
            cmd[sw][j] = pd+F.grav(j)
            if j >= 3:
                rea = add(rea, F.ax[j], clamp(pd, -TMAX[j], TMAX[j]))
        # --- stance leg
        self.fi = clamp(self.fi+0.002*p['kih']*(h-pos[2]), -200, 300)
        Fz = MTOT*G+self.fi+p['kph']*(h-pos[2])-p['kdh']*vel[2]
        Fz = clamp(Fz, 0.2*MTOT*G, 1.9*MTOT*G)
        if tau < 0.04:
            if tau == 0.0:
                m_ = 0.1*(self.D[0]+self.D[1])
                self.D = [self.D[0]-m_, self.D[1]-m_]
            self.vh, self.D0 = vel[2], self.D[st]
        else:
            self.vh += 0.002*(Fz/MTOT-G)
            e_ = clamp(vel[2]-self.vh, -1.5, 1.5)
            self.D[st] = clamp(self.D0-p['kD']*e_, -900, 900)
        for i in (0, 1):
            a_ = max(0.0, abs(self.D[i]-self.D[1-i])-60.0)
            self.kg[i] = 1.0+min(a_/550.0, 2.0) if self.D[i] > self.D[1-i] else 1.0
        rb = tob(rea[0], rea[1])
        self.rby = rb[1]
        Lx = p['kpr']*(0.0-roll)-p['kdr']*w[0]+0.7*p['react']*rb[0]
        Ly = p['kpt']*(p['pitch']-pitch)-p['kdt']*w[1]+p['react']*rb[1]
        ly_ = p['lymax']*(1-0.4*self.slip)
        Lx, Ly = clamp(Lx, -80, 80), clamp(Ly, -ly_, ly_)
        # pressure point relative to the com in the heading frame
        cx, cyy = tob(fo[0]-com[0], fo[1]-com[1])
        cx += copx
        cyy += copy
        cz = S.ank[2]-0.06-com[2]
        Hx = (Ly+cx*Fz)/cz
        Hy = (cyy*Fz-Lx)/cz
        lim = (0.6-0.25*self.slip)*Fz
        hh = hypot(Hx, Hy)
        if hh > lim:
            Hx, Hy = Hx*lim/hh, Hy*lim/hh
        FW = (cy*Hx-sy*Hy, sy*Hx+cy*Hy, Fz)
        cop = (fo[0]+cy*copx-sy*copy, fo[1]+sy*copx+cy*copy, S.ank[2]-0.06)
        qq, dd = qs[st], dqs[st]
        ye = wrap(self.yawd-yaw)
        self.yef += 0.002/0.35*(ye-self.yef)
        Mz = p['kpy']*ye+p['kpyf']*self.yef-p['kdy']*w[2]+p['reacz']*rea[2]
        Mz = clamp(Mz-((cop[0]-com[0])*FW[1]-(cop[1]-com[1])*FW[0]), -p['mzmax'], p['mzmax'])
        if tau < 0.03:
            self.fy0 = yaw+qq[5]
        Mz = Mz+(p['kfd']+3.0*self.slip)*(w[2]+dd[5])+p['kfp']*wrap(yaw+qq[5]-self.fy0)
        self.mz = Mz
        for j in range(6):
            m = cross(add(cop, S.pj[j], -1), FW)
            m = (m[0], m[1], m[2]+Mz)
            cmd[st][j] = -dot(S.ax[j], m)+S.grav(j)
        cmd[st][0] -= 1.0*dd[0]
        cmd[st][1] -= 1.0*dd[1]
        if qq[2] < 0.12:
            cmd[st][2] += 500*(0.12-qq[2])-8*min(dd[2], 0)
        cmd[0][2] *= self.kg[0]
        cmd[1][2] *= self.kg[1]
        out = [clamp(cmd[1][j]/TMAX[j], -1, 1) for j in range(6)]+[clamp(cmd[0][j]/TMAX[j], -1, 1) for j in range(6)]
        self.out = out
        if True:
            r3 = lambda a: round(a, 3)
            self.note = [st, r3(tau), r3(self.last_T), self.nstep, r3(vb[0]), r3(vb[1]), r3(xi[0]), r3(xi[1]), r3(refx), r3(refy),
                         r3(fx), r3(fy), r3(self.vcmd), r3(Fz), r3(Lx), r3(Ly), r3(pos[2]+S.ank[2]), r3(pos[2]+F.ank[2]), r3(az_), 'e', r3(self.ferr[0]), r3(self.ferr[1]), r3(vel[2]), r3(self.fi), r3(self.mz), r3(self.yawd), r3(self.vx_i), [r3(self.bp), r3(self.br), self.nj], [round(self.D[0]), round(self.D[1]), r3(self.vs), r3(self.slip)], [round(o, 2) for o in out]]
        return out

    def ik(self, R, leg, a, dyaw, roll, pitch):
        d = add(a, leg.hip, -1)
        d = (dot(R[0], d), dot(R[1], d), dot(R[2], d))
        psi = clamp(wrap(dyaw), -0.35, 0.35)
        c, s = cos(psi), sin(psi)
        x, y, z = c*d[0]+s*d[1], -s*d[0]+c*d[1], d[2]
        phi = atan2(y, -z)
        l = hypot(y, z)
        r = clamp(hypot(x, l), 0.35, 0.832)
        k = acos(clamp((r*r-A*A-B*B)/(2*A*B), -1, 1))
        th = atan2(-x, l)-atan2(B*sin(k), A+B*cos(k))
        phi = clamp(phi, -0.47, 0.47)
        th = clamp(th, -1.3, 0.95)
        return [clamp(-(roll+phi), -0.25, 0.25), clamp(-(pitch+th+k), -0.75, 0.75), k, th, phi, psi]
