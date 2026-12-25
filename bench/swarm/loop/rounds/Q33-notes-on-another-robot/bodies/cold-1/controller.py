import math
sin, cos, atan2, sqrt, exp = math.sin, math.cos, math.atan2, math.sqrt, math.exp

P = dict(
    v=1.25, T=0.32, copm=0.035, cxt=0.045, dfm=50., hmax=0.25, lf=0.03, lo=0.02, z=0.90, W=0.16, pmin=0.15, ka=0.35, hT=0.22, xT=0.0, lift=0.07,
    KpR=(500., 600., 70.), KdR=(50., 60., 12.), cmx=0.03, cmy=0.035, kcy=1.2, KpS=500., KdS=34., kL=2.7, HG=0.067,
    Kz=120., Dz=16., mu=0.8, kcop=0.8, ff=1.0, ki=0.1, wo=2.0, mzmax=29., ffz=0.8, ffy=1.0, KiR=(600., 1200.), sd=1.0, se=0.95, acc=0.8, pitch=0.03, pred=0.006, yawrate=0.7, dirmax=0.08, kil=0.03, ilm=0.05,
)
LT, LS, HF = 0.48, 0.36, 0.06
HY, HZ = 0.105, -0.05
MT, MTH, MSH, MF = 41.6, 6.1, 4.1, 1.6
MTOT = MT + 2 * (MTH + MSH + MF)
G = 9.81
TMAX = (60., 95., 240., 240., 190., 120.)          # ankle roll .. hip yaw
LO = [math.radians(a) for a in (-15, -45, -5, -75, -28, -25)]
HI = [math.radians(a) for a in (15, 45, 115, 55, 28, 25)]


def clamp(a, lo, hi):
    return lo if a < lo else hi if a > hi else a


def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def mv(c, v):  # matrix kept as three columns
    x, y, z = c
    return (x[0] * v[0] + y[0] * v[1] + z[0] * v[2], x[1] * v[0] + y[1] * v[1] + z[1] * v[2], x[2] * v[0] + y[2] * v[1] + z[2] * v[2])
def rx(R, a):
    c, s = cos(a), sin(a); x, y, z = R
    return (x, add(mul(y, c), mul(z, s)), add(mul(z, c), mul(y, -s)))
def ry(R, a):
    c, s = cos(a), sin(a); x, y, z = R
    return (add(mul(x, c), mul(z, -s)), y, add(mul(z, c), mul(x, s)))
def rz(R, a):
    c, s = cos(a), sin(a); x, y, z = R
    return (add(mul(x, c), mul(y, s)), add(mul(y, c), mul(x, -s)), z)
I3 = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
def rpy(r, p, y): return rx(ry(rz(I3, y), p), r)


def fk(pel, R, q, side):
    """q = ankle roll, ankle pitch, knee, hip pitch, hip roll, hip yaw. Returns joint axes, joint origins, ankle, foot R, link coms"""
    hip = add(pel, mv(R, (0., side * HY, HZ)))
    R1 = rz(R, q[5]); R2 = rx(R1, q[4]); R3 = ry(R2, q[3])
    knee = add(hip, mul(R3[2], -LT))
    R4 = ry(R3, q[2]); ank = add(knee, mul(R4[2], -LS))
    R5 = ry(R4, q[1]); R6 = rx(R5, q[0])
    ax = (R5[0], R2[1], R2[1], R2[1], R1[0], R[2])
    og = (ank, ank, knee, hip, hip, hip)
    cth = add(hip, mul(R3[2], -0.45 * LT)); csh = add(knee, mul(R4[2], -0.45 * LS))
    cf = add(ank, mv(R6, (0.0235, 0., -0.035)))
    return ax, og, ank, R6, (cth, csh, cf)


NJ = (3, 2, 0)   # first joint index (from the foot) that moves thigh, shin, foot
MASS = (MTH, MSH, MF)
IROT = (0.12, 0.05, 0.006)


