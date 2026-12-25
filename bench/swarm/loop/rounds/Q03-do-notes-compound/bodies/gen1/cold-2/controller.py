import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))

def _load():
    d = tempfile.mkdtemp(dir=HERE) if os.access(HERE, os.W_OK) else tempfile.mkdtemp()
    so = os.path.join(d, 'wbc.so')
    subprocess.run(['cc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'wbc.c'), '-lm'], check=True)
    L = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError:
        pass
    return L

DP = ctypes.POINTER(ctypes.c_double)
def P(a): return a.ctypes.data_as(DP)
def clip(x, a, b): return a if x < a else b if x > b else x
def wrap(a): return (a + math.pi) % (2*math.pi) - math.pi

TAU = np.array([90, 140, 180, 180, 110, 80.]*2)
QMIN = np.radians([-25, -28, -75, -5, -45, -25.]*2)
QMAX = np.radians([25, 28, 55, 115, 45, 25.]*2)
DT = 0.002

def _unit(k, v):
    f = 1.
    p = k.lower().split('_')
    if 'deg' in p or 'dps' in p: f = math.pi/180
    elif 'mm' in p or 'mmps' in p: f = 1e-3
    elif 'cm' in p or 'cmps' in p: f = 1e-2
    if isinstance(v, dict): return {a: _unit(k+'_'+a, b) for a, b in v.items()}
    if isinstance(v, (list, tuple)): return [_unit(k, b) for b in v]
    if isinstance(v, bool): return float(v)
    return v*f if isinstance(v, (int, float)) else v

def _walk(d, path=()):
    for k, v in d.items():
        yield path+(k.lower(),), v
        if isinstance(v, dict): yield from _walk(v, path+(k.lower(),))

def _strip(k):
    U = ('deg', 'rad', 'dps', 'rps', 'mps', 'm', 'mm', 'cm', 'rads', 's')
    p = k.split('_')
    while len(p) > 1 and p[-1] in U: p.pop()
    return '_'.join(p)

JN = ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')

def adapt(s):
    """Read any of the firmware state layouts (nested, renamed, other units)."""
    leaf = {}
    for path, v in _walk(s):
        k = _strip(path[-1]); u = _unit('_'.join(path), v)
        leaf.setdefault(k, []).append((path, u))
    def get(*names, bad=()):
        for n in names:
            for path, v in leaf.get(n, ()):
                if not any(b in path for b in bad): return v
        raise KeyError(names)
    def vec(v):
        if isinstance(v, dict):
            v = {_strip(a.lower()): b for a, b in v.items()}
            for ks in (('x', 'y', 'z'), ('roll', 'pitch', 'yaw'), ('x', 'y'), ('l', 'r'), ('left', 'right')):
                if all(a in v for a in ks): return [v[a] for a in ks]
            return list(v.values())
        return list(v)
    o = {'t': int(get('seq', 't', 'tick', 'time', 'n'))}
    st = None
    for path, v in _walk(s):
        if isinstance(v, str) and v.lower() in ('ok', 'up', 'down', 'fallen', 'fall', 'limp', 'running', 'active'): st = v.lower()
    o['status'] = 'ok' if st in (None, 'ok', 'up', 'running', 'active') else 'down'
    J = ('joints', 'joint', 'motors', 'nav', 'goal', 'waypoint', 'feet', 'target')
    try: rpy = [get('roll', bad=J), get('pitch', bad=J), get('yaw', bad=J)]
    except KeyError: rpy = vec(get('rpy', 'euler', 'attitude', 'orientation', bad=J))
    o['roll'], o['pitch'], o['yaw'] = rpy[:3]
    try: w = vec(get('gyro', 'omega', 'angvel', 'ang_vel', 'w', 'rates', bad=J))
    except KeyError: w = [get('wx', 'gx'), get('wy', 'gy'), get('wz', 'gz')]
    o['wx'], o['wy'], o['wz'] = w[:3]
    try: x = [get('x', bad=J), get('y', bad=J), get('z', bad=J)]
    except KeyError: x = vec(get('pos', 'position', 'xyz', 'p', bad=J))
    o['x'], o['y'], o['z'] = x[:3]
    try: v = vec(get('v', 'vel', 'velocity', 'linvel', 'lin_vel', bad=J))
    except KeyError: v = [get('vx'), get('vy'), get('vz')]
    o['vx'], o['vy'], o['vz'] = v[:3]
    jt = get('joints', 'joint', 'motors', 'q')
    PK, VK = ('pos', 'q', 'position', 'angle', 'p'), ('vel', 'dq', 'velocity', 'speed', 'v', 'qd')
    def pick(d, ks):
        d = {_strip(a.lower()): b for a, b in d.items()}
        for k in ks:
            if k in d: return d[k]
        raise KeyError(ks)
    def order(d):
        if not isinstance(d, dict): return list(d)
        d = {_strip(a.lower()): b for a, b in d.items()}
        out = []
        for sd in (('l', 'left'), ('r', 'right')):
            sub = next((d[a] for a in sd if isinstance(d.get(a), (dict, list))), None)
            if isinstance(sub, list): out += sub; continue
            sub = None if sub is None else {_strip(a.lower()): b for a, b in sub.items()}
            for n in JN:
                if sub is not None: out.append(sub[n]); continue
                for c in [a+'_'+n for a in sd]+[n+'_'+a for a in sd]:
                    if c in d: out.append(d[c]); break
                else: raise KeyError(n)
        return out
    if isinstance(jt, dict):
        try: o['q'], o['dq'] = order(pick(jt, PK)), order(pick(jt, VK))
        except KeyError:
            a = order(jt)
            if isinstance(a[0], dict): o['q'], o['dq'] = [pick(b, PK) for b in a], [pick(b, VK) for b in a]
            else: o['q'], o['dq'] = [b[0] for b in a], [b[1] for b in a]
    elif isinstance(jt[0], dict): o['q'], o['dq'] = [pick(b, PK) for b in jt], [pick(b, VK) for b in jt]
    elif isinstance(jt[0], list): o['q'], o['dq'] = [b[0] for b in jt], [b[1] for b in jt]
    else: o['q'], o['dq'] = list(jt), list(get('dq', 'qd', 'vel'))
    c = get('contact', 'contacts', 'feet', 'foot_contact', 'foot', 'touch')
    if isinstance(c, dict):
        c = {_strip(a.lower()): b for a, b in c.items()}
        c = next((c[k] for k in ('contact', 'contacts', 'touch') if k in c), c)
    c = vec(c); c = [next(iter(a.values())) if isinstance(a, dict) else a for a in c]
    o['contact'] = [1 if (a > .5 if not isinstance(a, str) else a.lower() in ('1', 'on', 'true', 'down', 'touch')) else 0 for a in c]
    o['goal'] = vec(get('goal', 'waypoint', 'target', 'next', 'next_waypoint', 'wp'))[:2]
    assert len(o['q']) == 12 and len(o['dq']) == 12 and len(o['contact']) == 2 and len(o['goal']) == 2
    return o


class Controller:
    VMAX = 1.7
    T = 0.35
    W = 0.22
    ZREF = 0.865
    MU = 0.6

    def __init__(self):
        self.L = _load()
        self.par = np.array([31, 4.5, 3, 1.2, 0.0, 0.2, 1.1, 1.2, .35, -0.06, .08, 1.8, 0.0])
        self.fk = np.zeros(46); self.task = np.zeros(48); self.out = np.zeros(160)
        self.lim = np.concatenate([TAU*.98, QMIN+.03, QMAX-.03]); self.ext = np.zeros(6)
        self.note = [0.]*10
        self.up = False; self.falls = 0; self.newfw = False

    @staticmethod
    def gdz(v): return v-clip(v, -.06, .06)

    def reset(self, s):
        self.pang = None; self.bias = getattr(self, 'bias', [0., 0.]); self.gb = getattr(self, 'gb', [0., 0., 0.])
        self.up = True; self.t0 = s['t']; self.phase = 'stand'
        self.stance = 0; self.ts = 0.; self.v = 0.; self.iv = 0.; self.wide = 0.; self.stress = 0.; self.rate = 0.; self.yawr = s['yaw']; self.zr = s['z']
        self.steps = 0

    def act(self, s):
        try:
            a = self.adapt(s); self.newfw = a is not s
            u = self.act_(a)
            if not all(-1.001 <= a <= 1.001 for a in u): raise ValueError('u')
            self.last = u
            return u
        except Exception as e:
            self.note = 'ERR ' + repr(e)[:200] + ' ' + repr(s)[:1500]
            return getattr(self, 'last', [0.]*12)

    @staticmethod
    def adapt(s):
        return s if 'q' in s and 'status' in s and 'roll' in s else adapt(s)

    def act_(self, s):
        if s['status'] != 'ok':
            if self.up: self.falls += 1
            self.up = False
            return [0.]*12
        if not self.up: self.reset(s)
        q = np.array(s['q'], float); dq = np.array(s['dq'], float)
        b = self.bias; g = self.gb
        ang = (s['roll'], s['pitch'], s['yaw']); gy = (s['wx'], s['wy'], s['wz'])
        if self.pang is not None:
            for k in range(3):
                g[k] = clip(g[k] + (gy[k]*DT-wrap(ang[k]-self.pang[k])-g[k]*DT)/1.5, -.6, .6)
        self.pang = ang
        r, p, y = ang[0]-b[0], ang[1]-b[1], ang[2]
        cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
        R = np.array([[cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr], [sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr], [-sp, cp*sr, cp*cr]])
        w = R @ np.array([gy[0]-self.gdz(g[0]), gy[1]-self.gdz(g[1]), gy[2]-self.gdz(g[2])], float)
        pb = np.array([s['x'], s['y'], s['z']], float); vb = np.array([s['vx'], s['vy'], s['vz']], float)
        fk = self.fk
        self.L.dyn(P(R), P(w), P(vb), P(q), P(dq), P(self.par), P(fk))
        pf = [fk[0:3]+pb, fk[18:21]+pb]; Rf = [fk[3:12].reshape(3, 3), fk[21:30].reshape(3, 3)]
        vf = [fk[12:18], fk[30:36]]; com = fk[36:39]+pb; vc = fk[39:42]
        ct = s['contact']
        if self.phase == 'walk' and .08 < self.ts < self.T-.05 and ct[self.stance]:
            n = Rf[self.stance]
            c0, s0_ = math.cos(y), math.sin(y)
            nx = c0*n[0, 2]+s0_*n[1, 2]; ny = -s0_*n[0, 2]+c0*n[1, 2]
            if abs(nx) < .4 and abs(ny) < .4:
                b[1] = clip(b[1]+nx*DT/.25, -.3, .3); b[0] = clip(b[0]-ny*DT/.25, -.3, .3)

        # ---- command
        gx, gy = s['goal'][0]-com[0], s['goal'][1]-com[1]
        err = wrap(math.atan2(gy, gx) - self.yawr)
        rm = min(1.2, 1.0/max(self.v, .5))
        self.rate += (clip(2.5*err, -rm, rm)-self.rate)*DT/.12
        rate = self.rate
        walking = self.phase == 'walk'
        if walking:
            self.yawr = wrap(self.yawr + rate*DT)
        vm = self.VMAX
        if s['t'] < 4700 or self.newfw: vm += .1      # clean start / only the format changed
        if self.falls: vm -= .1
        vt = vm*clip(1.25*math.cos(err)-.0, .25, 1.) if walking else 0.
        if walking:
            sf = Rf[self.stance]; fy_ = math.atan2(sf[1, 0], sf[0, 0])
            st_ = max(abs(wrap(self.yawr-y))/.4, abs(wrap(fy_-self.yawr))/.55, self.wide/.25, abs(r)/.12, abs(p-.05)/.12)
            self.stress = max(self.stress-DT/1.0, min(st_, 2.)-1., 0.)
            vt *= 1-.45*min(1., self.stress*4)
        self.v += clip(vt-self.v, -2.0*DT, 1.0*DT)
        zt = min(.87, .12+math.sqrt(.768**2-min(.5, .5*self.v*self.T+.03)**2))
        self.zr += clip(zt-self.zr, -.15*DT, .15*DT)

        # ---- gait
        self.ts += DT
        if self.phase == 'stand' and (s['t']-self.t0) > 100:
            self.phase = 'walk'; self.start_swing(1, pf, vf, Rf)
        if self.phase == 'walk':
            sw = 1-self.stance; T = self.T
            if (self.ts > .8*T and ct[sw]) or self.ts > 1.35*T:
                self.steps += 1
                self.start_swing(self.stance, pf, vf, Rf)
        T = self.T; tk = self.task; tk[:] = 0
        # base tasks
        ey = wrap(self.yawr-y); wzr = rate if walking else 0.
        rd, pd = 0., 0.05*self.v/2
        # small-angle attitude error in world via yaw frame
        er, ep = rd-r, pd-p
        exw = cy*er - sy*ep; eyw = sy*er + cy*ep
        tk[3:6] = (200*exw-25*w[0], 200*eyw-25*w[1], 100*ey+18*(wzr-w[2]))
        tk[9:12] = (10., 10., 1.)
        tk[2] = 200*(self.zr-pb[2])-28*vb[2]; tk[8] = 60.
        zc = max(.6, com[2]); om = math.sqrt(9.81/zc)
        self.x_end = None
        if self.phase == 'stand':
            mid = .5*(pf[0]+pf[1])
            tk[0] = 20*(mid[0]+.03-com[0])-9*vc[0]; tk[1] = 20*(mid[1]-com[1])-9*vc[1]; tk[6] = tk[7] = 1.
            for l in (0, 1): self.stance_task(l, vf, Rf, .02, 0.)
        else:
            st = self.stance; sw = 1-st; sg = 1. if sw == 0 else -1.
            copx, copy = .03, 0.
            # DCM step placement in heading frame
            c, sn = math.cos(self.yawr), math.sin(self.yawr)
            fst = Rf[st]; ps = pf[st][:2] + copx*fst[:2, 0]
            rem = max(T-self.ts, 0.)
            dx, dy = com[0]-ps[0], com[1]-ps[1]
            xh, yh = c*dx+sn*dy, -sn*dx+c*dy
            ve = (vc[0]+fk[44]/(fk[42]*zc), vc[1]-fk[43]/(fk[42]*zc))
            vxh, vyh = c*ve[0]+sn*ve[1], -sn*ve[0]+c*ve[1]
            E = math.exp(om*self.T0)
            self.iv = clip(self.iv + .6*(self.v-vxh)*DT, -.2, .6); vb_ = self.v+self.iv
            bx = vb_*self.T0/(E-1); by = self.W/(1+E)
            ex, ey_ = xh+vxh/om, yh+vyh/om
            # step timing: land sooner when the DCM runs away
            if .05 < self.ts and rem > .04:
                ln = vb_*self.T0+bx+.10; lat = by*E+.07
                k = max(ex/ln, sg*ey_/lat, 1e-3)
                ts_ = -math.log(k)/om if k > .05 else 9.
                if ts_ < rem:
                    Tn = max(self.ts+max(ts_, .04), .24)
                    if Tn < self.T: self.T += (Tn-self.T)*DT/.02
                T = self.T; rem = max(T-self.ts, 0.)
            e = math.exp(om*rem); ei = 1/e
            e1 = math.exp(om*max(rem, .06))
            px = clip((ex*e1-(vb_*self.T0+bx))/(e1-1), -.05, .035)
            py = clip((ey_*e1-sg*by*E)/(e1-1), -.028, .028)
            tilt = clip(self.ts/.04, 0, 1)
            px *= tilt; py *= tilt
            zx, zy = px+(ex-px)*e, py+(ey_-py)*e
            xe = px+.5*((ex-px)*e + (xh-px-vxh/om)*ei); ye = py+.5*((ey_-py)*e+(yh-py-vyh/om)*ei)
            fc = c*fst[0, 0]+sn*fst[1, 0]; fs = c*fst[1, 0]-sn*fst[0, 0]
            self.stance_task(st, vf, Rf, copx+fc*px+fs*py, clip(-fs*px+fc*py, -.03, .03))
            fx = zx-bx; fy = zy+sg*by
            fx = clip(fx, xe-.5, xe+.5); fy = clip(fy, ye-.40, ye+.40)
            self.wide = max(0., abs(sg*fy-self.W-.02)-.0) if self.ts > .1 else 0.
            fy = sg*clip(sg*fy, .17, .65)
            tx = ps[0]+c*fx-sn*fy - copx*c; ty = ps[1]+sn*fx+c*fy - copx*sn
            yl = self.yawr + rate*(rem+.5*T)
            self.swing_task(sw, pf, vf, Rf, tx, ty, yl, rem, vb)
            self.dbg = (xh, yh, vxh, vyh, fx, fy)
        it = self.L.solve(P(tk), P(self.lim), P(q), P(dq), P(self.ext), P(self.out))
        u = self.out[:12]/TAU
        u = np.where(np.isfinite(u), u, 0.)
        u = np.clip(u, -1, 1)
        if s['t'] % 10 == 0:
            d = getattr(self, 'dbg', (0,)*6)
            sw = 1-self.stance
            self.note = [float(round(a, 3)) for a in (self.stance, self.ts, self.v, self.yawr, vc[0], vc[1], *d, *pf[0], *pf[1], it, *u, self.steps, err, *ct, *[math.atan2(X[1, 0], X[0, 0]) for X in Rf], *Rf[0][2, :2], *Rf[1][2, :2], *self.out[30:36], self.bias[0], self.bias[1], self.gb[0], self.gb[1], getattr(self, 'stress', 0.), self.T, *self.out[12:18], rem if walking else 0., *(self.sp if walking else (0,)*3), *(self.sv if walking else (0,)*3), *(self.sa if walking else (0,)*3), *tk[12+18*sw:18+18*sw], *self.out[42+6*sw:48+6*sw], *vf[sw], *[i for i in range(74) if self.out[54+i] > .5])]
        return u.tolist()

    def stance_task(self, l, vf, Rf, cx, cy):
        o = 12+18*l; tk = self.task
        tk[o:o+6] = -30*vf[l]
        n = Rf[l][:, 2]; tk[o+3] += 150*n[1]; tk[o+4] -= 150*n[0]
        tk[o+6] = 100.; tk[o+7] = 30.; tk[o+15] = 100.; tk[o+16] = 30.; tk[o+8] = 1; tk[o+9] = cx; tk[o+10] = cy
        tk[o+11] = 2.; tk[o+12] = self.MU; tk[o+13] = 1600.; tk[o+14] = 1e-5

    def start_swing(self, sw, pf, vf, Rf):
        self.stance = 1-sw; self.ts = 0.
        self.T = self.T0 = .35 + .035*clip((self.v-1.2)/.8, 0, 1)
        self.p0 = np.array(pf[sw][:2]); self.v0 = np.array(vf[sw][:2]); self.tg = None
        self.sp = np.array(pf[sw]); self.sv = np.array(vf[sw][:3]); self.sa = np.zeros(3)
        self.z0 = pf[sw][2]
        R = Rf[sw]; self.syaw = math.atan2(R[1, 0], R[0, 0]); self.spit = math.asin(clip(-R[2, 0], -1, 1))

    def swing_task(self, l, pf, vf, Rf, tx, ty, yl, rem, vb):
        T = self.T; H = .095
        TT = T-.015; ph = clip(self.ts/TT, 0, 1); tgn = np.array([tx, ty])
        if self.tg is None: self.tg = tgn
        self.tg = self.tg + (tgn-self.tg)*DT/.02
        # trapezoidal acceleration profile, ramps r
        r = .07; A = 1/((.5-r)*(.5))
        def prof(x):
            if x < r: return A*x*x*x/(6*r), A*x*x/(2*r), A*x/r
            if x < .5-r: d = x-r; return A*r*r/6+A*r/2*d+A*d*d/2, A*r/2+A*d, A
            d = .5-x; vm = A*(.5-r)
            return .5-vm*d+A*d*d*d/(6*r), vm-A*d*d/(2*r), A*d/r
        if ph <= .5: s0, s1, s2 = prof(ph)
        else:
            a0, s1, s2 = prof(1-ph); s0 = 1-a0; s2 = -s2
        if ph >= 1: s1 = s2 = 0.
        t = self.ts; k = math.exp(-t/.03); off = self.v0*.03*(1-k)
        D = self.tg-self.p0
        self.sp[:2] = self.p0 + D*s0 + off*(1-s0); self.sv[:2] = D*s1/TT + self.v0*k*(1-s0); self.sa[:2] = D*s2/TT**2 - self.v0*k/.03*(1-s0)
        # vertical: two quintics
        tm = .45*T; tg, tt, vend = (.06+H, tm-self.ts, 0.) if self.ts < tm-.02 else (.058, T-self.ts, -.35)
        k = 2
        if tt > .03:
            j = 60*(tg-self.sp[k])/tt**3 - (36*self.sv[k]+24*vend)/tt**2 - 9*self.sa[k]/tt
            self.sa[k] += clip(j, -5e3, 5e3)*DT
        else:
            self.sa[k] = 30*(-.6-self.sv[k])
        self.sv[k] += self.sa[k]*DT; self.sp[k] += self.sv[k]*DT
        if self.sp[2] < .0: self.sp[2] = .0
        o = 12+18*l; tk = self.task
        tk[o:o+3] = 700*(self.sp-pf[l]) + 50*(self.sv-vf[l][:3]) + self.sa
        # orientation
        R = Rf[l]
        a = clip(self.ts/(.8*T), 0, 1); a = a*a*(3-2*a)
        yd = self.syaw + wrap(yl-self.syaw)*a; b = clip(self.ts/(.7*T), 0, 1); pd = self.spit*(1-a) + .25*math.sin(math.pi*b)**2*min(1., self.v)
        c, s_ = math.cos(yd), math.sin(yd); cp, sp = math.cos(pd), math.sin(pd)
        Rd = np.array([[c*cp, -s_, c*sp], [s_*cp, c, s_*sp], [-sp, 0, cp]])
        Q = Rd @ R.T
        eo = .5*np.array([Q[2, 1]-Q[1, 2], Q[0, 2]-Q[2, 0], Q[1, 0]-Q[0, 1]])
        tk[o+3:o+6] = 700*eo - 45*vf[l][3:]
        tk[o+6] = 2.; tk[o+7] = .3; tk[o+15] = 12.; tk[o+16] = .1
