"""LIP foot placement + virtual-force stance leg + inverse-dynamics swing leg."""
import math
from math import sin, cos, atan2, sqrt
G = 9.81
A = 0.40
FOOT = 0.06
TMAX = (90, 140, 180, 180, 110, 80) * 2
LM = ((4.5, 1), (3.0, 2), (1.2, 3))

P = dict(V=1.82, T=0.21, z=0.865, W=0.12, m=48.4, hc=0.20, lift=0.075, acc=0.9,
         kz=90., dz=14., kpp=420., dpp=45., kpr=420., dpr=40., kyaw=120., dyaw=14., w=3.45, mzl=35., clr=.165, fsoft=9., mu=.75, ca=-.03, cb=.09)


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def mv(R, v):
    return (R[0][0]*v[0]+R[0][1]*v[1]+R[0][2]*v[2], R[1][0]*v[0]+R[1][1]*v[1]+R[1][2]*v[2],
            R[2][0]*v[0]+R[2][1]*v[1]+R[2][2]*v[2])


def mtv(R, v):
    return (R[0][0]*v[0]+R[1][0]*v[1]+R[2][0]*v[2], R[0][1]*v[0]+R[1][1]*v[1]+R[2][1]*v[2],
            R[0][2]*v[0]+R[1][2]*v[1]+R[2][2]*v[2])


def rot(yaw, p, r):
    cy, sy, cp, sp, cr, sr = cos(yaw), sin(yaw), cos(p), sin(p), cos(r), sin(r)
    return ((cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr), (sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr), (-sp, cp*sr, cp*cr))


def wrap(a):
    return (a+math.pi) % (2*math.pi)-math.pi


def fk(R, pos, q, s):
    """world points: hip, thigh com, shin com, foot com, knee, ankle; axes (6); foot axes"""
    c0, s0, c1, s1 = cos(q[0]), sin(q[0]), cos(q[1]), sin(q[1])
    ez = (R[0][2], R[1][2], R[2][2])
    hip = mv(R, (0., s*0.105, -0.06))
    hip = (pos[0]+hip[0], pos[1]+hip[1], pos[2]+hip[2])
    ax = mv(R, (c0, s0, 0.))
    ay = mv(R, (-s0*c1, c0*c1, s1))
    az = mv(R, (s0*s1, -c0*s1, c1))   # leg-plane up axis

    def d(a, l):   # point at distance l below along rotated leg
        k, n = -l*sin(a), -l*cos(a)
        return (k*ax[0]+n*az[0], k*ax[1]+n*az[1], k*ax[2]+n*az[2])
    a1, a2 = q[2], q[2]+q[3]
    t = d(a1, A)
    knee = (hip[0]+t[0], hip[1]+t[1], hip[2]+t[2])
    u = d(a2, A)
    ank = (knee[0]+u[0], knee[1]+u[1], knee[2]+u[2])
    thc = (hip[0]+.45*t[0], hip[1]+.45*t[1], hip[2]+.45*t[2])
    shc = (knee[0]+.45*u[0], knee[1]+.45*u[1], knee[2]+.45*u[2])
    a3 = a2+q[4]
    c, sn = cos(a3), sin(a3)
    fx = (c*ax[0]-sn*az[0], c*ax[1]-sn*az[1], c*ax[2]-sn*az[2])
    f0 = (sn*ax[0]+c*az[0], sn*ax[1]+c*az[1], sn*ax[2]+c*az[2])
    c, sn = cos(q[5]), sin(q[5])
    fy = (c*ay[0]+sn*f0[0], c*ay[1]+sn*f0[1], c*ay[2]+sn*f0[2])
    fz = (c*f0[0]-sn*ay[0], c*f0[1]-sn*ay[1], c*f0[2]-sn*ay[2])
    ftc = (ank[0]+.035*fx[0]-.035*fz[0], ank[1]+.035*fx[1]-.035*fz[1], ank[2]+.035*fx[2]-.035*fz[2])
    return dict(o=(hip, hip, hip, knee, ank, ank), ax=(ez, ax, ay, ay, ay, fx), c=(None, thc, shc, ftc),
                ank=ank, fx=fx, fy=fy, fz=fz)


