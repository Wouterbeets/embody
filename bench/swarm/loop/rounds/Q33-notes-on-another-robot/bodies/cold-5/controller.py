import math
from math import sin, cos, atan2, sqrt, exp
L1, L2, FH = 0.48, 0.36, 0.06
G = 9.81
GEAR = (60., 95., 240., 240., 190., 120.)
LO = [math.radians(a) for a in (-15, -45, -5, -75, -28, -25)]
HI = [math.radians(a) for a in (15, 45, 115, 55, 28, 25)]
MT, ML = 41.6, (6.1, 4.1, 1.6)
MTOT = MT + 2 * sum(ML)
P = dict(T=0.38, h=0.85, vmax=1.55, ramp=2.5, width=0.145, clear=0.075, ct=0.22, lead=0.006,
         kph=9500., kdh=1200., mzl=45., kfs=6., minsep=.125, kvy=.4, kc=.65, ktip=.5, kpt=(900., 900., 200.), kdt=(90., 90., 20.), kcop=1.5, om=3.3, yawrate=1.0,
         kp=(40., 45., 260., 900., 900., 120.), kd=(1.5, 1.5, 16., 60., 60., 8.), mu=0.7, ki=0.12, bias=1)


def clip(v, a, b): return a if v < a else b if v > b else v
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def sub(a, b): return (a[0]-b[0], a[1]-b[1], a[2]-b[2])
def add(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
def mul(a, s): return (a[0]*s, a[1]*s, a[2]*s)
# a frame is its three columns (x, y, z axes) in the world
def rz(F, a):
    c, s = cos(a), sin(a); X, Y, Z = F
    return (add(mul(X, c), mul(Y, s)), add(mul(X, -s), mul(Y, c)), Z)
def rx(F, a):
    c, s = cos(a), sin(a); X, Y, Z = F
    return (X, add(mul(Y, c), mul(Z, s)), add(mul(Y, -s), mul(Z, c)))
def ry(F, a):
    c, s = cos(a), sin(a); X, Y, Z = F
    return (add(mul(X, c), mul(Z, -s)), Y, add(mul(X, s), mul(Z, c)))
I3 = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))


def fk(p, R, side, q):
    """side +1 left, -1 right. joints positions, axes, link coms, foot frame"""
    hip = add(p, add(mul(R[1], .105*side), mul(R[2], -.05)))
    A = rz(R, q[5]); B = rx(A, q[4]); C = ry(B, q[3])
    knee = add(hip, mul(C[2], -L1)); D = ry(C, q[2])
    ank = add(knee, mul(D[2], -L2)); E = ry(D, q[1]); F = rx(E, q[0])
    pos = (ank, ank, knee, hip, hip, hip)
    axs = (E[0], D[1], C[1], B[1], A[0], R[2])
    com = (add(hip, mul(C[2], -L1*.45)), add(knee, mul(D[2], -L2*.45)), add(ank, add(mul(F[0], .0235), mul(F[2], -.03))))
    return pos, axs, com, F


def ik(p, R, side, ank, fyaw, yaw):
    hip = add(p, add(mul(R[1], .105*side), mul(R[2], -.05)))
    d = sub(ank, hip)
    h = clip(fyaw - yaw, LO[5]+.03, HI[5]-.03)
    A = rz(R, h)
    x, y, z = dot(A[0], d), dot(A[1], d), dot(A[2], d)
    r = clip(atan2(y, -z), LO[4]+.02, HI[4]-.02)
    zz = -sqrt(y*y+z*z)
    D2 = x*x+zz*zz
    ck = clip((D2-L1*L1-L2*L2)/(2*L1*L2), -.45, .9985)
    k = math.acos(ck)
    th = atan2(-x, -zz) - atan2(L2*sin(k), L1+L2*cos(k))
    th = clip(th, LO[3]+.02, HI[3]-.02)
    B = rx(A, r)
    ux, uy, uz = B[0][2], B[1][2], B[2][2]
    a = -math.asin(clip(uy, -1, 1)); s = atan2(ux, uz)
    return [clip(a, LO[0], HI[0]), clip(s-th-k, LO[1], HI[1]), k, th, r, h]


