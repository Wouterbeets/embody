import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse import parse
from math import sin, cos, atan2, sqrt, exp, acos, asin, hypot, pi

LIM = [90., 140., 180., 180., 110., 80.] * 2
G = 9.81
MT, MTH, MSH, MF = 31.0, 4.5, 3.0, 1.2
ML = MTH + MSH + MF
HIPZ = -0.06
P = dict(vmax=1.6, T=0.33, zd=0.845, w=0.14, lam=0.14, arc=0.035, hl=180., a0=0.5, alat=1.3, mzl=30., cyl=0.012, cxa=0.0, cxb=0.07, kyaw=20., dyaw=7., clear=0.12, ct=0.2, acc=0.8,
         kpz=120., kdz=18., kpr=700., kdr=60., pitch=0.03, xoff=0.035)


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def wrap(a):
    return (a + pi) % (2 * pi) - pi


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def mv(R, v):
    return (R[0][0]*v[0]+R[0][1]*v[1]+R[0][2]*v[2],
            R[1][0]*v[0]+R[1][1]*v[1]+R[1][2]*v[2],
            R[2][0]*v[0]+R[2][1]*v[1]+R[2][2]*v[2])


def tmv(R, v):
    return (R[0][0]*v[0]+R[1][0]*v[1]+R[2][0]*v[2],
            R[0][1]*v[0]+R[1][1]*v[1]+R[2][1]*v[2],
            R[0][2]*v[0]+R[1][2]*v[1]+R[2][2]*v[2])


def rpy(r, p, y):
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    return ((cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr),
            (sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr),
            (-sp, cp*sr, cp*cr))


def tmul(A, B):  # A^T B
    return tuple(tuple(A[0][i]*B[0][j]+A[1][i]*B[1][j]+A[2][i]*B[2][j] for j in range(3)) for i in range(3))


def add(a, b, k=1.0):
    return (a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2])


class Leg:
    """world kinematics of one leg"""
    def __init__(s, R, pel, q, side):
        c0, s0, c1, s1 = cos(q[0]), sin(q[0]), cos(q[1]), sin(q[1])
        s.hip = h = add(pel, mv(R, (0, side*0.105, HIPZ)))
        a0 = mv(R, (0, 0, 1))
        a1 = mv(R, (c0, s0, 0))
        a2 = mv(R, (-s0*c1, c0*c1, s1))
        zz = mv(R, (s0*s1, -c0*s1, c1))  # leg z before pitch

        def rot(th):  # x,z axes after pitch th
            c, n = cos(th), sin(th)
            return (add((a1[0]*c, a1[1]*c, a1[2]*c), zz, -n), add((zz[0]*c, zz[1]*c, zz[2]*c), a1, n))
        _, zt = rot(q[2])
        _, zs = rot(q[2]+q[3])
        xf, zf = rot(q[2]+q[3]+q[4])
        s.zt, s.zs = zt, zs
        s.knee = k = add(h, zt, -0.4)
        s.ank = a = add(k, zs, -0.4)
        c5, s5 = cos(q[5]), sin(q[5])
        s.xf = xf
        s.yf = add((a2[0]*c5, a2[1]*c5, a2[2]*c5), zf, s5)
        s.zf = add((zf[0]*c5, zf[1]*c5, zf[2]*c5), a2, -s5)
        s.ax = (a0, a1, a2, a2, a2, xf)
        s.pt = (h, h, h, k, a, a)
        s.cth = add(h, zt, -0.2)
        s.csh = add(k, zs, -0.2)
        s.cf = add(add(a, xf, 0.035), s.zf, -0.03)
        s.com = tuple((MTH*s.cth[i]+MSH*s.csh[i]+MF*s.cf[i])/ML for i in range(3))

    def vel(s, vh, w, dq):
        ax = s.ax
        wt = tuple(w[i]+ax[0][i]*dq[0]+ax[1][i]*dq[1]+ax[2][i]*dq[2] for i in range(3))
        ws = add(wt, ax[2], dq[3])
        vk = add(vh, cross(wt, add(s.knee, s.hip, -1)))
        va = add(vk, cross(ws, add(s.ank, s.knee, -1)))
        s.va = va
        s.vcom = tuple((MTH*0.5*(vh[i]+vk[i])+MSH*0.5*(vk[i]+va[i])+MF*va[i])/ML for i in range(3))

    def point(s, x, y):  # point on the sole
        return add(add(add(s.ank, s.xf, x), s.yf, y), s.zf, -0.06)

    def tau(s, F, p, mz):
        """static torques: ground force F at p, own weight"""
        out = []
        for i in range(6):
            o = s.pt[i]
            M = [0., 0., mz]
            if F is not None:
                c = cross(add(p, o, -1), F)
                M[0] += c[0]; M[1] += c[1]; M[2] += c[2]
            for c, m, n in ((s.cth, MTH, 3), (s.csh, MSH, 4), (s.cf, MF, 6)):
                if i < n:
                    M[0] -= (c[1]-o[1])*m*G
                    M[1] += (c[0]-o[0])*m*G
            a = s.ax[i]
            out.append(-(a[0]*M[0]+a[1]*M[1]+a[2]*M[2]))
        return out