def ljac(ax, og, coms):
    J = []
    for l in range(3):
        J.append([cross(ax[j], sub(coms[l], og[j])) if j >= NJ[l] else None for j in range(6)])
    return J


def ik(pel, R, ank, Rf, side):
    hip = add(pel, mv(R, (0., side * HY, HZ)))
    d = sub(hip, ank)
    r = (dot(Rf[0], d), dot(Rf[1], d), dot(Rf[2], d))
    C = sqrt(dot(r, r)); C = clamp(C, 0.40, 0.8385)
    ck = (LT * LT + LS * LS - C * C) / (2 * LT * LS)
    k = math.pi - math.acos(clamp(ck, -1, 1))
    al = math.asin(clamp(LT * sin(math.pi - k) / C, -1, 1))
    ar = atan2(r[1], r[2])
    ap = -atan2(r[0], sqrt(r[1] ** 2 + r[2] ** 2)) - al
    Q = ry(rx(Rf, -ar), -(ap + k))
    m = lambda i, j: dot(R[i], Q[j])
    hy = atan2(-m(0, 1), m(1, 1))
    hr = atan2(m(2, 1), -m(0, 1) * sin(hy) + m(1, 1) * cos(hy))
    hp = atan2(-m(2, 0), m(2, 2))
    q = [ar, ap, k, hp, hr, hy]
    return [clamp(q[i], LO[i] + 0.01, HI[i] - 0.01) for i in range(6)]


def smooth(s):
    s = clamp(s, 0., 1.)
    return trap(s) if s < 0.5 else 1 - trap(1 - s)
def trap(s):
    if s < .1: return 25 / 3 * s ** 3
    if s < .4: return 1 / 120 + .25 * (s - .1) + 2.5 * (s - .1) ** 2
    return .5 - (2 * (.5 - s) - 25 / 3 * (.5 - s) ** 3)
def dsm(s):
    if s >= 1: return 0.
    if s > .5: s = 1 - s
    if s < .1: return 25 * s * s
    if s < .4: return .25 + 5 * (s - .1)
    return 2 - 25 * (.5 - s) ** 2


def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi


