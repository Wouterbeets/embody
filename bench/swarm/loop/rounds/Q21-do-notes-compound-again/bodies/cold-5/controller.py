import math
from math import sin, cos, atan2, sqrt, exp
TMAX = [90., 140., 180., 180., 110., 80.] * 2
LO = [math.radians(a) for a in (-25, -28, -75, -5, -45, -25)] * 2
HI = [math.radians(a) for a in (25, 28, 55, 115, 45, 25)] * 2
G = 9.81
L1 = L2 = 0.40
HY, HZ = 0.105, -0.061
SOLE = 0.06
MT, MTH, MSH, MFT = 31., 4.5, 3., 1.2
MASS = MT + 2 * (MTH + MSH + MFT)


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def add(a, b, k=1.):
    return (a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2])


def mul(A, B):
    return tuple(tuple(A[i][0]*B[0][j]+A[i][1]*B[1][j]+A[i][2]*B[2][j] for j in range(3)) for i in range(3))


def mv(A, v):
    return tuple(A[i][0]*v[0]+A[i][1]*v[1]+A[i][2]*v[2] for i in range(3))


def T(A):
    return tuple(zip(*A))


def Rx(a):
    c, s = cos(a), sin(a)
    return ((1., 0., 0.), (0., c, -s), (0., s, c))


def Ry(a):
    c, s = cos(a), sin(a)
    return ((c, 0., s), (0., 1., 0.), (-s, 0., c))


def Rz(a):
    c, s = cos(a), sin(a)
    return ((c, -s, 0.), (s, c, 0.), (0., 0., 1.))


def col(A, j):
    return (A[0][j], A[1][j], A[2][j])


