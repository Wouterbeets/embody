import os, math, ctypes, subprocess, tempfile
import numpy as np
D = os.path.dirname(os.path.abspath(__file__))
def build():
    src = os.path.join(D, 'wbc.c')
    for d in (D, tempfile.gettempdir()):
        so = os.path.join(d, 'wbc_%d_%d.so' % (os.getpid(), id(build) % 99991))
        try:
            subprocess.check_call(['cc', '-O3', '-shared', '-fPIC', '-o', so, src, '-lm'])
            L = ctypes.CDLL(so)
            try: os.unlink(so)
            except OSError: pass
            return L
        except Exception as e: err = e
    raise err
TMAX = np.array([90, 140, 180, 180, 110, 80] * 2, float)
P = dict(T=0.30, toe=0.03, heel=0.45, a0=0., a1=0.10, a2=0.14, v0=1.75, vmax=1.62, zpel=0.82, W=0.15, lift=0.05, acc=0.6, yr=0.6, mu=0.8, muz=0.05, kyaw=350., dyaw=20., hipdz=0.06,
         torso=[31, 0, 0, .2, .9, .8, .3])
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def cross(a, b): return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])
def clip(a, l, h): return l if a < l else h if a > h else a
def conv(S):
    b, j, f = S['base'], S['joints'], S['feet']
    p, v, r, w = b['pos'], b['vel'], b['rpy'], b['gyro']
    return dict(t=S['seq'], x=p[0], y=p[1], z=p[2], vx=v[0], vy=v[1], vz=v[2], roll=r[0], pitch=r[1], yaw=r[2],
                wx=w[0], wy=w[1], wz=w[2], q=j['pos'], dq=j['vel'], contact=[f['L'], f['R']], goal=S['nav']['goal'], status=S['state'])
def prof(ve=.15, r=.12, n=400):
    # swing progress: accelerate at a constant rate, then brake; soft edges; end speed ve
    u = (np.arange(n) + .5) / n
    def f(p):
        a = np.clip(u / r, 0, 1) * np.clip((p - u) / r, -1, 1)
        v = np.cumsum(a) / n; return a, v, np.cumsum(v) / n
    lo, hi = .4, .9
    for _ in range(40):
        p = (lo + hi) / 2; a, v, x = f(p)
        if v[-1] / x[-1] > ve: hi = p
        else: lo = p
    return x / x[-1], v / x[-1], a / x[-1]
