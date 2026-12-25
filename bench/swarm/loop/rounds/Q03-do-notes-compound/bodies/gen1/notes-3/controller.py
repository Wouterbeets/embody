from math import sin, cos, atan2, sqrt, acos, exp, pi, hypot

G = 9.81
LIM = (90., 140., 180., 180., 110., 80.) * 2
HY = 0.105; HZ = 0.06; LT = 0.40; LS = 0.40; SOLE = 0.06
P = dict(m_up=31.0, c_up=0.18, m_th=4.5, m_sh=3.0, m_ft=1.2,
         T=0.33, H=0.09, W=0.18, z=0.875, vmax=1.6, acc=0.8, pitch=0.03,
         kpt=500., kdt=60., kpz=7000., kdz=800., kcop=1.0, off=0.035, kff=1.0,
         yawrate=0.9, mu=0.7, Dw=.28, zw=.90, vw=.9, Tw=.26, Tg=.30, cap=58., mz=32., bulge=0.035)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def add(a, b, k=1.0):
    return (a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2])


# matrices are stored as three column vectors (X, Y, Z)
def rot(yaw, pitch, roll):
    cy, sy, cp, sp, cr, sr = cos(yaw), sin(yaw), cos(pitch), sin(pitch), cos(roll), sin(roll)
    return ((cy*cp, sy*cp, -sp),
            (cy*sp*sr-sy*cr, sy*sp*sr+cy*cr, cp*sr),
            (cy*sp*cr+sy*sr, sy*sp*cr-cy*sr, cp*cr))


def lin(a, X, b, Y):
    return (a*X[0]+b*Y[0], a*X[1]+b*Y[1], a*X[2]+b*Y[2])


def rz(R, q):
    c, s = cos(q), sin(q); X, Y, Z = R
    return (lin(c, X, s, Y), lin(-s, X, c, Y), Z)


def rx(R, q):
    c, s = cos(q), sin(q); X, Y, Z = R
    return (X, lin(c, Y, s, Z), lin(-s, Y, c, Z))


def ry(R, q):
    c, s = cos(q), sin(q); X, Y, Z = R
    return (lin(c, X, -s, Z), Y, lin(s, X, c, Z))


class Leg:
    """forward kinematics of one leg, world frame, relative to the pelvis"""

    def __init__(s, R, w, v, q, dq, side):
        hip = lin(side*HY, R[1], -HZ, R[2])
        a0 = R[2]; R1 = rz(R, q[0])
        a1 = R1[0]; R2 = rx(R1, q[1])
        a2 = R2[1]; R3 = ry(R2, q[2])
        R4 = ry(R3, q[3]); R5 = ry(R4, q[4])
        a5 = R5[0]; R6 = rx(R5, q[5])
        knee = add(hip, R3[2], -LT); ank = add(knee, R4[2], -LS)
        s.ax = (a0, a1, a2, a2, a2, a5)
        s.p = (hip, hip, hip, knee, ank, ank)
        s.c = (add(hip, R3[2], -0.45*LT), add(knee, R4[2], -0.45*LS), add(add(ank, R6[2], -0.035), R6[0], 0.03))
        s.R = R6; s.ank = ank; s.sole = add(ank, R6[2], -SOLE)
        vh = add(v, cross(w, hip))
        wt = add(add(add(w, a0, dq[0]), a1, dq[1]), a2, dq[2])
        ws = add(wt, a2, dq[3])
        wf = add(add(ws, a2, dq[4]), a5, dq[5])
        vk = add(vh, cross(wt, add(knee, hip, -1)))
        va = add(vk, cross(ws, add(ank, knee, -1)))
        s.vc = (add(vh, cross(wt, add(s.c[0], hip, -1))), add(vk, cross(ws, add(s.c[1], knee, -1))),
                add(va, cross(wf, add(s.c[2], ank, -1))))
        s.va = va; s.wf = wf
        s.low = s.sole[2]-abs(R6[1][2])*.055+min(.15*R6[0][2], -.08*R6[0][2])
        s.vsole = add(va, cross(wf, add(s.sole, ank, -1)))

    def grav(s):
        out = []
        for i in range(6):
            a, p = s.ax[i], s.p[i]; t = 0.0
            for j, m in ((0, P['m_th']), (1, P['m_sh']), (2, P['m_ft'])):
                if j == 0 and i > 2 or j == 1 and i > 3:
                    continue
                c = s.c[j]
                # torque needed to carry the link: a.((c-p) x (m g z))
                t += m*G*(a[0]*(c[1]-p[1]) - a[1]*(c[0]-p[0]))
            out.append(t)
        return out