def ik(R, pel, side, ank, fr, fp, fy):
    hip = add(pel, mv(R, (0, side*0.105, HIPZ)))
    Rf = rpy(fr, fp, fy)
    r = tmv(Rf, add(hip, ank, -1))
    q5 = atan2(r[1], r[2])
    rz = hypot(r[1], r[2])
    L = hypot(r[0], rz)
    k = acos(clamp((min(L, 0.797)**2-0.32)/0.32, -0.4, 1.0))
    M = tmul(R, Rf)
    c, n = cos(q5), sin(q5)
    # M * Rx(-q5): column1 = c*col1 - n*col2 ; column2 = n*col1 + c*col2
    m01 = c*M[0][1]-n*M[0][2]
    m11 = c*M[1][1]-n*M[1][2]
    m21 = c*M[2][1]-n*M[2][2]
    m22 = n*M[2][1]+c*M[2][2]
    q1 = asin(clamp(m21, -1, 1))
    q0 = atan2(-m01, m11)
    th = atan2(-M[2][0], m22)
    q4 = -atan2(r[0], rz)-k/2
    return [q0, q1, th-k-q4, k, q4, q5]


def mj(s):
    s = clamp(s, 0., 1.)
    return s*s*s*(10-15*s+6*s*s)


def hp(s):
    s = clamp(s, 0., 1.)
    return 0.6*mj(s)+0.2*(1-cos(pi*s))+P['a0']*(s-6*s**3+8*s**4-3*s**5)


def hpa(s):
    if s <= 0 or s >= 1:
        return 0.
    return 0.6*(60*s-180*s*s+120*s**3)+0.2*pi*pi*cos(pi*s)+P['a0']*(-36*s+96*s*s-60*s**3)