def ik(R, pos, tgt, s, q0, toe=0.):
    hip = mv(R, (0., s*0.105, -0.06))
    v = mtv(R, (tgt[0]-pos[0]-hip[0], tgt[1]-pos[1]-hip[1], tgt[2]-pos[2]-hip[2]))
    c0, s0 = cos(q0), sin(q0)
    x, y, z = c0*v[0]+s0*v[1], -s0*v[0]+c0*v[1], v[2]
    q1 = clamp(atan2(y, -z), -.48, .48)
    lz = sqrt(y*y+z*z)
    L = clamp(sqrt(x*x+lz*lz), .35, .797)
    k = 2*math.acos(L/(2*A))
    q2 = atan2(-x, lz)-k/2
    n = mtv(R, (0., 0., 1.))
    n = (c0*n[0]+s0*n[1], -s0*n[0]+c0*n[1], n[2])
    c1, s1 = cos(q1), sin(q1)
    n = (n[0], c1*n[1]+s1*n[2], -s1*n[1]+c1*n[2])
    b = -math.asin(clamp(n[1], -1, 1))
    a = atan2(n[0], n[2])+toe
    return [q0, q1, clamp(q2, -1.3, .95), k, clamp(a-q2-k, -.78, .78), clamp(b, -.43, .43)]


JN = ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')
DEG = math.pi/180


def flat(d, pre, out):
    for k, v in d.items():
        k = pre+str(k).lower()
        if isinstance(v, dict):
            flat(v, k+'/', out)
        else:
            out[k] = v


def unit(name, v):
    n = name.split('/')[-1]
    if n.endswith('mdeg'):
        k = DEG/1000
    elif n.endswith(('deg', 'dps', 'deg_s', 'degps')):
        k = DEG
    elif n.endswith(('mrad', 'mrps', 'mm', 'mmps', 'mm_s', 'mrad_s')):
        k = .001
    elif n.endswith(('cm', 'cmps', 'cm_s')):
        k = .01
    else:
        k = 1.
    return [float(x)*k for x in v] if isinstance(v, (list, tuple)) else float(v)*k


def translate(m):
    """the newer telemetry format -> the documented one"""
    f = {}
    flat(m, '', f)

    def get(*pre):
        for p in pre:
            for k, v in f.items():
                n = k.split('/')[-1]
                if n == p or n.startswith(p+'_'):
                    return unit(k, v)
        raise KeyError(pre[0])
    st = {}
    st['roll'], st['pitch'], st['yaw'] = get('roll'), get('pitch'), get('yaw')
    st['wx'], st['wy'], st['wz'] = get('gyro', 'omega', 'w')
    st['x'], st['y'], st['z'] = get('x'), get('y'), get('z')
    st['vx'], st['vy'], st['vz'] = get('v', 'vel', 'velocity')
    q, dq = [], []
    for sd in (('l_', 'left_'), ('r_', 'right_')):
        for j in JN:
            a = b = None
            for k, v in f.items():
                h = '/'+k
                if any('/'+x+j in h for x in sd):
                    n = k.split('/')[-1]
                    if 'vel' in n or 'dq' in n or 'speed' in n:
                        b = unit(k, v)
                    elif 'pos' in n or 'angle' in n or n.startswith('q'):
                        a = unit(k, v)
            q.append(a+0.)
            dq.append(b+0.)
    st['q'], st['dq'] = q, dq
    c = [None, None]
    for k, v in f.items():
        n = k.split('/')[-1]
        if n in ('left', 'l', 'left_contact', 'l_contact'):
            c[0] = int(bool(v))
        elif n in ('right', 'r', 'right_contact', 'r_contact'):
            c[1] = int(bool(v))
    st['contact'] = c
    st['goal'] = get('waypoint', 'goal', 'target')
    st['t'] = int(f.get('seq', f.get('t', f.get('tick', 0))))
    w = str(f.get('state', f.get('status', 'ok'))).lower()
    st['status'] = 'ok' if w == 'ok' else 'down'
    return st