def ik(R, side, ank, yawf):
    """joint angles that put the ankle at `ank` (relative to pelvis, world axes) with a flat foot"""
    hip = lin(side*HY, R[1], -HZ, R[2])
    d = add(hip, ank, -1)
    c, s = cos(yawf), sin(yawf)
    x = c*d[0]+s*d[1]; y = -s*d[0]+c*d[1]; z = d[2]
    L2 = min(max(x*x+y*y+z*z, 0.09), 0.798**2)
    k = pi-acos((LT*LT+LS*LS-L2)/(2*LT*LS))
    q5 = atan2(y, z)
    q4 = -k/2-atan2(x, sqrt(y*y+z*z))
    F = ((c, s, 0.), (-s, c, 0.), (0., 0., 1.))
    N = ry(rx(F, -q5), -(k+q4))
    n21 = dot(R[2], N[1]); n01 = dot(R[0], N[1]); n11 = dot(R[1], N[1])
    n20 = dot(R[2], N[0]); n22 = dot(R[2], N[2])
    q1 = atan2(n21, hypot(n01, n11))
    return (atan2(-n01, n11), q1, atan2(-n20, n22), k, q4, q5)


def add3(cs, o):
    return tuple(add(c, o) for c in cs)


def mj(s):
    s = min(max(s, 0.), 1.)
    return s*s*s*(10-15*s+6*s*s)


def wrap(a):
    return (a+pi) % (2*pi)-pi


def clip(a, lo, hi):
    return lo if a < lo else hi if a > hi else a


KP = (200., 600., 600., 400., 70., 60.)
KD = (10., 32., 32., 16., 4., 4.)
IN = (0.09, 0.16, 0.18, 0.13, 0.085, 0.085)
Z3 = (0., 0., 0.)
Z6 = (0.,)*6
RANGE = ((-.43, .43), (-.48, .48), (-1.3, .95), (-.08, 2.), (-.78, .78), (-.43, .43))