JN = [a+b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
D = math.pi/180


def translate(s):
    """state as the new firmware words it -> the documented one"""
    im, od, jo = s['imu'], s['odom'], s['joints']
    g = im['gyro_dps']; v = od['v_mps']
    return dict(t=s['seq'], x=od['x_m'], y=od['y_m'], z=od['z_m'], vx=v[0], vy=v[1], vz=v[2],
                roll=im['roll_deg']*D, pitch=im['pitch_deg']*D, yaw=im['yaw_deg']*D, wx=g[0]*D, wy=g[1]*D, wz=g[2]*D,
                q=[jo[n]['pos_deg']*D for n in JN], dq=[jo[n]['vel_dps']*D for n in JN],
                contact=[int(s['feet']['left']), int(s['feet']['right'])], goal=s['nav']['waypoint'],
                status='down' if str(s['state']).lower() == 'down' else 'ok')


def translate2(s):
    b, j = s['base'], s['joints']
    p, v, a, g = b['pos'], b['vel'], b['rpy'], b['gyro']
    return dict(t=s['seq'], x=p[0], y=p[1], z=p[2], vx=v[0], vy=v[1], vz=v[2], roll=a[0], pitch=a[1], yaw=a[2],
                wx=g[0], wy=g[1], wz=g[2], q=j['pos'], dq=j['vel'], contact=[int(s['feet']['L']), int(s['feet']['R'])],
                goal=s['nav']['goal'], status='down' if str(s['state']).lower() == 'down' else 'ok')


KEYS = ['t', 'x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz', 'q', 'dq', 'contact', 'goal', 'status']
KEYS = KEYS[:1]+KEYS[1:13]+KEYS[13:]


def leaves(o, p=''):
    out = {}
    if isinstance(o, dict):
        for k, v in o.items():
            out.update(leaves(v, p+'.'+str(k)))
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            out.update(leaves(v, p+'.'+str(i)))
    elif o is not None:
        out[p] = o
    return out


def flat(st):
    f = {k: st[k] for k in KEYS[1:13]}
    for k in ('q', 'dq', 'contact', 'goal'):
        for i, v in enumerate(st[k]):
            f['%s.%d' % (k, i)] = v
    return f


def comp(k, p):
    """does the path name the same component (joint, axis, side) as the key?"""
    t = p.strip('.').split('.')
    if '.' in k:
        g, i = k.split('.'); i = int(i)
        if t[-1] == k[-1] or t[-1] == str(i):
            return True
        if g == 'contact':
            return any(a.startswith('lr'[i]) for a in t[1:])
        if g == 'goal':
            return t[-1].startswith('xy'[i])
        name = [('hip', 'yaw'), ('hip', 'roll'), ('hip', 'pitch'), ('knee',), ('ankle', 'pitch'), ('ankle', 'roll')][i % 6]
        side = 'l' if i < 6 else 'r'
        for n, a in enumerate(t):
            ctx = '.'.join(t[max(0, n-1):n+1])
            if all(w in ctx for w in name) and (a.startswith(side) or a.endswith('_'+side) or (n and t[n-1].startswith(side))):
                return True
        return False
    ax = {'x': 0, 'y': 1, 'z': 2, 'roll': 0, 'pitch': 1, 'yaw': 2}[k if k in ('roll', 'pitch', 'yaw') else k[-1]]
    return t[-1] == str(ax) or ('roll', 'pitch', 'yaw')[ax] in t[-1] or t[-1].split('_')[0].endswith('xyz'[ax])


def kind(k):
    """noise scale and words that go with a quantity"""
    if k[0] == 'q':
        return .02, ('pos', 'q', 'ang', 'joint', 'motor')
    if k[:2] == 'dq':
        return .5, ('vel', 'dq', 'dps', 'speed', 'rate', 'joint')
    if k[0] == 'c':
        return .5, ('feet', 'foot', 'contact', 'touch')
    if k[0] == 'g':
        return .01, ('goal', 'way', 'nav', 'target')
    if k[0] == 'v':
        return .1, ('vel', 'v', 'speed')
    if k[0] == 'w':
        return .4, ('gyro', 'w', 'rate', 'omega')
    if k in 'xyz':
        return .02, ('pos', 'odom', 'base', k)
    return .02, ('rpy', 'imu', 'att', 'roll', 'pitch', 'yaw', 'euler')


class Leg:
    """Kinematics of one leg, relative to the pelvis, world axes."""
    def __init__(s, Rb, q, side):
        s.hip = mv(Rb, (0., side*HY, HZ))
        A0 = mul(Rb, Rz(q[0])); A1 = mul(A0, Rx(q[1])); A2 = mul(A1, Ry(q[2]))
        A3 = mul(A2, Ry(q[3])); A4 = mul(A3, Ry(q[4])); A5 = mul(A4, Rx(q[5]))
        y = col(A1, 1)
        s.ax = (col(Rb, 2), col(A0, 0), y, y, y, col(A4, 0))
        s.knee = add(s.hip, col(A2, 2), -L1)
        s.ank = add(s.knee, col(A3, 2), -L2)
        s.org = (s.hip, s.hip, s.hip, s.knee, s.ank, s.ank)
        s.R = A5
        s.cth = add(s.hip, col(A2, 2), -.2)
        s.csh = add(s.knee, col(A3, 2), -.2)
        s.Rb = Rb
        s.cft = add(s.ank, add(tuple(.03*c for c in col(A5, 0)), col(A5, 2), -.04))

    def vel(s, dq, w):
        """ankle velocity relative to the pelvis"""
        v = cross(w, s.ank)
        for j in range(4):
            v = add(v, cross(s.ax[j], add(s.ank, s.org[j], -1.)), dq[j])
        return v

    def mom(s, dq, w):
        """momentum of the leg relative to the pelvis"""
        out = (0., 0., 0.)
        for c, m, n in ((s.cth, MTH, 3), (s.csh, MSH, 4), (s.cft, MFT, 6)):
            v = cross(w, c)
            for j in range(n):
                v = add(v, cross(s.ax[j], add(c, s.org[j], -1.)), dq[j])
            out = add(out, v, m)
        return out

    def tau(s, F, p, Mz):
        out = []
        for j in range(6):
            o = s.org[j]; a = s.ax[j]
            m = cross(add(p, o, -1.), F)
            t = -(dot(a, m) + a[2]*Mz)
            for c, mm, first in ((s.cth, MTH, 3), (s.csh, MSH, 4), (s.cft, MFT, 6)):
                if j < first:
                    # a . ((c-o) x (0,0,-mg))
                    dx, dy = c[0]-o[0], c[1]-o[1]
                    t += mm*G*(a[0]*dy - a[1]*dx)
            out.append(t)
        return out


def ik(Rb, side, p, yawrel, pitchf=0.):
    """joint angles for an ankle at p (relative to pelvis, heading axes), foot flat, yaw yawrel in heading axes"""
    v = mv(T(Rb), p)
    v = (v[0], v[1]-side*HY, v[2]-HZ)
    q0 = clamp(yawrel, -.4, .4)
    v = mv(Rz(-q0), v)
    q1 = atan2(v[1], -v[2])
    z = -sqrt(v[1]**2+v[2]**2)
    d = clamp(sqrt(v[0]**2+z*z), .35, .797)
    kn = math.acos(clamp((d*d-2*L1*L1)/(2*L1*L1), -1, 1))
    q2 = atan2(-v[0], -z) - kn/2
    M = mul(T(mul(mul(Rb, Rz(q0)), Rx(q1))), mul(Rz(yawrel), Ry(pitchf)))
    a = atan2(-M[2][0], M[0][0])
    return [q0, q1, q2, kn, a-q2-kn, atan2(-M[1][2], M[1][1])]


class P:
    lead = .5; yr = .9; ki = 1500.; boost = .4; sep = .12
    ksw = 1.; mzl = 45; lm = 0.; mff = 0.; cxl = .07; cyl = .03; kcx = .5; kcy = .4; rf = 1
    kv = .5
    ue = 0.92; meff = 4.; Ts = 0.27; vmax = 2.0; acc = .8; W = .12; zd = .82; hc = 0.10; cop = 0.035
    zc = 1.0; ctr = 0.12
    kpz = 3500.; kdz = 800.; kpr = 350.; kdr = 35.; kpy = 90.; kdy = 12.; lean = 0.04
    KP = [150., 350., 400., 350., 80., 60.]
    KD = [6., 14., 16., 10., 2.5, 2.]


class Controller:
    def __init__(self):
        self.note = ""
        self.buf = []
        self.iz = [0., 0.]
        self.weak = 0.; self.nfall = 0
        self.nt = 0; self.good = None; self.map = None; self.cost = {}; self.ncost = 0
        self.reset(None)

    def reset(self, st):
        self.mode = 'shift'
        self.acf = 0.
        self.stance = 1      # index of stance leg (0 left 1 right)
        self.tph = 0.
        self.yaw0 = 0.
        self.v = 0.3
        self.vf = None
        self.va = [0., 0.]
        self.qdp = None
        self.p0 = None
        self.swr = (0., 0., 0.)
        self.old = 0.
        self.yawd = None
        self.t0 = None
        self.down = False
        self.steps = 0

    def guess(self, raw):
        """unknown wording: match its numbers to the last state understood"""
        lv = leaves(raw)
        if self.good is None:
            return None
        if self.map is None or any(p not in lv for p, _ in self.map.values()):
            if self.map is not None:
                self.map = None; self.ncost = 0; self.cost = {}
            if self.ncost > 0 and any(p not in lv for _, p, _ in self.cost):
                self.cost = {}; self.ncost = 0
            ref = flat(self.good)
            for k, v0 in ref.items():
                sig, hint = kind(k)
                for p, v in lv.items():
                    if isinstance(v, str):
                        continue
                    toks = p.lower()
                    for sc in (1., D, .001, -1., -D):
                        c = min(abs(sc*v-v0)/sig, 20.)
                        if self.ncost == 0:
                            c += 0. if any(h in toks for h in hint) else 25.
                            c += 0. if comp(k, toks) else 25.
                            c += 0. if sc == 1. else 6. if sc < 0 else .5
                            if (sc == D) != ('deg' in toks or 'dps' in toks) and abs(sc) in (1., D):
                                c += 10.
                        self.cost[k, p, sc] = self.cost.get((k, p, sc), 0.)+c
            self.ncost += 1
            if self.ncost < 4:
                return None
            self.map = {}
            used = set()
            for (k, p, sc), c in sorted(self.cost.items(), key=lambda a: a[1]):
                if k not in self.map and p not in used:
                    self.map[k] = (p, sc); used.add(p)
            self.cost = {}; self.ncost = 0
        f = {k: sc*float(lv[p]) for k, (p, sc) in self.map.items()}
        txt = ' '.join(str(v).lower() for v in lv.values() if isinstance(v, str))
        fallen = any(w in txt for w in ('down', 'fall', 'limp')) or any(
            v is True for p, v in lv.items() if 'fall' in p.lower() or 'down' in p.lower())
        st = {k: f.get(k, self.good[k]) for k in KEYS[1:13]}
        for k, n in (('q', 12), ('dq', 12), ('contact', 2), ('goal', 2)):
            st[k] = [f.get('%s.%d' % (k, i), self.good[k][i]) for i in range(n)]
        st['t'] = self.good['t']+1
        st['status'] = 'down' if fallen else 'ok'
        return st

    def act(self, st):
        self.raw = st
        try:
            return self._act(st)
        except Exception as e:
            self.note = 'ERR ' + repr(e) + repr(st)
            return None

    def _act(self, st):
        self.nt += 1
        try:
            if 'q' not in st:
                st = translate2(st) if 'base' in st else translate(st)
        except Exception:
            st = None
        if st is None or not all(k in st for k in KEYS):
            st = self.guess(self.raw)
            if st is None:
                return None
        self.good = st
        dt = .002
        if st['status'] != 'ok':
            self.nfall += not self.down
            self.down = True; self.note = ''
            return [0.]*12
        if self.down:
            self.buf = []; self.note = ''
            self.reset(st)
        t = st['t']*dt
        if self.t0 is None:
            self.t0 = t
        q, dq = st['q'], st['dq']
        yaw = st['yaw']; roll = st['roll']; pitch = st['pitch']
        cy, sy = cos(yaw), sin(yaw)
        # heading axes: x forward, y left, origin at the pelvis
        vx = cy*st['vx']+sy*st['vy']; vy = -sy*st['vx']+cy*st['vy']; vz = st['vz']
        if self.vf is None:
            self.vf = [st['vx'], st['vy']]
        Rb = mul(Ry(pitch), Rx(roll))
        w = mv(Rb, (st['wx'], st['wy'], st['wz']))
        legs = [Leg(Rb, q[:6], 1), Leg(Rb, q[6:], -1)]
        # centre of mass
        c = add((0., 0., 0.), col(Rb, 2), .0)
        c = tuple(MT*k*P.ctr for k in col(Rb, 2))
        for l in legs:
            c = add(add(add(c, l.cth, MTH), l.csh, MSH), l.cft, MFT)
        com = tuple(k/MASS for k in c)
        h = st['z']+com[2]
        # its velocity, legs included
        m = tuple(MT*k for k in cross(w, tuple(P.ctr*k for k in col(Rb, 2))))
        m = add(add(m, legs[0].mom(dq[:6], w)), legs[1].mom(dq[6:], w))
        cvx, cvy = vx+P.lm*m[0]/MASS, vy+P.lm*m[1]/MASS
        a = .25
        self.vf[0] += a*(cy*cvx-sy*cvy-self.vf[0]); self.vf[1] += a*(sy*cvx+cy*cvy-self.vf[1])
        fvx = cy*self.vf[0]+sy*self.vf[1]; fvy = -sy*self.vf[0]+cy*self.vf[1]
        om = sqrt(G/P.zc)
        # the way to go
        gx, gy = st['goal'][0]-st['x'], st['goal'][1]-st['y']
        want = atan2(gy, gx)
        if self.yawd is None:
            self.yawd = yaw; self.yawf = yaw
        self.yawd = wrap(self.yawd+clamp(wrap(want-self.yawd), -P.yr*dt, P.yr*dt))
        self.yawf = wrap(self.yawf+dt/.25*wrap(yaw-self.yawf))
        self.yawd = wrap(self.yawf+clamp(wrap(self.yawd-self.yawf), -P.lead, P.lead))
        if self.mode == 'shift':
            # hardly any turning on the spot
            if self.tph < .01:
                self.yaw0 = yaw
            self.yawd = wrap(self.yaw0+clamp(wrap(self.yawd-self.yaw0), -.2, .2))
        ey = wrap(self.yawd-yaw)
        off = abs(wrap(want-self.yawd))
        vt = P.vmax*clamp(1.2-off*.9, .4, 1.)
        a = dt/.35
        self.va[0] += a*(self.vf[0]-self.va[0]); self.va[1] += a*(self.vf[1]-self.va[1])
        vav = (self.va[0]*cos(self.yawd)+self.va[1]*sin(self.yawd))
        vt = min(vt*(1-.12*self.weak)*max(.8, 1-.08*max(0, self.nfall-1)), vav+.8)
        self.v += clamp(vt-self.v, -1.5*dt, P.acc*dt)
        rel = wrap(self.yawd-yaw)
        rel = clamp(rel, -.9, .9)
        vc = self.v+clamp(P.kv*(self.v-vav), -.4, P.boost)-.6*max(0., vav-1.7)
        vd = (vc*cos(rel), vc*sin(rel))
        # capture point relative to the pelvis, heading axes
        xi = (com[0]+fvx/om, com[1]+fvy/om)
        s, o = self.stance, 1-self.stance
        so = 1 if o == 0 else -1     # side sign of the swing leg
        self.tph += dt
        con = st['contact']
        Ts = P.Ts

        def foot(i, fx=P.cop):
            l = legs[i]
            return add(add(l.ank, col(l.R, 2), -SOLE), col(l.R, 0), fx)
        if self.mode == 'shift':
            # both feet down, push the weight over the first stance foot
            tgt = foot(s)
            k = clamp(.5+(3. if self.tph > .3 else 0)*(xi[1]*-so+.0+.12)*.5, .05, .95)
            # centre of pressure towards the swing foot throws the body to the stance foot
            share = [0., 0.]
            share[o] = k if self.tph > .3 else .5
            share[s] = 1-share[o]
            if self.tph > .4 and xi[1]*so > .045:
                # tipping the other way (a leg is not giving what is asked): take that one
                self.stance, s, o = o, o, s
                so = -so
                share.reverse()
            if self.tph > .3 and (xi[1]*-so > .045 or self.tph > 1.2):
                self.mode = 'walk'; self.tph = 0.; self.p0 = None
        if self.mode == 'walk':
            if (self.tph > .55*Ts and con[o]) or self.tph > Ts+.22:
                self.stance, s, o = o, o, s
                so = -so
                self.old = 1.
                self.tph = 0.
                self.p0 = None
                self.qdp = None
                self.steps += 1
            self.old = max(0., self.old-dt/.025)
            share = [0., 0.]
            share[s] = 1-self.old*.8
            share[o] = self.old*.8
        cmd = [0.]*12
        F = None
        swinging = self.mode == 'walk' and self.old <= 0.
        Msw = (0., 0., 0.)
        yawff = 0.
        fs = foot(s)
        # steering of the pressure point inside the foot
        dbg = 0.
        if swinging:
            l = legs[o]
            if self.p0 is None:
                self.ts0 = self.tph
                self.p0 = (st['x']+cy*l.ank[0]-sy*l.ank[1], st['y']+sy*l.ank[0]+cy*l.ank[1], st['z']+l.ank[2])
                self.tf = None
                self.sy0 = clamp(q[o*6], -.4, .4)
                self.acf = 0.
            rem = max(Ts-self.tph, 0.)
            e = exp(om*rem)
            xe = (fs[0]+(xi[0]-fs[0])*e, fs[1]+(xi[1]-fs[1])*e)
            eT = exp(om*Ts)
            ce, se = cos(clamp(ey, -.8, .8)), sin(clamp(ey, -.8, .8))
            bw = so*P.W/(eT+1)
            tx = xe[0]-vd[0]*Ts/(eT-1)-se*bw-P.cop
            ty = xe[1]-vd[1]*Ts/(eT-1)+ce*bw
            # limits, seen from where the pelvis will be
            px, py = fvx*rem, fvy*rem
            tx = clamp(tx, px-.45, px+.5)
            sa = legs[s].ank
            # keep the feet apart across the travel direction
            dx, dy = tx-sa[0], ty-sa[1]
            la = (-se*dx+ce*dy)*so
            k = (clamp(la, P.sep, .5)-la)*so
            tx -= se*k; ty += ce*k
            ty = clamp(ty, py+so*HY-.33, py+so*HY+.33)
            wx, wy = st['x']+cy*tx-sy*ty, st['y']+sy*tx+cy*ty
            if self.tf is None:
                self.tf = [wx, wy]
            self.tf[0] += .08*(wx-self.tf[0]); self.tf[1] += .08*(wy-self.tf[1])
            u = clamp((self.tph-self.ts0)/(Ts*P.ue-self.ts0), 0., 1.)
            Tu = Ts*P.ue-self.ts0
            b = u*u*(3-2*u)
            acc = (6-12*u if 0 < u < 1 else 0.)/(Tu*Tu)
            self.acf += .2*(acc-self.acf)
            Ax = P.meff*self.acf*(self.tf[0]-self.p0[0]); Ay = P.meff*self.acf*(self.tf[1]-self.p0[1])
            Af = (cy*Ax+sy*Ay, -sy*Ax+cy*Ay, 0.)
            X = self.p0[0]+b*(self.tf[0]-self.p0[0]); Y = self.p0[1]+b*(self.tf[1]-self.p0[1])
            u2 = clamp((self.tph-self.ts0)/(Ts-self.ts0), 0., 1.)
            z0 = self.p0[2]
            Z = z0+(SOLE-z0)*b+P.hc*(sin(math.pi*u2)**1.0 if u2 < 1 else 0)*(1 if u2 < .5 else 1)
            if self.tph > Ts:
                Z -= .8*(self.tph-Ts)
            X -= st['x']; Y -= st['y']
            tgt = (cy*X+sy*Y, -sy*X+cy*Y, Z-st['z'])
            qd = ik(Rb, so, tgt, self.sy0+(clamp(ey, -.35, .35)-self.sy0)*b)
            for j in range(6):
                qd[j] = clamp(qd[j], LO[j]+.02, HI[j]-.02)
            if self.qdp is None:
                self.qdp = qd; self.qdv = list(dq[o*6:o*6+6])
            g0 = l.tau((0., 0., 0.), l.ank, 0.)
            g = l.tau((-P.mff*Af[0], -P.mff*Af[1], 0.), l.ank, 0.)
            yawff = (l.ank[0]-com[0])*Af[1]-(l.ank[1]-com[1])*Af[0]
            for j in range(6):
                v = (qd[j]-self.qdp[j])/dt
                self.qdv[j] += .15*(clamp(v, -15, 15)-self.qdv[j])
                tq = P.KP[j]*(qd[j]-q[o*6+j])+P.KD[j]*(self.qdv[j]-dq[o*6+j])+1.8*self.qdv[j]+g[j]
                tq = clamp(tq, -TMAX[j], TMAX[j])
                cmd[o*6+j] = tq
                if j < 3:
                    Msw = add(Msw, l.ax[j], tq-g0[j])
            self.qdp = qd
            dbg = tgt[0]-l.ank[0]
        self.swr = tuple(k+.2*(clamp(m, -70, 70)-k) for k, m in zip(self.swr, Msw))
        # wanted force and moment on the body
        # one weak leg shows as a lopsided height correction: walk taller, which spares the knee
        weak = clamp((abs(self.iz[0]-self.iz[1])-35.)/40., 0., 1.)
        self.weak += .002*(weak-self.weak)
        zd = P.zd+.03*self.weak
        if self.mode == 'shift':
            zd = .9+(P.zd-.9)*clamp(self.tph/.4, 0, 1)
        if self.mode == 'walk':
            self.iz[s] = clamp(self.iz[s]+P.ki*(zd-st['z'])*dt, -80., 220.)
        Fz = MASS*G+clamp(P.kpz*(zd-st['z']), -250, 350)-P.kdz*vz+self.iz[s]*(1-self.old)+self.iz[o]*self.old
        Fz = clamp(Fz, .2*MASS*G, 1.8*MASS*G)
        lean = P.lean*self.v/2
        Mx = clamp(-P.kpr*roll-P.kdr*w[0], -90, 90)+self.swr[0]
        My = clamp(P.kpr*(lean-pitch)-P.kdr*w[1], -80, 80)+P.ksw*self.swr[1]
        # pressure point
        fo = foot(o)
        cx = cyy = 0.
        if self.mode == 'shift':
            cx = clamp(1.5*(xi[0]-fs[0])-0*.02, -.07, .08)
        else:
            # where the capture point should be now, relative to the foot
            eT = exp(om*Ts); et = exp(om*min(self.tph, Ts))
            rx = vd[0]*Ts/(eT-1)*et
            ry = (vd[1]*Ts/(eT-1)+so*P.W/(eT+1))*et
            cx = clamp(P.kcx*(xi[0]-fs[0]-rx), -P.cxl, P.cxl)
            cyy = clamp(P.kcy*(xi[1]-fs[1]-ry), -P.cyl, P.cyl)
        r = tuple(share[s]*a+share[o]*b for a, b in zip(fs, fo))
        r = (r[0]+cx-com[0], r[1]+cyy-com[1], -h)
        Fx = -(My+r[0]*Fz)/h
        Fy = (Mx-r[1]*Fz)/h
        Fx = clamp(Fx, -.6*Fz, .6*Fz); Fy = clamp(Fy, -.5*Fz, .5*Fz)
        Mz = clamp(P.kpy*ey-P.kdy*w[2], -30, 30)+clamp(yawff, -15, 15)-P.rf*(r[0]*Fy-r[1]*Fx)
        Mz = clamp(Mz, -P.mzl, P.mzl)
        for i in (0, 1):
            k = share[i]
            if k <= 0 or (i == o and swinging):
                continue
            l = legs[i]
            f = foot(i)
            tq = l.tau((k*Fx, k*Fy, k*Fz), (f[0]+cx, f[1]+cyy, f[2]), k*Mz)
            for j in range(6):
                cmd[i*6+j] = tq[j]
            # keep the sole from spinning
            cmd[i*6+4] -= 1.*dq[i*6+4]
            cmd[i*6+5] -= 1.*dq[i*6+5]
            # knee kept off its stop
            if q[i*6+3] < .12:
                cmd[i*6+3] += 250*(.12-q[i*6+3])
        if st['t'] % 10 == 0:
            va = legs[s].vel(dq[s*6:s*6+6], w)
            self.buf.append('%d %.3f %d%d %.2f %.2f z%.3f p%.2f r%.2f v%.2f,%.2f xi%.2f,%.2f T%.2f,%.2f e%.2f y%.2f,%.2f w%.1f M%.0f,%.0f q%.2f,%.2f F%.0f,%.0f,%.0f s%.1f h%.3f i%.0f,%.0f' % (
                s, self.tph, con[0], con[1], share[s], self.v, st['z'], pitch, roll, fvx, fvy, xi[0]-fs[0], xi[1]-fs[1],
                (self.cx if 0 else cx), cyy, dbg, yaw, ey, w[2], Mz, yawff, q[s*6], q[o*6], Fx, Fy, Fz, math.hypot(va[0]+vx, va[1]+vy), st['z']+fs[2], self.iz[0], self.iz[1]))
            self.buf = self.buf[-5:]
            self.note = '\n'.join(self.buf)
        return [clamp(c/m, -1., 1.) for c, m in zip(cmd, TMAX)]