class Controller:
    def __init__(self):
        self.note = ""
        self.u = [0.]*12
        self.bp = self.br = 0.
        self.buf = []
        self.reset()

    def reset(self):
        self.first = True
        self.t0 = None

    def begin(self, st):
        self.first = False
        self.t0 = st['t']
        self.psi = st['yaw']
        self.v = [st['vx'], st['vy']]
        self.zi = 0.
        self.pi = 0.
        self.cv = [st['vx'], st['vy']]
        self.vc = 0.
        self.E = 0.
        self.cap = getattr(self, 'cap', 1.1)-.1    # a fall counts as trouble too
        self.side = 1          # stance side: +1 left
        self.ts = st['t']-0.
        self.p0 = None
        self.tgt = None
        self.nstep = 0
        self.blend = 0.
        self.slip = 0.

    def act(self, st):
        try:
            if 'status' not in st or 'q' not in st:
                st = translate(st)
            self.u = self._act(st)
        except Exception as e:
            self.note = repr(e)[:80]+' '+repr(st)[:1500].replace('|', '/')
        return self.u

    def _act(self, st):
        if st['status'] != 'ok':
            self.first = True
            return [0.]*12
        if self.first:
            self.begin(st)
        p = P
        dt = .002
        yaw, pitch, roll = st['yaw'], st['pitch']-self.bp, st['roll']-self.br
        R = rot(yaw, pitch, roll)
        pos = (st['x'], st['y'], st['z'])
        q, dq = st['q'], st['dq']
        self.v[0] += .3*(st['vx']-self.v[0])
        self.v[1] += .3*(st['vy']-self.v[1])
        vx, vy = self.v
        w = p['w']
        T = p['T']
        # ---- route
        gx, gy = st['goal'][0]-pos[0], st['goal'][1]-pos[1]
        want = atan2(gy, gx)
        e = wrap(want-self.psi)
        self.psi = wrap(self.psi+clamp(2.5*e, -1.1, 1.1)*dt)
        # never let the walking direction run far away from where the body points
        e2 = wrap(self.psi-yaw)
        if abs(e2) > .55:
            self.psi = wrap(yaw+(.55 if e2 > 0 else -.55))
        vt = p['V']*clamp(1.25-abs(e)*.8, .3, 1.)
        # ease off while the body is being thrown about
        x = max(abs(wrap(self.psi-yaw)), 2.5*abs(roll), 2.*abs(pitch-.06))
        self.E += (min(x, 1.)-self.E)*dt/.35
        # and cruise slower for a while after repeated trouble
        self.cap = clamp(self.cap+dt*(-.12 if self.E > .4 else .01), .75, 1.)
        vt *= self.cap*clamp(1.-2.0*(self.E-.27), .5, 1.)
        self.vc += clamp(vt-self.vc, -2.5*dt, p['acc']*dt)
        cp, sp = cos(self.psi), sin(self.psi)
        # ---- legs
        L = {1: fk(R, pos, q[0:6], 1), -1: fk(R, pos, q[6:12], -1)}
        s = self.side
        now = (st['t']-self.ts)*dt
        con = {1: st['contact'][0], -1: st['contact'][1]}
        if (now > .62*T and con[-s]) or now > 1.6*T:
            s = self.side = -s
            self.ts = st['t']
            now = 0.
            self.p0 = None
            self.nstep += 1
        S, W = L[s], L[-s]
        # the loaded foot lies flat, so its apparent tilt is the bias of roll and pitch
        if .3*T < now < .7*T and con[s] and not con[-s]:
            cy, sy = cos(yaw), sin(yaw)
            a = cy*S['fz'][0]+sy*S['fz'][1]
            b = sy*S['fz'][0]-cy*S['fz'][1]
            if abs(a) < .35 and abs(b) < .35:
                g = dt/.15
                self.bp = clamp(self.bp+g*clamp(a, -.12, .12), -.4, .4)
                self.br = clamp(self.br+g*clamp(b, -.12, .12), -.4, .4)
        if self.p0 is None:
            self.p0 = W['ank']
            self.tgt = None
        # ---- torso com, approx total com = pelvis
        up = (R[0][2], R[1][2], R[2][2])
        om = mv(R, (st['wx'], st['wy'], st['wz']))
        tc = (p['hc']*up[0], p['hc']*up[1], p['hc']*up[2])
        tv = cross(om, tc)
        M = 31.
        mcx, mcy, mvx, mvy = M*tc[0], M*tc[1], M*tv[0], M*tv[1]
        for sd, j in ((1, 0), (-1, 6)):
            f = L[sd]
            for m, k in LM:
                b = f['c'][k]
                r = (b[0]-pos[0], b[1]-pos[1], b[2]-pos[2])
                t = cross(om, r)
                ux, uy = t[0], t[1]
                for i in range(k+2 if k < 3 else 6):
                    o, a = f['o'][i], f['ax'][i]
                    rx, ry, rz = b[0]-o[0], b[1]-o[1], b[2]-o[2]
                    d = dq[j+i]
                    ux += d*(a[1]*rz-a[2]*ry)
                    uy += d*(a[2]*rx-a[0]*rz)
                mcx += m*r[0]
                mcy += m*r[1]
                mvx += m*ux
                mvy += m*uy
                M += m
        cx, cy = pos[0]+mcx/M, pos[1]+mcy/M
        vx += mvx/M
        vy += mvy/M
        self.cv[0] += .3*(vx-self.cv[0])
        self.cv[1] += .3*(vy-self.cv[1])
        vx, vy = self.cv
        # ---- foot placement by LIP, in route frame, relative to stance ankle (+mid foot)
        ax, ay = S['ank'][0]+.03*S['fx'][0], S['ank'][1]+.03*S['fx'][1]
        dx, dy = cx-ax, cy-ay
        dl, dn = cp*dx+sp*dy, -sp*dx+cp*dy
        vl, vn = cp*vx+sp*vy, -sp*vx+cp*vy
        rem = clamp(T-now, 0., T)
        c, h = math.cosh(w*rem), math.sinh(w*rem)
        el, evl = dl*c+vl/w*h, dl*w*h+vl*c
        en, evn = dn*c+vn/w*h, dn*w*h+vn*c
        c, h = math.cosh(w*T), math.sinh(w*T)
        ve = self.vc*T/2*w/math.tanh(w*T/2)
        fl = -(ve-evl*c)/(w*h)                 # foot - com at touchdown
        vne = s*w*p['W']/2*math.tanh(w*T/2)    # next stance side is -s
        fn = -(vne-evn*c)/(w*h)
        fl = clamp(fl, -.35, .42)
        ny = en+fn                              # relative to stance foot
        inw = clamp(-s*wrap(atan2(S['fx'][1], S['fx'][0])-self.psi), 0., .8)   # stance toes turned inwards
        ny = -s*clamp(-s*ny, .13+.10*inw, .48)
        nl = el+fl-.03
        tx, ty = ax+cp*nl-sp*ny, ay+sp*nl+cp*ny
        if self.tgt is None:
            self.tgt = [tx, ty]
        g = .08
        self.tgt[0] += g*(tx-self.tgt[0])
        self.tgt[1] += g*(ty-self.tgt[1])
        # ---- swing leg
        vpos = (st['vx'], st['vy'], st['vz'])
        qy = clamp(wrap(self.psi-yaw), -.35, .35)
        i0 = 6 if s == 1 else 0
        cur0 = q[i0]
        qs = []
        D = .012
        z0 = self.p0[2]
        q0a = getattr(self, 'q0a', cur0)
        q0a += clamp(qy-q0a, -12*dt, 12*dt)
        if now == 0.:
            q0a = cur0
        self.q0a = q0a
        wrol = st['wx']
        wpit = cos(roll)*st['wy']-sin(roll)*st['wz']
        wyaw = (cos(roll)*st['wz']+sin(roll)*st['wy'])/max(.4, cos(pitch))
        # keep the swing foot clear of the stance foot when passing it
        sx, sy = S['ank'][0], S['ank'][1]
        mid = -s*(-sp*(.5*(self.p0[0]+self.tgt[0])-sx)+cp*(.5*(self.p0[1]+self.tgt[1])-sy))
        bump = -s*clamp(p['clr']+.14*inw-mid, 0., .15)
        for k in (-1, 0, 1):
            tt = now+k*D
            f = clamp(tt/(T*.97), 0., 1.)
            sm = f*f*f*(10-15*f+6*f*f)
            sm = .75*sm+.25*(f*f*(3-2*f))
            zz = z0+(FOOT-z0)*sm+p['lift']*(sin(math.pi*min(1., f**.85)))**1.2 if f < 1 else FOOT-.5*(tt-T*.97)
            bb = bump*sin(math.pi*sm)**2
            tg = (self.p0[0]+sm*(self.tgt[0]-self.p0[0])-sp*bb, self.p0[1]+sm*(self.tgt[1]-self.p0[1])+cp*bb, zz)
            pp = (pos[0]+k*D*vpos[0], pos[1]+k*D*vpos[1], pos[2]+k*D*vpos[2])
            Rk = R if k == 0 else rot(yaw+k*D*wyaw, pitch+k*D*wpit, roll+k*D*wrol)
            qs.append((ik(Rk, pp, tg, -s, clamp(q0a-k*D*wyaw*(abs(qy) < .34), -.4, .4)), pp, Rk))
        F = [fk(a[2], a[1], a[0], -s) for a in qs]
        tsw = [0.]*6
        F1 = F[1]
        fs = [0., 0., 0.]
        for m, k in LM:
            a, b, cc = F[0]['c'][k], F[1]['c'][k], F[2]['c'][k]
            acc = [clamp((a[i]-2*b[i]+cc[i])/D/D, -120, 120) for i in range(3)]
            acc[2] += G
            fo = (m*acc[0], m*acc[1], m*acc[2])
            fs = [fs[0]+fo[0], fs[1]+fo[1], fs[2]+fo[2]]
            for i in range(6):
                if k == 1 and i > 2 or k == 2 and i > 3:
                    continue
                o = F1['o'][i]
                r = (b[0]-o[0], b[1]-o[1], b[2]-o[2])
                tsw[i] += dot(F1['ax'][i], cross(r, fo))
        KP = (150., 600., 700., 450., 80., 60.)
        KD = (6., 24., 28., 14., 2.5, 2.)
        qa, qb, qc = qs[0][0], qs[1][0], qs[2][0]
        for i in range(6):
            qd = clamp((qc[i]-qa[i])/(2*D), -18, 18)
            qdd = clamp((qc[i]-2*qb[i]+qa[i])/D/D, -350, 350)
            tsw[i] += KP[i]*(qb[i]-q[i0+i])+KD[i]*(qd-dq[i0+i])+1.8*qd+.08*qdd
            m = TMAX[i]
            tsw[i] = clamp(tsw[i], -m, m)
        # ---- stance wrench
        ez = p['z']-pos[2]
        self.zi = clamp(self.zi+ez*dt*25., -2., 6.)
        fz = p['m']*(G+p['kz']*ez-p['dz']*st['vz']+self.zi)
        fz = clamp(fz, 120., 1100.)
        # CoP inside the foot
        # reference speed over the step
        tau = clamp(now, 0, T)-T/2
        vref = self.vc*T/2*w/math.sinh(w*T/2)*math.cosh(w*tau)
        cpx = clamp(.03+.12*(vl-vref)+.05*clamp(now/T-.5, 0, .5), p['ca'], p['cb'])
        vnr = -s*w*p['W']/2/math.cosh(w*T/2)*math.sinh(w*tau)
        cpy = clamp(.15*(vn-vnr), -.035, .035)
        fx3, fy3, fz3, an = S['fx'], S['fy'], S['fz'], S['ank']
        cop = tuple(an[i]+cpx*fx3[i]+cpy*fy3[i]-FOOT*fz3[i] for i in range(3))
        com = tuple(pos[i]+p['hc']*up[i] for i in range(3))
        r = (cop[0]-com[0], cop[1]-com[1], cop[2]-com[2])
        # desired moment on the torso, heading frame
        cw, sw = cos(yaw), sin(yaw)
        self.pi = clamp(self.pi+(.04-pitch)*dt*300., -60., 20.)
        mpy = self.pi+p['kpp']*(.04-pitch)-p['dpp']*st['wy']
        mpx = p['kpr']*(0.-roll)-p['dpr']*st['wx']
        # reaction of the swing leg on the torso
        sr = [0., 0., 0.]
        for i in range(3):
            a = F1['ax'][i]
            for j in range(3):
                sr[j] += tsw[i]*a[j]
        mx = cw*mpx-sw*mpy+sr[0]
        my = sw*mpx+cw*mpy+sr[1]
        # weight of the swing leg hangs at its hip
        hp = F1['o'][0]
        hr = cross((hp[0]-com[0], hp[1]-com[1], hp[2]-com[2]), fs)
        mx += hr[0]
        my += hr[1]
        mz = p['kyaw']*wrap(self.psi-yaw)-p['dyaw']*st['wz']+clamp(sr[2]+hr[2], -40, 40)
        hgt = -r[2]
        # keep friction for turning: move the pressure point forward instead of pushing hard
        fx, fy = -(my+r[0]*fz)/hgt, (mx-r[1]*fz)/hgt
        fw = cw*fx+sw*fy
        ex = abs(fw)-p['fsoft']*fz
        if ex > 0:
            c2 = clamp(cpx+(ex if fw > 0 else -ex)*hgt/fz, -.055, .125)-cpx
            cop = tuple(cop[i]+c2*fx3[i] for i in range(3))
            r = (cop[0]-com[0], cop[1]-com[1], cop[2]-com[2])
        fx = -(my+r[0]*fz)/hgt
        fy = (mx-r[1]*fz)/hgt
        lim = p['mu']*fz
        n = sqrt(fx*fx+fy*fy)
        if n > lim:
            fx *= lim/n
            fy *= lim/n
        mz = clamp(mz-(r[0]*fy-r[1]*fx), -p['mzl'], p['mzl'])
        f = (fx, fy, fz)
        tst = [0.]*6
        j0 = 0 if s == 1 else 6
        for i in range(6):
            o = S['o'][i]
            m = cross((cop[0]-o[0], cop[1]-o[1], cop[2]-o[2]), f)
            tst[i] = -dot(S['ax'][i], (m[0], m[1], m[2]+mz))+1.0*dq[j0+i]*(i < 4)
        if q[j0+3] < .05:
            tst[3] += 200*(.05-q[j0+3])-4*dq[j0+3]
        u = [0.]*12
        for i in range(6):
            u[j0+i] = clamp(tst[i]/TMAX[i], -1, 1)
            u[i0+i] = clamp(tsw[i]/TMAX[i], -1, 1)
        if st['t'] % 10 == 0:
            self.buf.append(' '.join('%.5g' % x for x in (st['t']*dt, s, now, vl, vn, vref, vnr, pos[2], pitch, roll, wrap(self.psi-yaw), fl, fn,
                                     W['ank'][2], qb[2]-q[i0+2], qb[3]-q[i0+3], qb[1]-q[i0+1], fx, fy, fz, mz, con[1], con[-1], wrap(atan2(S['fx'][1],S['fx'][0])-self.psi), st['wz'], sr[2]+hr[2], an[0], an[1], self.vc, self.E)))
            self.buf = self.buf[-5:]
            self.note = '|'.join(self.buf)
        return u