class Controller:
    def __init__(self):
        self.note = None
        self.on = False
        self.last = None
        self.n = 0
        self.weak = [0, 0]; self.flags = 0; self.tw = 0.; self.wd = 0.; self.D = [0., 0.]; self.Dm = [0., 0.]; self.fp = None
        self.b = [0., 0., 0.]; self.e = None; self.r = [0., 0., 0.]; self.tj = 0
        self.raw = None
        self.mode = 'ok'

    def act(self, state):
        self.n += 1
        try:
            s = self.read(state)
        except Exception as e:
            self.note = 'BAD %r %s' % (e, repr(state)[:3000])
            return self.last if self.last else [0.]*12
        if s['status'] != 'ok':
            self.on = False
            self.note = 'down'
            return [0.]*12
        if not self.on:
            self.e = None
        s = self.level(s)
        if not self.on:
            self.begin(s)
        u = self.walk(s)
        self.last = u
        return u

    def read(self, st):
        if 'q' in st:
            return st
        D = pi/180
        o = {'t': st['seq'] if 'seq' in st else self.n-1, 'status': str(st.get('state', st.get('status', 'ok'))).lower()}
        ft = st['feet']
        J = st['joints']
        if 'base' in st:
            b = st['base']
            pos, vel, rpy, gy = b['pos'], b['vel'], b['rpy'], b['gyro']
            q, dq = J['pos'], J['vel']
            con = [ft['L'], ft['R']]
        else:
            m, b = st['imu'], st['odom']
            pos = (b['x_m'], b['y_m'], b['z_m']); vel = b['v_mps']
            rpy = [m[k]*D for k in ('roll_deg', 'pitch_deg', 'yaw_deg')]
            gy = [g*D for g in m['gyro_dps']]
            js = [J[a+k] for a in ('l_', 'r_') for k in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
            q = [j['pos_deg']*D for j in js]; dq = [j['vel_dps']*D for j in js]
            con = [ft['left'], ft['right']]
        o['x'], o['y'], o['z'] = pos
        o['vx'], o['vy'], o['vz'] = vel
        o['roll'], o['pitch'], o['yaw'] = rpy
        o['wx'], o['wy'], o['wz'] = gy
        o['q'] = q; o['dq'] = dq
        o['contact'] = [1 if c else 0 for c in con]
        nav = st['nav']
        o['goal'] = nav['goal'] if 'goal' in nav else nav['waypoint']
        return o

    def level(self, s):
        """take out jumps in the attitude reading that the gyro did not see"""
        s = dict(s); K = ('roll', 'pitch', 'yaw'); b = self.b
        t = s['t']/500.
        m = [s[k]-b[i] for i, k in enumerate(K)]
        if self.e is None:
            self.e = m[:]; self.r = [0., 0., 0.]; self.tl = t
        else:
            dt = clip(t-self.tl, 0., .02); self.tl = t
            cr, sr, tp = cos(m[0]), sin(m[0]), clip(sin(m[1])/max(cos(m[1]), .3), -2., 2.)
            yr = sr*s['wy']+cr*s['wz']
            rate = (s['wx']+tp*yr, cr*s['wy']-sr*s['wz'], yr/max(cos(m[1]), .3))
            for i in range(3):
                self.e[i] += rate[i]*dt
                d = wrap(m[i]-self.e[i])
                self.r[i] += .15*(d-self.r[i])
                if abs(self.r[i]) > .03 and abs(m[1]) < .6 and abs(m[0]) < .6:
                    # wait for the filter to settle, then move the whole step into the bias
                    self.tj += 1
                    if self.tj > 12:
                        self.tj = 0
                        for j in range(3):
                            b[j] = clip(b[j]+self.r[j], -.5, .5); m[j] -= self.r[j]; self.r[j] = 0.
                    break
                self.e[i] += .01*d
        for i, k in enumerate(K):
            s[k] = m[i]
            if abs(self.r[i]) > .02 and abs(m[1]) < .6 and abs(m[0]) < .6:
                s[k] = self.e[i]
        return s

    def begin(self, s):
        self.on = True; self.fp = None
        self.T = P['T']; self.vi = 0.; self.sd = [0]*4; self.tg = None
        self.st = 0            # stance leg
        self.t0 = s['t']/500.
        self.now = self.t0
        self.yd = s['yaw']
        self.v = 0.0
        self.sw0 = None
        self.fz_i = 0.0
        self.steps = 0
        self.dirn = s['yaw']

    def walk(self, s):
        p = P
        t = s['t']/500.; dt = clip(t-self.now, 0., .02); self.now = t
        yaw = s['yaw']
        R = rot(yaw, s['pitch'], s['roll'])
        w = add(lin(s['wx'], R[0], s['wy'], R[1]), R[2], s['wz'])
        v = (s['vx'], s['vy'], s['vz'])
        q, dq = s['q'], s['dq']
        legs = (Leg(R, w, v, q[:6], dq[:6], 1), Leg(R, w, v, q[6:], dq[6:], -1))
        # whole-body centre of mass
        M = p['m_up']; cu = (R[2][0]*p['c_up'], R[2][1]*p['c_up'], R[2][2]*p['c_up'])
        C = (cu[0]*M, cu[1]*M, cu[2]*M); vu = add(v, cross(w, cu)); V = (vu[0]*M, vu[1]*M, vu[2]*M)
        for l in legs:
            for c, vc, m in zip(l.c, l.vc, (p['m_th'], p['m_sh'], p['m_ft'])):
                C = add(C, c, m); V = add(V, vc, m); M += m
        C = (C[0]/M, C[1]/M, C[2]/M); V = (V[0]/M, V[1]/M, V[2]/M)

        T = self.T
        ts = t-self.t0
        # does the stance leg carry what it is asked to carry?
        st = self.st
        if self.fp is not None and ts > .04 and s['contact'][st] and hypot(legs[st].R[0][2], legs[st].R[1][2]) < .15:
            self.D[st] = self.D[st]*(1-dt/.1)+(self.fp[0]/M-G)*dt-(V[2]-self.fp[1])
            self.Dm[st] = max(self.Dm[st], self.D[st])
            if self.D[st] > p['Dw'] and not self.weak[0] and not self.weak[1] and t > 9.5:
                self.weak[st] = 1; self.flags += 1; self.tw = t; self.wd = 0.; T = self.T = max(min(T, ts+.1), .2)
        else:
            self.D[st] = 0.
        con = s['contact']
        lame = self.weak[0] or self.weak[1]
        if lame:
            # a false alarm shows no more missing force over the next seconds
            if self.weak[self.st] and t > self.tw+1.5:
                self.wd = max(self.wd, self.D[self.st])
            if t > self.tw+4.5:
                if self.wd < .11 and self.flags < 3:
                    self.weak = [0, 0]; lame = 0
                self.tw = t; self.wd = 0.
        sw = 1-self.st
        if self.sw0 is None:
            self.sw0 = (s['x']+legs[sw].ank[0], s['y']+legs[sw].ank[1], legs[sw].ank[2]-legs[self.st].ank[2])
        if con[sw] and (ts > .82*T or (ts > .5*T and not con[self.st])) or ts > 1.4*T:
            self.st = sw; sw = 1-sw
            self.t0 = t; ts = 0.; T = self.T = p['T'] if not lame else p['Tw'] if self.weak[self.st] else p['Tg']
            self.steps += 1
            l = legs[sw]
            self.sw0 = (s['x']+l.ank[0], s['y']+l.ank[1], l.ank[2]-legs[self.st].ank[2])
            self.tg = None
        S, W_ = legs[self.st], legs[sw]
        side = 1 if self.st == 0 else -1    # stance side, +1 left

        # where to go
        gx, gy = s['goal'][0]-s['x'], s['goal'][1]-s['y']
        gd = atan2(gy, gx)
        e = wrap(gd-self.dirn)
        self.dirn = wrap(self.dirn+clip(3*e, -p['yawrate'], p['yawrate'])*dt)
        vt = (p['vw'] if lame else p['vmax'])*clip(1.25-abs(e), 0.25, 1.0)
        if t-self.t0 >= 0 and self.steps < 3:
            vt = 0.
        self.v += clip(vt-self.v, -1.5*dt, p['acc']*dt)
        self.yd = self.dirn
        fw = (cos(self.dirn), sin(self.dirn))
        lf = (-sin(yaw), cos(yaw))
        fy = atan2(S.R[0][1], S.R[0][0])
        ff = (cos(fy), sin(fy))

        # divergent component relative to the stance reference point
        h = C[2]-S.sole[2]
        om = sqrt(G/max(h, .5))
        a0 = (S.ank[0]+p['off']*ff[0], S.ank[1]+p['off']*ff[1])
        xi = (C[0]+V[0]/om-a0[0], C[1]+V[1]/om-a0[1])
        E = exp(om*T)
        d = p['W']/(1+E)
        self.vi = clip(self.vi+dt*.8*(self.v-(V[0]*fw[0]+V[1]*fw[1])), -.3, .3) if self.v > .3 else 0.
        if lame:
            self.vi = clip(self.vi, -.12, .1)
        k = (self.v+self.vi)*T/(E-1)
        b0 = (k*fw[0]-side*d*lf[0], k*fw[1]-side*d*lf[1])      # nominal at start of step
        et = exp(om*min(ts, T))
        err = (xi[0]-b0[0]*et, xi[1]-b0[1]*et)
        # centre of pressure inside the foot
        ex = clip(p['kcop']*(err[0]*ff[0]+err[1]*ff[1]), -.05, .055)
        ey = clip(p['kcop']*(-err[0]*ff[1]+err[1]*ff[0]), -.04, .04)
        cop = (a0[0]+ex*ff[0]-ey*ff[1], a0[1]+ex*ff[1]+ey*ff[0])
        # hurry when badly off balance, and slow the walk down
        em = hypot(err[0], err[1])
        if em > .18 and self.v > .7 and (err[0]*fw[0]+err[1]*fw[1] > -.1 or abs(-err[0]*fw[1]+err[1]*fw[0]) > .12):
            self.v = max(self.v-5.*dt, .7)
        if em > .15 and T-ts > .06:
            T = self.T = max(min(T, p['T']-.4*(em-.15)), ts+.06, .22)
        # landing point
        rem = max(T-ts, 0.)
        er = exp(om*rem)
        c1 = (a0[0]+ex*ff[0]*.7-ey*ff[1]*.7, a0[1]+ex*ff[1]*.7+ey*ff[0]*.7)
        xe = (c1[0]+(a0[0]+xi[0]-c1[0])*er, c1[1]+(a0[1]+xi[1]-c1[1])*er)
        # for the landing foot the inside is on the other side
        nx = xe[0]-k*fw[0]-side*d*lf[0]
        ny = xe[1]-k*fw[1]-side*d*lf[1]
        # limits relative to the stance foot
        rx_, ry_ = nx-a0[0], ny-a0[1]
        lx = rx_*fw[0]+ry_*fw[1]; ly = (-rx_*fw[1]+ry_*fw[0])*(-side)
        lx = clip(lx, -.55, .8); ly = clip(ly, .125, .55)
        rx_ = lx*fw[0]-ly*(-side)*fw[1]; ry_ = lx*fw[1]+ly*(-side)*fw[0]
        yf = self.yd
        tg = (s['x']+a0[0]+rx_-p['off']*cos(yf), s['y']+a0[1]+ry_-p['off']*sin(yf))
        if self.tg and (rem < 0.04 or (ts > .6*T and con[sw])):
            tg = self.tg
        self.tg = tg
        # swing
        qs = []; fk = []
        sz = S.low+SOLE
        yf0 = yf
        for j in range(3):
            tj = ts+j*.01
            uu = clip(tj/(.96*T), 0., 1.); f = .25-.25*cos(pi*uu)+.5*mj(uu); u = tj/T
            if u < .4:
                zz = self.sw0[2]*(1-mj(u/.4))+p['H']*mj(u/.4)
            else:
                zz = p['H']*(1-mj((u-.4)/.6)) - max(0., tj-.95*T)*.4
            wx = self.sw0[0]+(tg[0]-self.sw0[0])*f-s['x']-v[0]*j*.01
            wy = self.sw0[1]+(tg[1]-self.sw0[1])*f-s['y']-v[1]*j*.01
            bu = -side*p['bulge']*sin(pi*clip(tj/T, 0., 1.))**2
            wx += bu*fw[1]; wy -= bu*fw[0]
            Rj = R if j == 0 else rot(yaw+s['wz']*j*.01, s['pitch']+s['wy']*j*.01, s['roll']+s['wx']*j*.01)
            if j == 0:
                self.sd = [zz, W_.ank[2]-sz, wx-W_.ank[0], wy-W_.ank[1]]
            qs.append(ik(Rj, -side, (wx, wy, sz+zz-v[2]*j*.01), yf0))
            fk.append(add3(Leg(Rj, Z3, Z3, qs[-1], Z6, -side).c, (v[0]*j*.01, v[1]*j*.01, v[2]*j*.01)))
        o = 6*sw; g = W_.grav()
        soft = .15 if con[sw] and ts > .5*T else 1.
        tau = [0.]*12; hip = (0., 0., 0.)
        FA = []
        if soft < 1.:
            fk = [fk[0]]*3
        for c0, c1_, c2, m in zip(fk[0], fk[1], fk[2], (p['m_th'], p['m_sh'], p['m_ft'])):
            FA.append(tuple(clip(m*(c2[i]-2*c1_[i]+c0[i])/1e-4, -55*m, 55*m) for i in range(3)))
        for i in range(6):
            fa = 0.
            for j in range(3):
                if (j == 0 and i > 2) or (j == 1 and i > 3):
                    continue
                fa += dot(W_.ax[i], cross(add(W_.c[j], W_.p[i], -1), FA[j]))
            q0 = clip(qs[0][i], *RANGE[i])
            vd = clip((qs[1][i]-qs[0][i])/.01, -14, 14)
            ad = clip((qs[2][i]-2*qs[1][i]+qs[0][i])/1e-4, -120, 120)
            x = soft*(KP[i]*(q0-q[o+i])+KD[i]*(vd-dq[o+i])+IN[i]*ad+fa)
            x = clip(x, -LIM[i], LIM[i])
            if i < 3:
                hip = add(hip, W_.ax[i], x)
            tau[o+i] = x+g[i]+1.8*dq[o+i]

        # stance: forces that hold height and keep the trunk upright
        zr = -S.low
        ez = (p['zw']-(0. if self.weak[self.st] else .012) if lame else p['z']-.06*clip(self.v-1., 0., .7))-zr
        self.fz_i = clip(self.fz_i+ez*dt*2000., -150., 300.)
        vz = v[2]
        fz = clip(M*G+self.fz_i+p['kpz']*ez-p['kdz']*vz, .55*M*G, 2.2*M*G)
        cr, sr = cos(yaw), sin(yaw)
        mr = -p['kpt']*s['roll']; mp = -p['kpt']*(s['pitch']-p['pitch'])
        mx = cr*mr-sr*mp-p['kdt']*w[0]
        my = sr*mr+cr*mp-p['kdt']*w[1]
        mx = clip(mx, -150, 150); my = clip(my, -150, 150)
        # moments about the trunk's centre: carry the legs' weight and swing the free leg
        hz = 0.; mx0, my0 = mx, my
        for j, m in enumerate((p['m_th'], p['m_sh'], p['m_ft'])):
            n = cross(add(W_.c[j], cu, -1), (p['kff']*FA[j][0], p['kff']*FA[j][1], p['kff']*FA[j][2]+m*G))
            mx += n[0]; my += n[1]; hz += n[2]
            mx += (S.c[j][1]-cu[1])*m*G; my -= (S.c[j][0]-cu[0])*m*G
        mx = mx0+clip(mx-mx0, -130, 130); my = my0+clip(my-my0, -170, 170); hz = clip(hz, -40, 40)
        for it in range(3):
            r = (cop[0]-cu[0], cop[1]-cu[1]); ht = cu[2]-S.sole[2]
            fx = -(my+r[0]*fz)/ht; fy_ = (mx-r[1]*fz)/ht
            fh = hypot(fx, fy_); fm = p['mu']*fz
            if fh > fm:
                fx *= fm/fh; fy_ *= fm/fh
            mzw = (200*wrap(self.yd-yaw)-20*w[2]+hz-(r[0]*fy_-r[1]*fx))
            mz = clip(mzw, -p['mz'], p['mz'])
            F = (fx, fy_, fz); pc = (cop[0], cop[1], S.sole[2])
            o = 6*self.st; g = S.grav()
            for i in range(6):
                a = S.ax[i]
                m = cross(add(pc, S.p[i], -1), F)
                tau[o+i] = -(dot(a, m)+a[2]*mz)+g[i]+1.8*dq[o+i]
            kn = abs(tau[o+3])
            cap = p['cap'] if self.weak[self.st] else 172.
            if kn <= cap+2 or fz < .4*M*G:
                break
            fz = max(fz*cap/kn, .35*M*G)
        self.fp = (fz, V[2])
        # a loaded foot that keeps still is flat on the floor: what tilt it shows is sensor bias
        if .2*T < ts < .7*T and con[self.st] and not con[sw]:
            fp = atan2(-(S.R[0][2]), hypot(S.R[0][0], S.R[0][1])); fr = S.R[1][2]
            if abs(fp) < .3 and abs(fr) < .3 and hypot(S.wf[0], S.wf[1]) < .8:
                g_ = 4.*dt
                self.b[0] = clip(self.b[0]+g_*clip(fr, -.1, .1), -.4, .4); self.e[0] -= g_*clip(fr, -.1, .1)
                self.b[1] = clip(self.b[1]+g_*clip(fp, -.1, .1), -.4, .4); self.e[1] -= g_*clip(fp, -.1, .1)
        self.note = [round(float(z_), 3) for z_ in (self.st, ts, self.v, self.dirn, xi[0], xi[1], err[0]*fw[0]+err[1]*fw[1], (-err[0]*fw[1]+err[1]*fw[0])*side, lx, ly, zr, fz, mx, my, self.fz_i,
                     S.R[0][2], S.R[1][2], V[0], V[1], C[0], S.ank[0], S.vsole[0], S.vsole[1], *self.sd, self.vi, T, mzw, atan2(S.R[0][1], S.R[0][0]), w[2], *self.b, *self.D, *self.Dm, *self.weak)]
        return [clip(tau[i]/LIM[i], -1., 1.) for i in range(12)]