class Controller:
    def __init__(self):
        self.note = []
        self.st = dict(t=0, x=0., y=0., z=.9, vx=0., vy=0., vz=0., roll=0., pitch=0., yaw=0., wx=0., wy=0., wz=0.,
                       q=[0.]*12, dq=[0.]*12, contact=[1, 1], goal=[3., 0.], status='ok')
        self.reset(None)

    def reset(self, st):
        self.on = False
        self.zi = 0.
        self.pi = -10.
        self.ri = 0.
        self.vi = [0., 0.]
        if st is None:
            self.kg = [1., 1.]
            self.eh = [0., 0.]
            self.bp = self.br = 0.
            self.vs = 1.

    def start(self, st):
        self.on = True
        self.stance = 1         # right leg first; the left foot stays put
        self.first = True
        self.t0 = st['t']/500.
        self.vd = [0., 0.]
        self.yd = st['yaw']
        self.v = [st['vx'], st['vy'], st['vz']]
        self.liftoff = None
        self.tgt = None
        self.nstep = 0
        self.dyd = 0.
        self.raw = [0., 0.]
        self.sf = None
        self.Fz = 480.
        self.hist = []
        self.Te = P['T']

    def act(self, st):
        try:
            self.st = st = parse(st, self.st)
            return self.act_(st)
        except Exception as e:
            if not hasattr(self, 'bad'):
                self.bad = repr(e)+repr(st)[:2500]
            self.note = self.bad
            return [0.]*12

    def act_(self, st):
        if st['status'] != 'ok':
            if self.on:   # each fall makes the rest of the trial a little calmer
                self.vs = max(0.7, self.vs*0.93)
            self.reset(st)
            return [0.]*12
        if not self.on:
            self.start(st)
        return self.walk(st)

    def walk(self, st):
        dt = 0.002
        st = dict(st)
        st['roll'] -= self.br
        st['pitch'] -= self.bp
        t = st['t']/500.
        q, dq = st['q'], st['dq']
        R = rpy(st['roll'], st['pitch'], st['yaw'])
        w = mv(R, (st['wx'], st['wy'], st['wz']))
        pel = (st['x'], st['y'], st['z'])
        for i, k in enumerate(('vx', 'vy', 'vz')):
            self.v[i] += 0.25*(st[k]-self.v[i])
        v = self.v
        legs = []
        for i, sd in ((0, 1), (1, -1)):
            l = Leg(R, pel, q[6*i:6*i+6], sd)
            l.vel(add(v, cross(w, add(l.hip, pel, -1))), w, dq[6*i:6*i+6])
            legs.append(l)
        cto = mv(R, (0, 0, P['ct']))
        ct = add(pel, cto)
        vt = add(v, cross(w, cto))
        mt = MT+2*ML
        com = [(MT*ct[i]+ML*(legs[0].com[i]+legs[1].com[i]))/mt for i in range(3)]
        vc = [(MT*vt[i]+ML*(legs[0].vcom[i]+legs[1].vcom[i]))/mt for i in range(3)]
        yaw = st['yaw']

        # ---- route
        gx, gy = st['goal'][0]-pel[0], st['goal'][1]-pel[1]
        gd = atan2(gy, gx)
        err = wrap(gd-self.yd)
        rm = min(1.6, P['alat']/max(0.3, hypot(self.vd[0], self.vd[1])))
        if hypot(self.vd[0], self.vd[1]) < 0.7:   # turning on the spot drifts sideways
            rm = 1.0
        rate = clamp(2.5*err, -rm, rm)
        self.dyd += clamp(rate-self.dyd, -8*dt, 8*dt)
        self.yd = wrap(self.yd+self.dyd*dt)
        if abs(wrap(self.yd-yaw)) > 0.7:
            self.yd = yaw+clamp(wrap(self.yd-yaw), -0.7, 0.7)
        sp = (1-0.08*clamp((max(self.kg)-1.1)/0.4, 0., 1.))*self.vs*P['vmax']*clamp(1.25-0.6*abs(wrap(gd-self.yd)), 0.3, 1.0)
        dirv = self.yd
        ex, ey = sp*cos(dirv)-self.vd[0], sp*sin(dirv)-self.vd[1]
        n = hypot(ex, ey)
        mx = (P['acc'] if n > 0 and ex*self.vd[0]+ey*self.vd[1] >= 0 else 4.0)*dt
        k = min(1., mx/(n+1e-9))
        self.vd[0] += k*ex
        self.vd[1] += k*ey
        vd = self.vd

        # ---- gait
        T = P['T']
        h = max(0.6, com[2])
        om = sqrt(G/h)
        ts = t-self.t0
        Ts = 0.17 if self.first else self.Te
        sti, swi = self.stance, 1-self.stance
        con = st['contact']
        if (self.first and ts >= Ts) or (not self.first and ((ts > 0.65*T and con[swi] and (legs[swi].ank[2] < 0.092 or ts > 0.8*T)) or ts > T+0.14)):
            if not self.first:
                self.Te += 0.3*(clamp(ts, 0.22, 0.45)-self.Te)
            self.first = False
            self.stance = swi
            sti, swi = swi, sti
            self.t0 = t
            ts = 0.
            Ts = self.Te
            l = legs[swi]
            self.sf = None
            self.liftoff = (l.ank, -asin(clamp(l.xf[2], -1, 1)), wrap(atan2(l.xf[1], l.xf[0])-yaw))
            self.tgt = None
            self.nstep += 1
        S, W = legs[sti], legs[swi]
        ssd = 1 if sti == 0 else -1
        cy, sy = cos(self.yd), sin(self.yd)
        fc = S.point(P['xoff'], 0)
        Te = self.Te
        E = exp(om*Te)
        xi = (com[0]+vc[0]/om, com[1]+vc[1]/om)
        # speed trim
        ev = (vd[0]-vc[0], vd[1]-vc[1])
        ef, el = ev[0]*cy+ev[1]*sy, -ev[0]*sy+ev[1]*cy
        self.vi[0] = clamp(self.vi[0]+0.2*ef*dt, -0.12, 0.10)
        self.vi[1] = clamp(self.vi[1]+0.2*el*dt, -0.10, 0.10)
        vf = self.vi[0]+0.06*hypot(vd[0], vd[1])
        vcx, vcy = vd[0]+vf*cy-self.vi[1]*sy, vd[1]+vf*sy+self.vi[1]*cy
        wl = P['w']
        # wanted DCM offset from the stance foot at the end of this step
        dirx, diry = -sy*ssd, cy*ssd   # towards stance side
        trem = max(Ts-ts, 0.0)
        bx = vcx*Te/(E-1)
        by = vcy*Te/(E-1)
        lat = wl/(E+1)
        # end offset: S+b forward, lateral -lat*E from stance side
        exix = fc[0]+bx*E-dirx*lat*E
        exiy = fc[1]+by*E-diry*lat*E
        tc = max(trem, 0.08)
        ee = exp(om*tc)
        px = (exix-xi[0]*ee)/(1-ee)
        py = (exiy-xi[1]*ee)/(1-ee)
        dx, dy = px-S.ank[0], py-S.ank[1]
        cx = clamp(dx*S.xf[0]+dy*S.xf[1], P['cxa'], P['cxb'])
        cyy = clamp(dx*S.yf[0]+dy*S.yf[1], -P['cyl'], P['cyl'])
        if self.first:
            cx, cyy = 0.03, 0.0
        cop = S.point(cx, cyy)
        er = exp(om*trem)
        xe = (cop[0]+(xi[0]-cop[0])*er, cop[1]+(xi[1]-cop[1])*er)

        if not self.first and 0.08 < ts < 0.24 and con[sti] and self.nstep > 2:
            e1, e2 = -asin(clamp(S.xf[2], -1, 1)), asin(clamp(S.yf[2], -1, 1))
            if abs(e1) < 0.3 and abs(e2) < 0.3:
                self.bp = clamp(self.bp+1.6*e1*dt, -0.35, 0.35)
                self.br = clamp(self.br+1.6*e2*dt, -0.35, 0.35)

        # ---- swing leg
        ffh = 0.
        dqd = ddq = (0.,)*6
        tq = [0.]*12
        asw = (0., 0., 0.)
        Tsw = (0., 0., 0.)
        if self.first:
            tw = W.tau(None, None, 0.)
            qd = q[6*swi:6*swi+6]
        else:
            fx = xe[0]-bx-dirx*lat
            fy = xe[1]-by-diry*lat
            # limits, in the heading frame, relative to the stance foot / pelvis
            rx, ry = fx-fc[0], fy-fc[1]
            f = rx*cy+ry*sy
            la = (-rx*sy+ry*cy)*(-ssd)
            la = clamp(la, P['lam'], 0.50)
            ppx = pel[0]+v[0]*trem-fc[0]
            ppy = pel[1]+v[1]*trem-fc[1]
            pf = ppx*cy+ppy*sy
            f = clamp(f, pf-0.5, pf+0.5)
            la *= -ssd
            fx, fy = fc[0]+f*cy-la*sy, fc[1]+f*sy+la*cy
            rl = clamp(clamp(wrap(self.yd-yaw), -0.2, 0.2)+0.5*T*self.dyd, -0.33, 0.33)
            fyaw = yaw+rl
            # ankle target
            tx, ty = fx-P['xoff']*cos(fyaw), fy-P['xoff']*sin(fyaw)
            if self.tgt is None:
                self.tgt = [tx, ty]
            a = 0.08
            self.tgt[0] += a*(tx-self.tgt[0])
            self.tgt[1] += a*(ty-self.tgt[1])
            lo, lp, ly = self.liftoff

            def traj(tt, R):
                s = tt/T
                m = hp(s/0.95)
                if s < 0.45:
                    z = lo[2]+(0.06+P['clear']-lo[2])*mj(s/0.45*0.5+0.5*min(1, s/0.45))
                elif s < 1:
                    u = (s-0.45)/0.55
                    z = 0.058+(P['clear']+0.002)*(1-2*u*u+u**3)
                else:
                    z = 0.058-0.4*(tt-T)
                ob = P['arc']*(16*s*s*(1-s)**2 if s < 1 else 0.)
                pp = lp*(1-mj(s/0.5))-0.2*mj((s-0.2)/0.3)*(1-mj((s-0.7)/0.3))
                tt2 = tt-ts
                pl = (pel[0]+v[0]*tt2, pel[1]+v[1]*tt2, pel[2])
                yw = yaw+w[2]*tt2
                return ik(R, pl, 1 if swi == 0 else -1,
                          (lo[0]+(self.tgt[0]-lo[0])*m-dirx*ob, lo[1]+(self.tgt[1]-lo[1])*m-diry*ob, z), 0., pp, yw+ly+(rl-ly)*mj(s))
            H = 0.012
            H0 = H if ts > H else max(ts, 1e-3)
            rr, pp_ = st['roll'], st['pitch']
            q0 = traj(ts-H0, rpy(rr, pp_, yaw-w[2]*H0))
            q1 = traj(ts, R)
            q2 = traj(ts+H, rpy(rr, pp_, yaw+w[2]*H))
            qd = q1
            dqd = [clamp((q2[i]-q1[i])/H, -18, 18) for i in range(6)]
            ddq = [clamp(((q2[i]-q1[i])/H-(q1[i]-q0[i])/H0)/(0.5*(H+H0)), -170, 170) if ts > H else 0. for i in range(6)]
            ac = 0.53*ML*hpa(ts/T/0.95)/(0.95*T)**2
            asw = ((self.tgt[0]-lo[0])*ac, (self.tgt[1]-lo[1])*ac, 0.)
            tw = W.tau(None, None, 0.)
            qd[0] = clamp(qd[0], -0.36, 0.36)
            Q, D = q[6*swi:6*swi+6], dq[6*swi:6*swi+6]
            ck, sk = cos(Q[3]), sin(Q[3])
            Ih, Ihk = 1.37+0.88*ck, 0.38+0.44*ck
            tw[2] += Ih*ddq[2]+Ihk*ddq[3]-0.44*sk*(2*D[2]*D[3]+D[3]**2)
            tw[3] += Ihk*ddq[2]+0.46*ddq[3]+0.44*sk*D[2]**2
            tw[1] += 1.9*ddq[1]
            tw[4] += 0.1*ddq[4]+0.02*(ddq[2]+ddq[3])
            ffh = tw[2]
            KP = (80., 700., 600., 350., 220., 120.)
            KD = (5., 55., 45., 18., 8., 5.)
            for i in range(6):
                tw[i] += KP[i]*(qd[i]-Q[i])+KD[i]*(dqd[i]-D[i])+1.8*D[i]
                if i == 2 or i == 3:
                    self.raw[i-2] = tw[i]
                lim = P['hl'] if i == 2 else LIM[i]
                tw[i] = clamp(tw[i], -lim, lim)
        Tsw = tuple(W.ax[0][i]*tw[0]+W.ax[1][i]*tw[1]+W.ax[2][i]*tw[2] for i in range(3))

        # ---- stance leg: force from height, moment from posture
        kg = self.kg
        weak = clamp((max(kg)-1.1)/0.4, 0., 1.)
        ez = P['zd']+0.025*weak-pel[2]
        if not self.first and self.nstep > 5:
            if self.sf is None and ts > 0.04:
                self.sf = [v[2], 0., 0.]
            elif self.sf is not None and self.sf[2] < 0.18 and con[sti]:
                f = self.sf
                f[1] += (self.Fz/mt-G)*dt
                f[2] += dt
                if f[2] >= 0.18:   # share of the asked push that did not arrive
                    sh = clamp((f[1]-(v[2]-f[0]))/(G*f[2]), -0.3, 0.8)
                    self.eh[sti] += 0.6*(sh-self.eh[sti])
                    df = self.eh[sti]-self.eh[swi]
                    df = df-0.07 if df > 0.07 else df+0.07 if df < -0.07 else 0.
                    kg[sti] = clamp(kg[sti]+1.2*df, 1., 2.5)
        self.zi = clamp(self.zi+ez*dt*300, -80, 250)
        Fz = mt*(G+P['kpz']*ez-P['kdz']*v[2])+self.zi
        Fz = clamp(Fz, 150., 1100.)
        self.Fz = Fz
        epi, ero = P['pitch']-st['pitch'], -st['roll']
        self.pi = clamp(self.pi+epi*dt*300, -40, 40)
        self.ri = clamp(self.ri+ero*dt*300, -25, 25)
        mp = P['kpr']*epi-P['kdr']*st['wy']+self.pi
        mr = P['kpr']*ero-P['kdr']*st['wx']+self.ri
        mz = clamp(P['kyaw']*wrap(self.yd-yaw)-P['dyaw']*(w[2]-self.dyd), -35, 35)
        c_, s_ = cos(yaw), sin(yaw)
        B = [mr*c_-mp*s_, mr*s_+mp*c_, mz]
        wup = (0, 0, ML*G)
        B = add(add(add(B, Tsw), cross(add(W.hip, ct, -1), add(wup, asw))), cross(add(S.com, ct, -1), wup))
        r = add(cop, ct, -1)
        Fy = (r[1]*Fz-B[0])/r[2]
        Fx = (B[1]+r[0]*Fz)/r[2]
        n = hypot(Fx, Fy)
        mu = 0.7*Fz
        if n > mu:
            Fx *= mu/n
            Fy *= mu/n
        # vertical moment left for the foot to give
        mf = B[2]-(r[0]*Fy-r[1]*Fx)
        ts_ = S.tau((Fx, Fy, Fz), cop, clamp(mf, -P['mzl'], P['mzl']))
        D = dq[6*sti:6*sti+6]
        for i in range(6):
            tq[6*sti+i] = ts_[i]+1.8*D[i]
            tq[6*swi+i] = tw[i]
        tq[6*sti+3] *= kg[sti]
        tq[6*swi+3] *= kg[swi]
        if q[6*sti+3] < 0.08:   # keep the knee off its stop
            tq[6*sti+3] += 300*(0.08-q[6*sti+3])-5*D[3]
        r3 = lambda a: round(a, 3)
        Q = q[6*swi:6*swi+6]
        if st['t'] % 10 == 0:
            self.hist = self.hist[-4:]+[[r3(ts), sti, r3(self.bp), r3(self.br), r3(kg[0]), r3(kg[1]), r3(qd[2]), r3(Q[2]), r3(qd[3]), r3(Q[3]), r3(dqd[2]), r3(dq[6*swi+2]), r3(ddq[2]), round(ffh), round(self.raw[0]), round(self.raw[1]), r3(W.ank[2]), con[swi], r3(-asin(clamp(W.xf[2], -1, 1))), round(ts_[1]), round(ts_[2]), round(ts_[3]), round(ts_[4]), r3(st['wy']), r3(st['pitch'])]]
        self.note = [sti, r3(ts), r3(vd[0]), r3(vd[1]), r3(cx), r3(cyy), r3(Fx), r3(Fy), r3(Fz), r3(self.pi), r3(self.ri), r3(self.zi),
                     r3(self.vi[0]), r3(self.vi[1]), r3(qd[2]-Q[2]), r3(qd[3]-Q[3]), r3(qd[1]-Q[1]), self.nstep, r3(self.yd),
                     r3(W.ank[2]), r3(vc[0]), r3(vc[1]), r3(mf), r3(mz), r3(Tsw[2]), r3((W.hip[0]-ct[0])*asw[1]-(W.hip[1]-ct[1])*asw[0]), r3(r[0]*Fy-r[1]*Fx), self.hist]
        return [clamp(tq[i]/LIM[i], -1., 1.) for i in range(12)]