class Controller:
    def __init__(self):
        self.L = build(); dp = np.ctypeslib.ndpointer(dtype=float, flags='C')
        self.L.kin.argtypes = [dp, dp, dp]; self.L.kin.restype = None
        self.L.solve.argtypes = [dp, dp]
        self.pf = prof(); self.par = np.array(P['torso'] + [P['hipdz']], float)
        self.k = np.zeros(60); self.o = np.zeros(60); self.s = np.zeros(36); self.tk = np.zeros(40)
        self.note = []; self.hr = []; self.bias = [0., 0.]; self.kf = [1., 1.]; self.falls = 0; self.up = True; self.reset()
    def reset(self):
        self.stance = -1; self.v = 0.; self.t0 = 0; self.vi = 0.; self.yr = 0.; self.ye = 0.; self.ez = [0., 0.]; self.ep = 0.; self.p0 = None; self.Tm = 0.; self.va = 0.
    def act(self, S):
        try: return self._act(S)
        except Exception as e:
            self.note = [repr(e)[:80]]; return [0.] * 12
    def _act(self, S):
        if 'status' not in S: S = conv(S)
        if S['status'] != 'ok':
            if self.up: self.falls += 1; self.up = False
            self.reset(); return [0.] * 12
        t = S['t'] / 500.; self.up = True
        s = self.s
        s[:12] = [S[n] for n in ('x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz')]
        s[12:24] = S['q']; s[24:36] = S['dq']
        s[6] -= self.bias[0]; s[7] -= self.bias[1]
        k = self.k; self.L.kin(s, self.par, k)
        con = S['contact']; yaw = s[8]
        foot = [k[6:24], k[24:42]]
        g = S['goal']
        if self.stance < 0:
            self.stance = 0; self.t0 = self.tb = t; self.yd = yaw; self.v = 0.
            self.lift = foot[1][:3].copy(); self.lp = 0.; self.syaw = [yaw, yaw]; self.gz = min(foot[0][2], foot[1][2]) - .06
            self.pt = None; self.hold = foot[0][:3].copy(); self.zt = s[2]
        T = P['T']; st = self.stance; sw = 1 - st
        ts = t - self.t0
        # touchdown
        if (ts > .6 * T and con[sw]) or ts > 1.6 * T:
            self.stance, st, sw = sw, sw, st
            if self.p0 is not None:
                self.Tm = ts
                self.va = ((s[0] - self.p0[0]) * math.cos(self.yd) + (s[1] - self.p0[1]) * math.sin(self.yd)) / ts
                self.vi = clip(self.vi + .15 * (self.v - self.va), -.3, 1.2)
            self.p0 = (s[0], s[1])
            self.t0 = t; ts = 0.; self.lift = foot[sw][:3].copy(); self.lp = math.asin(clip(-foot[sw][12], -1, 1)); self.hold = foot[st][:3].copy()
            self.pt = None
            self.gz += .3 * (foot[st][2] - .06 - self.gz)
        # attitude bias of the sensor: the loaded sole must be flat on the floor
        if .05 < ts < .5 * T and con[st] and not con[sw] and abs(s[6]) < .3 and abs(s[7]) < .3:
            n = foot[st][[8, 11]]
            ep = n[0] * math.cos(yaw) + n[1] * math.sin(yaw); er_ = n[0] * math.sin(yaw) - n[1] * math.cos(yaw)
            if abs(ep) < .3 and abs(er_) < .3:
                self.bias[1] = clip(self.bias[1] + .02 * ep, -.3, .3)
                self.bias[0] = clip(self.bias[0] + .02 * er_, -.3, .3)
        # heading
        hd = math.atan2(g[1] - s[1], g[0] - s[0]); e = wrap(hd - self.yd)
        dt = .002
        self.yr += clip(clip(2. * e, -P['yr'], P['yr']) - self.yr, -2.5 * dt, 2.5 * dt)
        self.yd = wrap(self.yd + self.yr * dt)
        vm = P['v0'] if t < 9.5 else P['vmax']
        vm = max(vm - .12 * self.falls - (.08 if abs(self.ez[0] - self.ez[1]) > 50 else 0.), 1.25)
        if abs(s[6]) > .1 or abs(s[7] - .05) > .15: vm *= .75
        vt = vm * clip(1.15 - .8 * abs(e), .3, 1)
        self.ye += dt / .35 * (wrap(yaw - self.yd) - self.ye)
        vt *= clip(1.5 - 2.5 * abs(self.ye), .3, 1)
        self.v += clip(vt - self.v, -1. * dt, P['acc'] * dt)
        cy, sy = math.cos(self.yd), math.sin(self.yd)
        com, vc = k[0:3], k[3:6]
        zc = com[2] - self.gz; w = math.sqrt(9.81 / zc)
        sf = foot[st]
        fx = np.array([sf[6], sf[9]]); fx /= math.hypot(*fx)      # foot forward
        ph = clip(ts / T, 0, 1)
        side = 1 if st == 0 else -1   # stance left:+1
        eT = math.exp(w * T)
        # cop along the foot, heel to toe
        hs = P['heel'] * clip((self.v - .5) / 1.2, 0, 1)      # heel-off size
        uh = clip((ph - .5) / .5, 0, 1)
        phi = hs * uh * uh * (3 - 2 * uh); dphi = hs * 6 * uh * (1 - uh) / (.5 * T)
        a0, a1 = P['a0'], P['a1'] + (P['a2'] - P['a1']) * clip(hs / .2, 0, 1)
        cx = a0 + (a1 - a0) * min(1, ph / .55)
        cop = sf[:2] + fx * cx
        rem = max(T - ts, 0.); er = math.exp(w * rem)
        xi = com[:2] + vc[:2] / w
        # average future cop
        if phi > 0: cx = cx * math.cos(phi) - .06 * math.sin(phi) + .0
        cop = sf[:2] + fx * cx
        copm = cop + fx * .5 * (a1 - cx)
        xe = copm + (xi - copm) * er
        # desired next foot
        bx = (self.v + self.vi) * T / (eT - 1) + .02 + .06 * clip(self.v, 0, 1)
        by = P['W'] / (1 + eT)
        X = np.array([cy, sy]); Y = np.array([-sy, cy])
        tgt = xe - X * bx - side * Y * by
        rel = tgt - com[:2] - vc[:2] * rem
        rx = clip(rel @ X, -.4, .5); ry = rel @ Y
        ry = -side * clip(-side * ry, .03, .42)
        tgt = com[:2] + vc[:2] * rem + X * rx + Y * ry
        # keep feet from crossing
        d = (tgt - sf[:2]) @ Y * -side
        if d < .13: tgt = tgt - side * Y * (.13 - d)
        # swing trajectory
        f = foot[sw]
        TS = T * .98
        u = clip(ts / TS, 0, 1)
        i = min(int(u * 400), 399); mx, mxd, mxdd = self.pf[0][i], self.pf[1][i] / TS, self.pf[2][i] / TS ** 2
        if u >= 1: mxd = mxdd = 0.
        m = u * u * u * (10 - 15 * u + 6 * u * u); md = 30 * u * u * (1 - u) ** 2 / TS; mdd = 60 * u * (1 - u) * (1 - 2 * u) / TS ** 2
        l = self.lift
        dxy = tgt - l[:2]
        pd = l[:2] + dxy * mx; vd = dxy * mxd; ad = dxy * mxdd
        H = P['lift']; zg = self.gz + .06
        zz = zg + (l[2] - zg) * (1 - m) + H * 16 * (u * (1 - u)) ** 2 - .008 * m
        zv = -(l[2] - zg) * md + H * 32 * u * (1 - u) * (1 - 2 * u) / TS - .008 * md
        if ts > TS: zz -= .4 * (ts - TS); zv -= .4
        kp, kd = 500., 40.
        acc = np.empty(6)
        acc[:2] = ad + kp * (pd - f[:2]) + kd * (vd - f[3:5])
        acc[2] = kp * (zz - f[2]) + kd * (zv - f[5])
        acc[3:6] = self.ang(f[6:15].reshape(3, 3), f[15:18], yaw + clip(wrap(self.yd + side * P['toe'] * min(self.v, 2.) - yaw), -.33, .33), self.lp * (1 - min(1, ts / (.6 * T))) ** 2, 0., 500., 40.)
        acc[:3] = np.clip(acc[:3], -70, 70); acc[3:] = np.clip(acc[3:], -150, 150)
        tk = self.tk; tk[:] = 0
        Rb = k[43:52].reshape(3, 3); wb = k[52:55]
        tk[0:3] = self.ang(Rb, wb, self.yd, 0.03, 0., 120., 20.)
        tk[2] = P['kyaw'] * wrap(self.yd - yaw) - P['dyaw'] * wb[2]
        self.zt += clip(P['zpel'] + self.gz - self.zt, -.2 * dt, .2 * dt)
        tk[3] = clip(120 * (self.zt - s[2]) - 18 * s[5], -6, 8)
        if t - self.tb > 1.:
            ez = self.zt - s[2]
            self.ez[st] = clip(self.ez[st] - 2500 * clip(ez, -.03, .03) * dt - .1 * self.ez[st] * dt, -150, 40)
            self.ep = clip(self.ep - 60 * (s[7] - .06) * dt * -1, -20, 20)
        tk[32] = self.ez[st]; tk[34] = self.ep
        tk[4 + st] = 1
        tk[6 + 3 * st:8 + 3 * st] = cop; tk[8 + 3 * st] = sf[2] - .06
        tk[6 + 3 * sw:9 + 3 * sw] = f[:3]
        tk[12 + 6 * sw:18 + 6 * sw] = acc
        Rf = sf[6:15].reshape(3, 3); wf = sf[15:18]
        if phi > 0:
            wd = Rf[:, 1] * dphi
            al = self.ang(Rf, wf - wd, math.atan2(fx[1], fx[0]), phi, 0, 300, 35)
            r = Rf @ np.array([-.15, 0, .06])
            vt = sf[3:6] - cross(wf, r)
            tk[12 + 6 * st:15 + 6 * st] = cross(al, r) + cross(wf, cross(wf, r)) - 20 * vt
            tk[15 + 6 * st:18 + 6 * st] = al
            tk[8 + 3 * st] = self.gz
        else:
            tk[12 + 6 * st:15 + 6 * st] = -20 * sf[3:6]
            tk[15 + 6 * st:18 + 6 * st] = self.ang(Rf, wf, math.atan2(fx[1], fx[0]), 0, 0, 100, 20)
        tk[24:30] = [P['mu'], 2.5, .4, 5., 4., 1.5]
        tk[:2] = np.clip(tk[:2], -40, 40); tk[2] = clip(tk[2], -200, 200)
        tk[36] = P['muz']
        if self.L.solve(tk, self.o): return None
        tau = self.o[:12]; tau[3] *= self.kf[0]; tau[9] *= self.kf[1]
        self.note = [round(float(z), 3) for z in (st, ts, self.v, self.yd, *cop, *com, *vc, *tgt, *sf[:3], *f[:3], *self.o[12 + 6 * st:18 + 6 * st], *pd, zz, *tau, self.Tm, self.va, self.vi, *self.bias, *self.ez, self.ep)]
        if False:
            tp = sf[:3] + sf[6:15].reshape(3, 3) @ np.array([.15, 0, -.06])
            self.hr = (self.hr + [round(float(z), 3) for z in (st, ts, *tp, math.atan2(fx[1], fx[0]), phi, math.asin(clip(-sf[12], -1, 1)), *self.o[12 + 6 * st:18 + 6 * st], con[0], con[1], yaw, s[12 + 6 * st], tau[4 + 6 * st])])[-95:]
        self.note = self.note
        return np.clip(tau / TMAX, -1, 1).tolist()
    @staticmethod
    def ang(R, w, yaw, pitch, roll, kp, kd):
        cy, sy, cp, sp, cr, sr = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch), math.cos(roll), math.sin(roll)
        Rd = np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])
        E = Rd @ R.T
        return kp * .5 * np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]]) - kd * w