class Controller:
    def __init__(self):
        self.note = ""
        self.buf = []
        self.hist = []; self.legz = {1: 0., -1: 0.}
        self.bias = [0., 0.]
        self.nstep = 0
        self.off = [0., 0.]; self.dz = 0.
        # I(s) = int_s^1 e^{w T (1-r)} S''(r) dr / T : effect of swinging the leg on the divergent point
        n = 100; T = P['T']; om = 3.3
        dS = dsm; se = P['se']
        self.tab = [0.] * (n + 1)
        acc = 0.
        for i in range(n - 1, -1, -1):
            r0 = i / n / se; r1 = (i + 1) / n / se
            acc += exp(om * T * (1 - (i + .5) / n)) * (dS(r1) - dS(r0)) / se / T
            self.tab[i] = acc
        self.reset(None)

    def reset(self, s):
        self.on = False; self.wadj = 0.; self.exl = 0.; self.hr = 0.; self.hn = None; self.dist = 0.
        self.Mi = [0., 0.] if s is None else [0.98 * a for a in self.Mi]
        self.vh = None; self.F = (0., 0., MTOT * G); self.dz = 0.
        self.off = [0., 0.] if s is None else [0.98 * a for a in self.off]
        self.vcmd = 0.
        self.iv = [0., 0.]
        self.ground = 0.

    def begin(self, st, t, legs, yaw):
        self.st = st          # +1 left, -1 right is the stance leg
        self.t0 = t
        self.p0 = legs[-st][2]
        self.y0 = atan2(legs[-st][3][0][1], legs[-st][3][0][0])
        self.u = None
        self.hc = self.hn if self.hn is not None else yaw
        self.hn = wrap(self.head + self.hr * P['T'])
        self.nstep += 1
        self.air = 0; self.es = [0., 0]

    def swingpos(self, tau, u, T):
        s = tau / T; HG = P['HG']
        S = smooth(s / P['se'])
        p0 = self.p0
        if s < 0.4: f = 0.5 - 0.5 * cos(math.pi * s / 0.4); z = p0[2] + (HG + P['lift'] - p0[2]) * f
        elif s < 1: g = (s - 0.4) / 0.6; z = HG + P['lift'] * (1 - g * g * (2.2 - 1.2 * g))
        else: z = HG - 0.35 * (tau - T)
        return (p0[0] + (u[0] - p0[0]) * S, p0[1] + (u[1] - p0[1]) * S, max(z, HG - 0.06)), S

    def act(self, s):
        try:
            if 'status' in s and 'q' in s and 'goal' in s and 'roll' in s:
                self.last = s
            else:
                s = self.parse(s)
        except Exception as e:
            self.note = "PARSE " + repr(e) + repr(s)[:3000]
            return None
        return self.act_(s)

    def parse(self, raw):
        """Newer firmware sends the same numbers under other names, units and nesting."""
        flat = {}
        def walk(o, path):
            if isinstance(o, dict):
                for k, x in o.items(): walk(x, path + [str(k).lower()])
            else: flat['/'.join(path)] = o
        walk(raw, [])
        if not getattr(self, 'shown', 0): self.rawnote = repr(raw)[:2500]; self.shown = 1
        def toks(p): return p.replace('/', '_').replace('.', '_').replace('-', '_').split('_')
        def scale(p):
            t = toks(p)
            if any(x in t for x in ('deg', 'dps', 'degs', 'degrees')): return math.pi / 180
            if 'mrad' in t or 'mm' in t or 'mmps' in t or 'mms' in t: return 1e-3
            if 'cm' in t or 'cmps' in t or 'cms' in t: return 1e-2
            return 1.
        def find(names, n=0, inc=(), exc=()):
            """value of the first path having one of the names as a token; n = list length (0 scalar)"""
            for nm in names:
                for p, x in flat.items():
                    tk = toks(p)
                    if nm not in tk or any(e in tk for e in exc) or (inc and not any(i in tk for i in inc)): continue
                    if (n and isinstance(x, (list, tuple)) and len(x) == n) or (not n and not isinstance(x, (list, tuple))):
                        k = scale(p)
                        return [float(a) * k for a in x] if n else x if isinstance(x, str) else float(x) * k
            return None
        out = {}
        J = ('joint', 'joints', 'motors', 'motor', 'actuators', 'legs')
        out['t'] = next((int(flat[p]) for p in flat if toks(p)[-1] in ('t', 'seq', 'tick', 'ticks', 'n', 'step')), self.last['t'] + 1)
        st = next((x for p, x in flat.items() if isinstance(x, str) and toks(p)[-1] in ('status', 'state', 'mode', 'health')), 'ok')
        out['status'] = 'down' if any(w in st.lower() for w in ('down', 'fall', 'fell', 'limp')) else 'ok'
        V = ('vel', 'v', 'velocity', 'speed', 'mps', 'linvel', 'twist', 'qd', 'dq', 'dps', 'rate', 'rates', 'gyro')
        for keys, names, exc in (
                (('x', 'y', 'z'), ('pos', 'position', 'xyz', 'p'), J + V), (('vx', 'vy', 'vz'), ('vel', 'v', 'velocity', 'linvel', 'mps'), J + ('gyro', 'ang')),
                (('roll', 'pitch', 'yaw'), ('rpy', 'euler', 'attitude', 'orientation'), J + ('gyro',)),
                (('wx', 'wy', 'wz'), ('gyro', 'omega', 'angvel', 'w', 'rates'), J)):
            L = find(names, 3, (), exc)
            for i, k in enumerate(keys):
                a = find((k,), 0, (), J + ('nav', 'goal', 'waypoint') + (V if k in 'xyz' or i < 0 else ()))
                out[k] = L[i] if L is not None else a if a is not None else None
        pn = ('pos', 'position', 'q', 'angle', 'angles', 'rad', 'deg'); vn = ('vel', 'velocity', 'dq', 'qd', 'speed', 'dps', 'rate', 'v')
        q = find(pn, 12, (), vn); dq = find(vn, 12)
        if q is None:
            q = []; dq = []
            for sd in (('r', 'right'), ('l', 'left')):
                for part in (('ankle', 'roll'), ('ankle', 'pitch'), ('knee',), ('hip', 'pitch'), ('hip', 'roll'), ('hip', 'yaw')):
                    a = b = None
                    for p, x in flat.items():
                        tk = toks(p)
                        if not any(z in tk for z in sd) or any(z not in tk for z in part): continue
                        k = scale(p)
                        if isinstance(x, (list, tuple)): a, b = float(x[0]) * k, float(x[1]) * k
                        elif any(z in tk for z in vn): b = float(x) * k
                        else: a = float(x) * k
                    q.append(a); dq.append(b)
        if not hasattr(self, 'swap'):
            o = self.last['q']; e = lambda c: sum(abs(x - y) for x, y in zip(c, o))
            self.swap = e(q[6:] + q[:6]) < 0.6 * e(q)
        if self.swap: q = q[6:] + q[:6]; dq = dq[6:] + dq[:6]
        out['q'] = q; out['dq'] = dq
        F = ('feet', 'foot', 'contact', 'contacts', 'touch')
        c = find(F, 2)
        if c is None: c = [find(('left', 'l'), 0, F, J), find(('right', 'r'), 0, F, J)]
        out['contact'] = [1 if (x is not None and x > 0.5) else 0 for x in c]
        g = find(('goal', 'waypoint', 'target', 'wp', 'nav', 'next'), 2)
        if g is None: g = [find((k,), 0, ('nav', 'goal', 'waypoint', 'target', 'wp')) for k in 'xy']
        out['goal'] = g
        for k, x in out.items():
            if x is None or (isinstance(x, list) and None in x): raise ValueError(k)
        self.last = out
        return out

    def act_(self, s):
        if s['status'] != 'ok':
            if self.on:
                self.reset(s)
                # what was learnt during the last moments before a fall is wrong: go back about 2 s
                h_ = self.hist[-5] if len(self.hist) >= 5 else ([0., 0.], [0., 0.], [0., 0.], 0.)
                self.hist = self.hist[:-4] if len(self.hist) >= 5 else []
                self.bias = list(h_[0]); self.off = list(h_[1]); self.Mi = list(h_[2]); self.dz = h_[3]
            return [0.] * 12
        t = s['t'] / 500.
        pr = P['pred']
        dq = s['dq']
        q = [a + b * pr for a, b in zip(s['q'], dq)]
        roll, pitch, yaw = s['roll'] - self.bias[0], s['pitch'] - self.bias[1], s['yaw']
        R0 = rpy(roll, pitch, yaw)
        w = mv(R0, (s['wx'], s['wy'], s['wz']))
        cy, sy = cos(yaw), sin(yaw)
        roll += pr * (w[0] * cy + w[1] * sy); pitch += pr * (-w[0] * sy + w[1] * cy); yaw += pr * w[2]
        R = rpy(roll, pitch, yaw)
        v = (s['vx'], s['vy'], s['vz'])
        pel = (s['x'] + pr * v[0], s['y'] + pr * v[1], s['z'] + pr * v[2])
        legs = {}
        for side, o in ((-1, 0), (1, 6)):
            legs[side] = fk(pel, R, q[o:o + 6], side)
        # whole-body CoM and its velocity
        ct = add(pel, mv(R, (P['xT'], 0., P['hT'])))
        c = mul(ct, MT); cv = mul(add(v, cross(w, sub(ct, pel))), MT)
        jac = {}
        for side, o in ((-1, 0), (1, 6)):
            ax, og, ank, Rf, coms = legs[side]
            J = jac[side] = ljac(ax, og, coms)
            for l in range(3):
                c = add(c, mul(coms[l], MASS[l]))
                vl = add(v, cross(w, sub(coms[l], pel)))
                for j in range(NJ[l], 6): vl = add(vl, mul(J[l][j], dq[o + j]))
                cv = add(cv, mul(vl, MASS[l]))
        c = mul(c, 1 / MTOT); cv = mul(cv, 1 / MTOT)

        # disturbance observer: constant unexplained CoM acceleration = CoM offset / wrong mass
        cy, sy = cos(yaw), sin(yaw)
        if self.vh is None: self.vh = cv; self.cnt = 0
        self.cnt += 1
        wo = P['wo']; dt = 0.002
        e = sub(cv, self.vh)
        kd = (G / 0.9)
        ox, oy = self.off
        doff = (kd * (ox * cy - oy * sy), kd * (ox * sy + oy * cy), self.dz)
        F_ = self.F
        self.vh = tuple(self.vh[i] + dt * (F_[i] / MTOT - (G if i == 2 else 0.) + doff[i] + 2 * wo * e[i]) for i in range(3))
        if self.cnt > 100:
            g_ = dt * wo * wo
            self.off[0] = clamp(ox + g_ / kd * (e[0] * cy + e[1] * sy), -.15, .15)
            self.off[1] = clamp(oy + g_ / kd * (-e[0] * sy + e[1] * cy), -.1, .1)
            self.dz = clamp(self.dz + g_ * e[2], -5., 3.)
            # the two legs may differ (a weak knee): height error at mid stance, learnt per leg
            if 0.06 < t - self.t0 < 0.26:
                self.legz[self.st] = clamp(self.legz[self.st] + 3.0 * dt * P['Kz'] * (P['z'] - pel[2]) * 0.5, -1.5, 5.)
        ox, oy = self.off
        coff = (ox * cy - oy * sy, ox * sy + oy * cy)

        gx, gy = s['goal'][0] - pel[0], s['goal'][1] - pel[1]
        want = atan2(gy, gx)
        if not self.on:
            self.on = True; self.head = yaw; self.vcmd = 0.; self.tstart = t; self.vf = [0., 0.]
            self.begin(-1 if c[1] * cy - c[0] * sy < pel[1] * cy - pel[0] * sy else 1, t, legs, yaw)
        err = wrap(want - self.head)
        self.hr += clamp(clamp(err * 2., -P['yawrate'], P['yawrate']) - self.hr, -.005, .005)
        self.head = wrap(self.head + self.hr / 500.)
        self.head = yaw + clamp(wrap(self.head - yaw), -P['hmax'], P['hmax'])
        self.dist = max(self.dist * 0.9985, clamp(abs(wrap(yaw - self.head)) * 4 - 0.4, 0., .6), clamp(abs(roll) * 4 - 0.4, 0., .6), clamp(abs(pitch) * 4 - 0.7, 0., .6))
        vgoal = P['v'] * (1 - self.dist) * clamp(1.1 * cos(err), 0.4, 1.); want = self.head + clamp(wrap(want - self.head), -P['dirmax'], P['dirmax'])
        self.vcmd += clamp(vgoal - self.vcmd, -1.5 / 500, P['acc'] / 500)

        T = P['T']
        contact = {1: s['contact'][0], -1: s['contact'][1]}
        tau_s = t - self.t0
        if s['t'] % 250 == 0: self.hist.append((list(self.bias), list(self.off), list(self.Mi), self.dz))
        if (contact[-self.st] and tau_s > 0.6 * T) or tau_s > T + 0.15:
            self.begin(-self.st, t, legs, yaw); tau_s = 0.
        st = self.st; sw = -st
        hx, hy = cos(self.head), sin(self.head)
        fwd = lambda a, b: a * hx + b * hy
        lat = lambda a, b: -a * hy + b * hx
        # velocity integral, in the heading frame
        gwx, gwy = cos(want), sin(want)
        a = 1 / (500 * 0.35)
        self.vf[0] += a * (cv[0] - self.vf[0]); self.vf[1] += a * (cv[1] - self.vf[1])
        vdx, vdy = self.vcmd * gwx, self.vcmd * gwy
        self.iv[0] = clamp(self.iv[0] + P['ki'] / 500 * (self.vcmd - fwd(*self.vf)), -0.5, 0.5)
        self.iv[1] = clamp(self.iv[1] + P['kil'] / 500 * (lat(vdx, vdy) - lat(*self.vf)), -P['ilm'], P['ilm'])
        vx_ = fwd(vdx, vdy) + self.iv[0]; vy_ = lat(vdx, vdy) + self.iv[1]

        ax, og, ank, Rf, coms = legs[st]
        fx = (Rf[0][0], Rf[0][1]); n = sqrt(fx[0] ** 2 + fx[1] ** 2); fx = (fx[0] / n, fx[1] / n)
        fyw = atan2(fx[1], fx[0])
        # tilt bias from the flat stance foot
        if contact[st] and 0.25 * T < tau_s < 0.7 * T and t - self.tstart > 0.5:
            nn = Rf[2]
            self.bias[1] = clamp(self.bias[1] + (nn[0] * cy + nn[1] * sy) / (500 * 0.5), -.35, .35)
            self.bias[0] = clamp(self.bias[0] - (-nn[0] * sy + nn[1] * cy) / (500 * 0.5), -.35, .35)

        h = clamp(c[2], 0.6, 1.2)
        om = sqrt(G / h)
        xi = (c[0] + coff[0] + cv[0] / om, c[1] + coff[1] + cv[1] / om)
        pn = (ank[0] + 0.02 * fx[0], ank[1] + 0.02 * fx[1])
        eT = exp(om * T)
        kD = P['kL'] / (h * MTOT * om)
        tb = self.tab[int(clamp(tau_s / T, 0., 1.) * 100)]
        Dfull = kD * self.tab[0] * 2 * vx_ * T
        bx = (vx_ * T - Dfull) / (eT - 1)
        dl = fwd(self.lastu[0] - self.p0[0], self.lastu[1] - self.p0[1]) if self.u else 2 * vx_ * T
        Drem = kD * tb * dl
        by = P['W'] / (1 + eT)
        byv = vy_ * T / (eT - 1)
        tr = max(T - tau_s, 0.)
        # reference divergent point now, and CoP correction
        e_now = exp(om * min(tau_s, T))
        d = (xi[0] - pn[0], xi[1] - pn[1])
        cc, sc = cos(self.hc), sin(self.hc); cn, sn = cos(self.hn), sin(self.hn)
        ex = d[0] * cc + d[1] * sc - (bx + vx_ * T - kD * tb * 2 * vx_ * T) * exp(-om * max(T - tau_s, 0.))
        ey = -d[0] * sc + d[1] * cc - (-st * by + byv) * e_now
        k = P['kcop']
        if 0.04 < tau_s < 0.12: self.es[0] -= st * ey; self.es[1] += 1
        elif tau_s >= 0.12 and self.es[1]:
            m_ = self.es[0] / self.es[1]; self.es = [0., 0]
            if self.nstep > 2: self.wadj = clamp(self.wadj - P['ka'] * clamp(m_, -.08, .08), -.10, .05)
        self.exl += (clamp(ex, -.15, .15) - self.exl) / 1000.
        ddx, ddy = k * (ex - self.exl), P['kcy'] * ey
        wx_, wy_ = ddx * cc - ddy * sc, ddx * sc + ddy * cc
        cx = clamp(wx_ * fx[0] + wy_ * fx[1], -P['cmx'], P['cmx'])
        cyy = clamp(-wx_ * fx[1] + wy_ * fx[0], -P['cmy'], P['cmy'])
        p = (pn[0] + cx * fx[0] - cyy * fx[1], pn[1] + cx * fx[1] + cyy * fx[0], 0.)
        # next footstep
        er = exp(om * tr)
        ux = p[0] + (xi[0] - p[0]) * er; uy = p[1] + (xi[1] - p[1]) * er
        lx = Drem * hx - 0.02 * cn - (bx * cn - (-sw * by + byv - sw * self.wadj) * sn)
        ly = Drem * hy - 0.02 * sn - (bx * sn + (-sw * by + byv - sw * self.wadj) * cn)
        rlx = fwd(ux - ank[0] + lx, uy - ank[1] + ly)
        rly = lat(ux - ank[0] + lx, uy - ank[1] + ly)
        rlx -= P['lf'] * clamp(self.vcmd / 1.1, 0., 1.3); rly -= sw * P['lo']
        rlx = clamp(rlx, -0.6, 0.95)
        rly = sw * clamp(sw * rly, 0.12, 0.55)
        u = (ank[0] + rlx * hx - rly * hy, ank[1] + rlx * hy + rly * hx)
        if self.u is None: self.u = u
        else:
            a = 0.12
            self.u = (self.u[0] + a * (u[0] - self.u[0]), self.u[1] + a * (u[1] - self.u[1]))
        u = self.lastu = self.u
        # swing leg
        D = 0.006
        qs = []
        dyaw = wrap(yaw + clamp(wrap(self.hn - yaw), -0.2, 0.2) - self.y0)
        for i in (-1, 0, 1):
            pos, S = self.swingpos(max(tau_s + i * D, 0.), u, T)
            fa = fwd(pos[0] - ank[0], pos[1] - ank[1]); la = sw * lat(pos[0] - ank[0], pos[1] - ank[1])
            bump = (P['pmin'] - la) * max(0., 1 - (fa / 0.3) ** 2) ** 2 if la < P['pmin'] else 0.
            pos = (pos[0] - sw * bump * hy, pos[1] + sw * bump * hx, pos[2])
            Rd = rz(I3, self.y0 + dyaw * S)
            pp = add(pel, mul(v, i * D))
            qs.append(ik(pp, R, pos, Rd, sw))
        o = 0 if sw < 0 else 6
        qdd = [0.] * 6; acc = [0.] * 6
        for j in range(6):
            dqd = (qs[2][j] - qs[0][j]) / (2 * D)
            ddq = clamp((qs[2][j] - 2 * qs[1][j] + qs[0][j]) / (D * D), -250., 250.)
            acc[j] = ddq
            qdd[j] = ddq + P['KpS'] * (qs[1][j] - q[o + j]) + P['KdS'] * (dqd - dq[o + j])
        Js = jac[sw]; swc = legs[sw][4]
        tsw = [0.08 * qdd[j] + 1.8 * dq[o + j] for j in range(6)]
        Mff = (0., 0., 0.)
        A_, B_, C_ = [fk(pel, R, qq, sw)[4] for qq in qs]
        for l in range(3):
            af = mul(add(sub(A_[l], mul(B_[l], 2.)), C_[l]), 1 / (D * D))
            n_ = dot(af, af)
            if n_ > 14400.: af = mul(af, 120. / sqrt(n_))
            al = af
            for j in range(NJ[l], 6):
                al = add(al, mul(Js[l][j], qdd[j] - acc[j]))
            f = mul(add(al, (0., 0., G)), MASS[l])
            pa = sum(qdd[j] for j in range(NJ[l], 4)) * IROT[l]
            for j in range(NJ[l], 6): tsw[j] += dot(Js[l][j], f) + (pa if j < 4 else IROT[l] * qdd[j])
            Mff = add(Mff, cross(sub(swc[l], c), mul(af, MASS[l])))
        # body wrench
        KpR, KdR = P['KpR'], P['KdR']
        cy, sy = cos(yaw), sin(yaw)
        wrl = w[0] * cy + w[1] * sy; wpt = -w[0] * sy + w[1] * cy
        mr = KpR[0] * (0. - roll) - KdR[0] * wrl
        mp = KpR[1] * (P['pitch'] - pitch) - KdR[1] * wpt
        mz = KpR[2] * wrap(self.head - yaw) + KdR[2] * (self.hr - w[2])
        ff = P['ff']
        if t - self.tstart > 0.3 and abs(pitch) < 0.4 and abs(roll) < 0.4:
            self.Mi[0] = clamp(self.Mi[0] - P['KiR'][0] * roll / 500, -60., 60.)
            self.Mi[1] = clamp(self.Mi[1] + P['KiR'][1] * (P['pitch'] - pitch) / 500, -100., 100.)
        mr += self.Mi[0]; mp += self.Mi[1]
        Mx = mr * cy - mp * sy + ff * Mff[0]; My = mr * sy + mp * cy + P['ffy'] * Mff[1]
        Fz = MTOT * clamp(G - self.dz + self.legz[st] + P['Kz'] * (P['z'] - pel[2]) - P['Dz'] * v[2], 0.4 * G, 1.8 * G)
        # take part of the leg-swing reaction with the centre of pressure instead of a horizontal push
        cs = clamp(-(P['ffy'] * Mff[1] * cy - ff * Mff[0] * sy) / Fz * 0.5, -P['copm'], P['copm'])
        pc = cx
        cx = clamp(cx + cs, -P['cxt'], P['cxt'])
        p = (p[0] + (cx - pc) * fx[0], p[1] + (cx - pc) * fx[1], 0.)
        Fx = -(My + (p[0] - c[0]) * Fz) / h
        Fy = (Mx - (p[1] - c[1]) * Fz) / h
        fm = sqrt(Fx * Fx + Fy * Fy); lim = P['mu'] * Fz
        if fm > lim: Fx *= lim / fm; Fy *= lim / fm
        ax_, ay_ = p[0] - c[0], p[1] - c[1]
        Mzr = mz + P['ffz'] * Mff[2] - (ax_ * Fy - ay_ * Fx)
        ml = P['mzmax'] * clamp(Fz / (MTOT * G), 0.5, 1.4)
        Mz = clamp(Mzr, -ml, ml)
        ov = Mzr - Mz
        if ov:
            r2 = ax_ * ax_ + ay_ * ay_ + 0.02
            dx, dy = -ay_ * ov / r2, ax_ * ov / r2
            n_ = sqrt(dx * dx + dy * dy)
            if n_ > P['dfm']: dx *= P['dfm'] / n_; dy *= P['dfm'] / n_
            Fx += dx; Fy += dy
        F = self.F = (Fx, Fy, Fz)
        tst = [0.] * 6
        Jt = jac[st]
        for j in range(6):
            tst[j] = -dot(ax[j], cross(sub(p, og[j]), F)) - ax[j][2] * Mz + P['sd'] * 1.8 * dq[(0 if st < 0 else 6) + j]
            for l in range(3):
                if j >= NJ[l]: tst[j] += Jt[l][j][2] * MASS[l] * G
        oo = 0 if st < 0 else 6
        # soft knee stop near full extension
        kq = q[oo + 2]
        if kq < 0.08: tst[2] += 400 * (0.08 - kq) - 5 * min(dq[oo + 2], 0)
        out = [0.] * 12
        for j in range(6):
            out[o + j] = clamp(tsw[j] / TMAX[j], -1., 1.)
            out[oo + j] = clamp(tst[j] / TMAX[j], -1., 1.)
        if s['t'] % 10 == 0:
            foot = legs[sw][2]
            self.buf.append("%.2f %d %.3f|%.3f %.3f %.3f|%.2f %.2f %.2f|%.3f %.3f %.3f|%.3f %.3f|%.3f %.3f %.3f|%.3f %.3f %.3f|%.2f %.2f %.2f %.2f" % (
                t, st, tau_s, pel[0], pel[1], pel[2], fwd(*cv[:2]), lat(*cv[:2]), v[2], roll, pitch, wrap(yaw - self.head),
                ex, ey, foot[0] - ank[0], foot[1] - ank[1], foot[2], u[0] - ank[0], u[1] - ank[1], ank[2], Mzr, Mff[2], wrap(fyw - self.head), q[(0 if st < 0 else 6) + 5]))
            if len(self.buf) > 5: self.buf.pop(0)
            self.note = [";".join(self.buf), [round(b, 3) for b in self.bias + self.iv + self.off + [self.dz, self.legz[1], self.legz[-1]] + self.Mi + [self.wadj]], [round(a, 2) for a in out], getattr(self, 'rawnote', '')]
        return out