def wrap(a): return (a+math.pi) % (2*math.pi)-math.pi


class Controller:
    def __init__(self, **kw):
        self.P = dict(P, **kw)
        self.note = ''; self.buf = []
        self.br = self.bp = 0.; self.slip = .25; self.fp = None; self.Te = .33; self.fmt = None; self.fnote = None; self.fcount = 0; self.lastq = [0.]*12; self.lastt = -1; self.reset(None)

    def reset(self, s):
        self.t0 = None; self.iz = [0., 0.]; self.ivx = 0.; self.ivy = 0.; self.nstep = 0

    def begin(self, s, st, p, R):
        """start a step standing on st (0 right, 1 left)"""
        self.st = st; self.ts = s['t']; self.nstep += 1
        sw = 1-st
        q = s['q'][6*sw:6*sw+6]
        pos, _, _, F = fk(p, R, 2*sw-1, q)
        self.p0 = pos[0]; self.yaw0 = atan2(F[0][1], F[0][0]); self.tgt = None

    def swingref(self, tau, T, tgt, yawT):
        P = self.P; s = tau/T
        u = clip((s-.02)/.93, 0, 1); S = .5-.5*cos(math.pi*u)
        z0, zT = self.p0[2], FH
        w = clip(s, 0, 1)
        H = P['clear']
        # quick lift, soft landing
        g = w**.8; b = sin(math.pi*g)**2
        z = z0+(zT-z0)*w + H*b
        if s > 1: z = zT-.35*(s-1)*T
        return ((self.p0[0]+(tgt[0]-self.p0[0])*S, self.p0[1]+(tgt[1]-self.p0[1])*S, z), self.yaw0+wrap(yawT-self.yaw0)*S)

    def act(self, s):
        try:
            self.lastc = self.step(s)
        except Exception as err:      # never die on a state it cannot read: hold the last command
            self.note = 'ERR %r' % (err,)
            self.lastc = getattr(self, 'lastc', [0.]*12)
        return self.lastc

    def step(self, s):
        if 'q' in s and 'status' in s and 'imu' not in s and 'base' not in s and self.fmt is None:
            self.lastq = s['q']; self.lastt = s['t']
        else:
            n = self.normal(s)
            if self.fmt is None:
                # which order/sign of the joint list continues the last pose we knew
                o = self.lastq; best = None
                for name, pm in (('same', list(range(12))), ('lr', list(range(6, 12))+list(range(6))),
                                 ('rev', list(range(11, -1, -1))), ('revlr', list(range(5, -1, -1))+list(range(11, 5, -1)))):
                    d = sum((n['q'][pm[k]]-o[k])**2 for k in range(12))
                    if best is None or d < best[0]: best = (d, name, pm)
                self.fmt = best[2]
                self.fnote = 'FMT %s %.4f t %s->%s raw %r lastq %r ##' % (best[1], best[0], self.lastt, n['t'], s, o)
            pm = self.fmt
            n['q'] = [n['q'][k] for k in pm]; n['dq'] = [n['dq'][k] for k in pm]
            s = n
        c = self.walk(s)
        if self.fmt is not None:
            o = [0.]*12
            for k in range(12): o[self.fmt[k]] = c[k]
            c = o
            if self.fnote: self.note = self.fnote; self.fcount += 1
            if self.fcount > 60: self.fnote = None
        return c

    @staticmethod
    def normal(s):
        """any of the state layouts -> the documented one"""
        names = [a+'_'+b for a in 'rl' for b in ('ankle_roll', 'ankle_pitch', 'knee', 'hip_pitch', 'hip_roll', 'hip_yaw')]
        flat = {}

        def walk(d, path):
            for k, v in d.items():
                f = 1.; kk = k
                for suf, g in (('_deg', math.pi/180), ('_dps', math.pi/180), ('_mps', 1.), ('_mm', .001), ('_m', 1.), ('_rad', 1.), ('_rps', 1.)):
                    if k.endswith(suf): kk = k[:-len(suf)]; f = g; break
                if isinstance(v, dict): walk(v, path+(k,))
                elif isinstance(v, (list, tuple)): flat[path+(kk,)] = [float(a)*f for a in v]
                elif isinstance(v, str): flat[path+(kk,)] = v
                else: flat[path+(kk,)] = float(v)*f
        walk(s, ())
        last = {}
        for k, v in flat.items(): last.setdefault(k[-1], v)

        def get(*ks):
            for k in ks:
                if k in last: return last[k]
            raise KeyError(ks)
        n = {'t': int(get('t', 'seq', 'tick'))}
        if 'x' in last: n['x'], n['y'], n['z'] = last['x'], last['y'], last['z']
        else:
            b = s.get('base') or s.get('odom'); n['x'], n['y'], n['z'] = b.get('pos') or b['position']
        if 'vx' in last: vv = [last['vx'], last['vy'], last['vz']]
        elif 'v' in last: vv = last['v']
        else: vv = (s.get('base') or s.get('odom'))['vel']
        n['vx'], n['vy'], n['vz'] = vv
        if 'roll' in last: n['roll'], n['pitch'], n['yaw'] = last['roll'], last['pitch'], last['yaw']
        else: n['roll'], n['pitch'], n['yaw'] = get('rpy')
        n['wx'], n['wy'], n['wz'] = [last['wx'], last['wy'], last['wz']] if 'wx' in last else get('gyro')
        if 'q' in last: n['q'], n['dq'] = last['q'], last['dq']
        elif ('joints', 'pos') in flat: n['q'], n['dq'] = flat[('joints', 'pos')], flat[('joints', 'vel')]
        else:
            n['q'] = [flat[('joints', m, 'pos')] for m in names]; n['dq'] = [flat[('joints', m, 'vel')] for m in names]
        if 'contact' in last: n['contact'] = last['contact']
        else:
            f = s['feet']; n['contact'] = [int(bool(f.get('left', f.get('L')))), int(bool(f.get('right', f.get('R'))))]
        n['goal'] = get('goal', 'waypoint')
        n['status'] = str(get('status', 'state')).lower()
        return n

    def walk(self, s):
        P = self.P
        if s['status'] != 'ok':
            self.reset(s); self.t0 = None
            return [0.]*12
        t = s['t']; ld = P['lead']
        q = [a+ld*b for a, b in zip(s['q'], s['dq'])]; dq = s['dq']
        roll = s['roll']-self.br; pitch = s['pitch']-self.bp; yaw = s['yaw']
        v = (s['vx'], s['vy'], s['vz'])
        p = (s['x']+ld*v[0], s['y']+ld*v[1], s['z']+ld*v[2])
        w = (s['wx'], s['wy'], s['wz'])
        R = rx(ry(rz(I3, yaw+ld*w[2]), pitch+ld*w[1]), roll+ld*w[0])
        ww = add(add(mul(R[0], w[0]), mul(R[1], w[1])), mul(R[2], w[2]))
        if self.t0 is None:
            self.t0 = t; self.hd = yaw; self.vd = 0.; self.zr = p[2]; self.Ff = 0
            self.vf = v
            self.begin(s, 0, p, R)
        dt = .002
        # goal, heading and speed
        gx, gy = s['goal'][0]-p[0], s['goal'][1]-p[1]
        gd = atan2(gy, gx); e = wrap(gd-self.hd)
        self.hd = wrap(self.hd+clip(4*e, -P['yawrate'], P['yawrate'])*dt)
        off = abs(e)
        ya = wrap(yaw-self.hd); self.yad = getattr(self, 'yad', 0.); self.yad += (ya-self.yad)*dt/.35
        vt = P['vmax']*clip(1.25-off*.6, .35, 1)*clip(1.3-1.5*abs(self.yad), .3, 1)*clip(1.25-1.2*self.slip, .5, 1)
        self.vd += clip(vt-self.vd, -2*dt, P['vmax']/P['ramp']*dt)
        fx, fy = cos(self.hd), sin(self.hd)
        self.zr += clip(P['h']-self.zr, -.15*dt, .15*dt)
        # phase
        T = P['T'] if self.nstep > 1 else .22
        tau = (t-self.ts)*dt; st = self.st; sw = 1-st
        c = s['contact']            # left, right
        con = (c[1], c[0])
        if (tau > .6*T and con[sw]) or tau > T+.12:
            if self.nstep > 1: self.Te += .25*(clip(tau, .2, .45)-self.Te)
            self.begin(s, sw, p, R)
            st, sw = sw, st; tau = 0.; T = P['T']
        Te = self.Te if self.nstep > 1 else .2
        sd = 2*st-1                 # stance side sign
        qs = q[6*st:6*st+6]; dqs = dq[6*st:6*st+6]; qw = q[6*sw:6*sw+6]; dqw = dq[6*sw:6*sw+6]
        pos, axs, com, F = fk(p, R, sd, qs)
        # orientation bias from the flat stance foot
        ex = 0.
        up = F[2]
        ephi, eth = -up[1], up[0]   # small angle tilt of foot in the world: roll, pitch
        fc, fs = cos(yaw), sin(yaw)
        tr = -(up[1]*fc-up[0]*fs); tp = up[0]*fc+up[1]*fs
        if P['bias'] and con[st] and .08 < tau < .24 and abs(tr) < .2 and abs(tp) < .2:
            self.br += clip(tr, -.08, .08)*dt; self.bp += clip(tp, -.08, .08)*dt
        # how fast the stance foot slides over the floor
        if tau > .06 and self.fp is not None and con[st]:
            sv = sqrt((pos[0][0]-self.fp[0])**2+(pos[0][1]-self.fp[1])**2)/(t-self.fp[2])/dt if t-self.fp[2] >= 20 else None
            if sv is not None:
                self.slip += (min(sv, 2.)-self.slip)*.04/(1.5 if sv > self.slip else 4.); self.fp = (pos[0][0], pos[0][1], t)
        elif tau > .06: self.fp = (pos[0][0], pos[0][1], t)
        else: self.fp = None
        # capture point
        om = P['om']; Ct = add(p, mul(R[2], P['ct']))
        xi = (p[0]+v[0]/om, p[1]+v[1]/om)
        fyaw = atan2(F[0][1], F[0][0]); cf, sf = cos(fyaw), sin(fyaw)
        ank = pos[0]; cen = (ank[0]+.0235*cf, ank[1]+.0235*sf)
        eT = exp(om*Te); et = exp(om*min(tau, Te))
        vv = self.vd
        vx = v[0]*fx+v[1]*fy; vy = -v[0]*fy+v[1]*fx
        self.ivx = clip(self.ivx+P['ki']*(vv-vx)*dt, -.12, .12)
        self.ivy = clip(self.ivy+P['ki']*(0-vy)*dt, -.05, .05)
        bx = vv*Te/(eT-1) + self.ivx; by = P['width']/(eT+1)
        # reference inside the step, in heading frame relative to stance centre
        dx, dy = xi[0]-cen[0], xi[1]-cen[1]
        a_, l_ = dx*fx+dy*fy, -dx*fy+dy*fx
        ea = a_-bx*et; el = l_+sd*by*et
        k = P['kcop']
        wx_, wy_ = k*(ea*fx-el*fy), k*(ea*fy+el*fx)
        ca = clip(wx_*cf+wy_*sf, -.05, .038); cl = clip(-wx_*sf+wy_*cf, -.034, .034)
        # a foot that starts to tip is pushed flat again
        tfp = up[0]*cf+up[1]*sf; tfr = up[0]*sf-up[1]*cf
        ca -= clip(P['ktip']*tfp, -.08, .08); cl += clip(P['ktip']*tfr, -.05, .05)
        cop = (cen[0]+ca*cf-cl*sf, cen[1]+ca*sf+cl*cf, 0.)
        # touchdown prediction
        tr_ = max(Te-tau, 0.); eR = exp(om*tr_)
        xT = (cop[0]+(xi[0]-cop[0])*eR, cop[1]+(xi[1]-cop[1])*eR)
        tx, ty = xT[0]-bx*fx, xT[1]-bx*fy
        lat = -sd*by-self.ivy-P['kvy']*clip(vy, -1., 1.)*Te/(eT-1)
        tx += -lat*fy; ty += lat*fx
        # keep apart from the stance foot, and in reach
        dx, dy = tx-cen[0], ty-cen[1]
        a_, l_ = dx*fx+dy*fy, -dx*fy+dy*fx
        l_ = -sd*clip(-sd*l_, P['minsep'], .62); a_ = clip(a_, -.75, .95)
        tx, ty = cen[0]+a_*fx-l_*fy, cen[1]+a_*fy+l_*fx
        # within reach of the leg at touchdown
        hx, hy = p[0]+v[0]*tr_+.105*sd*sin(yaw), p[1]+v[1]*tr_-.105*sd*cos(yaw)
        ddx, ddy = tx-hx, ty-hy; dd = sqrt(ddx*ddx+ddy*ddy); lz = p[2]-.11
        rm = sqrt(max(.836**2-lz*lz, .04))
        if dd > rm:
            aa, ll = ddx*fx+ddy*fy, -ddx*fy+ddy*fx
            ll = clip(ll, -.8*rm, .8*rm); m = sqrt(rm*rm-ll*ll); aa = clip(aa, -m, m)
            tx, ty = hx+aa*fx-ll*fy, hy+aa*fy+ll*fx
        yT = yaw+clip(.8*wrap(self.hd-yaw)+clip(4*e, -1, 1)*P['yawrate']*.15, -.27, .27)
        tx -= .0235*cos(yT); ty -= .0235*sin(yT)
        if self.tgt is None: self.tgt = (tx, ty)
        g = dt/.012
        self.tgt = (self.tgt[0]+g*(tx-self.tgt[0]), self.tgt[1]+g*(ty-self.tgt[1]))
        # swing leg
        H = .008; qr = []; cm = []
        for i in (-1, 0, 1):
            a, yw = self.swingref(tau+i*H+.004, T, self.tgt, yT)
            pp = add(p, mul(v, i*H))
            qi = ik(pp, R, -sd, a, yw, yaw)
            qr.append(qi); cm.append(fk(pp, R, -sd, qi))
        qd = [(b-a)/(2*H) for a, b in zip(qr[0], qr[2])]
        ps, ax, cw, _ = fk(p, R, -sd, qw)
        fsw = (0., 0., 0.); mom = (0., 0., 0.); hipw = ps[3]
        ta = [0.]*6
        for i in range(3):
            ac = mul(add(sub(cm[0][2][i], cm[1][2][i]), sub(cm[2][2][i], cm[1][2][i])), 1/(H*H))
            n = sqrt(dot(ac, ac))
            if n > 90: ac = mul(ac, 90/n)
            f = mul((ac[0], ac[1], ac[2]+G), ML[i])
            fsw = sub(fsw, f)
            for j in range((0, 0, 0)[i], 6):
                if (i == 2) or (i == 1 and j >= 2) or (i == 0 and j >= 3):
                    ta[j] += dot(ax[j], cross(sub(cw[i], ps[j]), f))
        cmd = [0.]*12
        for j in range(6):
            tq = ta[j]+1.8*qd[j]+P['kp'][j]*(qr[1][j]-qw[j])+P['kd'][j]*(qd[j]-dqw[j])
            tq = clip(tq, -GEAR[j], GEAR[j])
            cmd[6*sw+j] = tq/GEAR[j]
            if j >= 3: mom = sub(mom, mul(ax[j], tq))
        # stance leg: the wanted wrench on the upper body
        K = add(mom, cross(sub(hipw, Ct), fsw))
        for i in range(3):
            K = add(K, cross(sub(com[i], Ct), (0, 0, -ML[i]*G)))
        ey = wrap(self.hd-yaw)
        kp_ = -K[0]*fs+K[1]*fc   # pitch part of the reaction: follow it only partly
        kp_ *= P['kc']-1; K = (K[0]-kp_*fs, K[1]+kp_*fc, K[2])
        er, ep = -roll, 0.03-pitch
        kp, kd = P['kpt'], P['kdt']
        # body x/y errors turned into the world
        mr, mp = kp[0]*er, kp[1]*ep
        Mx = mr*fc-mp*fs-kd[0]*ww[0]; My = mr*fs+mp*fc-kd[1]*ww[1]
        yr = clip(4*e, -P['yawrate'], P['yawrate'])
        Mz = clip(kp[2]*ey, -80, 80)+kd[2]*(yr-ww[2])
        ez = self.zr-p[2]
        self.iz[st] = clip(self.iz[st]+ez*dt*4000, -150, 700); iz0 = min(self.iz); izk = self.iz[st]-iz0
        Fz = clip(MTOT*G+iz0+P['kph']*ez-P['kdh']*v[2], 150, 1500)
        r = sub(cop, Ct)
        Fx = (My-K[1]+r[0]*Fz)/r[2]; Fy = (r[1]*Fz-(Mx-K[0]))/r[2]
        m = sqrt(Fx*Fx+Fy*Fy); lim = clip(P['mu']+.25-1.2*self.slip, .2, P['mu'])*Fz
        if m > lim: Fx *= lim/m; Fy *= lim/m
        fwz = ww[2]+axs[0][2]*dqs[0]+axs[1][2]*dqs[1]+axs[2][2]*dqs[2]+axs[3][2]*dqs[3]+axs[4][2]*dqs[4]+dqs[5]
        lm = P['mzl']*Fz/640
        Mf = clip(Mz-K[2]-(r[0]*Fy-r[1]*Fx), -lm, lm)+clip(P['kfs']*fwz, -lm, lm)
        FF = (Fx, Fy, Fz)
        for j in range(6):
            tq = -dot(axs[j], add(cross(sub(cop, pos[j]), FF), (0, 0, Mf)))
            if j == 2: tq *= 1+izk/Fz
            for i in range(3):
                if (i == 2) or (i == 1 and j >= 2) or (i == 0 and j >= 3):
                    tq += dot(axs[j], cross(sub(com[i], pos[j]), (0, 0, ML[i]*G)))
            tq += 1.8*dqs[j]*.7
            if j == 2 and qs[2] < .08: tq += 300*(.08-qs[2])
            cmd[6*st+j] = clip(tq/GEAR[j], -1, 1)
        # log
        if t % 10 == 0:
            self.buf.append([t, st, int(con[0]), int(con[1])]+[round(z, 3) for z in (p[0], p[1], p[2], vx, vy, v[2], roll, pitch, yaw, self.hd, ea, el, a_, l_,
                            tr, tp, self.br, self.bp, tau, Fx, Fy, Fz, qs[2], qw[2], vv, self.ivx, Mf, K[2], Mz, ww[2], fyaw, r[0]*Fy-r[1]*Fx, qs[5], qw[5], qr[1][5], self.slip, self.iz[0], self.iz[1])])
            if len(self.buf) >= 5:
                self.note = ';'.join(' '.join(map(str, b)) for b in self.buf); self.buf = []
        return cmd
