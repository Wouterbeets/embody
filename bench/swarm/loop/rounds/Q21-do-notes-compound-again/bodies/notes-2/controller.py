import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))

def _lib():
    d = tempfile.mkdtemp(prefix='wbc')
    so = os.path.join(d, 'wbc.so')
    subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(HERE, 'wbc.c'), '-lm'])
    return ctypes.CDLL(so)

DP = ctypes.POINTER(ctypes.c_double)
def P(a): return a.ctypes.data_as(DP)
LIM = np.array([90, 140, 180, 180, 110, 80.] * 2)
NAMES = [a + b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
G = 9.81
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def clip(x, a, b): return a if x < a else b if x > b else x

def read(s):
    """any telemetry layout -> t,pos,vel,rpy,gyro,q,dq,contact,goal,up"""
    if 'q' in s:
        return (s['t'], [s['x'], s['y'], s['z']], [s['vx'], s['vy'], s['vz']], [s['roll'], s['pitch'], s['yaw']],
                [s['wx'], s['wy'], s['wz']], s['q'], s['dq'], s['contact'], s['goal'], s.get('status', 'ok') == 'ok')
    up = str(s.get('state', 'ok')).lower() == 'ok'
    t = s.get('seq', 0)
    if 'base' in s:
        b = s['base']; f = s['feet']
        return (t, b['pos'], b['vel'], b['rpy'], b['gyro'], s['joints']['pos'], s['joints']['vel'], [f['L'], f['R']], s['nav']['goal'], up)
    r = math.pi / 180
    i = s['imu']; o = s['odom']; j = s['joints']; f = s['feet']
    return (t, [o['x_m'], o['y_m'], o['z_m']], o['v_mps'], [i['roll_deg'] * r, i['pitch_deg'] * r, i['yaw_deg'] * r],
            [w * r for w in i['gyro_dps']], [j[n]['pos_deg'] * r for n in NAMES], [j[n]['vel_dps'] * r for n in NAMES],
            [int(f['left']), int(f['right'])], s['nav']['waypoint'], up)

class Controller:
    VMAX = 1.76; VW = 1.55; ZW = .855
    T = 0.26; ZS = 1.1; MZ = .065
    Z = 0.805
    W = 0.21
    C0 = 0.025
    H = 0.075
    CX = 0.0
    CZ = 0.18
    def __init__(self):
        self.lib = _lib()
        self.kout = np.zeros(46); self.sout = np.zeros(36)
        self.par = np.array([31., self.CX, self.CZ, 1.3, 1.1, .5])
        self.t = 0; self.note = ''
        self.off = [0., 0.]
        self.kk = [1., 1.]; self.jumps = []; self.gk = [1., 1.]; self.wk = 0; self.soft = 0.; self.va = None; self.b1 = self.b2 = 0.; self.ftl = [0., 0.]
        self.dbg = []
        self.reset()

    def reset(self):
        self.mode = 'stand'; self.t0 = self.t; self.v = 0.; self.hd = None

    def act(self, s):
        self.t, pos, vel, rpy, gy, q, dq, con, goal, up = read(s)
        self.pos = pos
        if not up:
            self.reset(); self.hist = None; return [0.] * 12
        self.tilt(rpy, gy)
        rpy = [rpy[0] - self.off[0], rpy[1] - self.off[1], rpy[2]]
        q = np.array(q, float); dq = np.array(dq, float)
        if self.hd is None: self.hd = rpy[2]
        if self.mode == 'stand':
            el = (self.t - self.t0) / 500
            f = min(1, el / .35)
            tgt = np.array([0, 0, -.12 - .25 * f, .24 + .48 * f, -.12 - .23 * f, 0] * 2)
            tau = 700 * (tgt - q) - 35 * dq
            if el > .5:
                self.mode = 'walk'; self.slow = max(self.slow, self.t + 500); self.trim = 0.; self.st = 0 if vel[1] * math.cos(rpy[2]) - vel[0] * math.sin(rpy[2]) >= 0 else 1
                self.first = True; self.newstep = True; self.n = 0
            else:
                return np.clip(tau / LIM, -1, 1).tolist()
        return self.walk(pos, vel, rpy, gy, q, dq, con, goal)

    hist = None; hold = 0; slow = 0; trim = 0.; ze = 0.; zn = 0; raw = [0.] * 5; ADAPT = True
    def tilt(self, rpy, gy):
        # reported tilt minus integrated gyro: a step in it is sensor error
        ph, th = rpy[0] - self.off[0], rpy[1] - self.off[1]
        tt = math.tan(clip(th, -1.2, 1.2)); a = math.sin(ph) * gy[1] + math.cos(ph) * gy[2]
        if self.hist is None: self.hist = []; self.ig = [0., 0.]
        self.ig[0] += .002 * (gy[0] + tt * a); self.ig[1] += .002 * (math.cos(ph) * gy[1] - math.sin(ph) * gy[2])
        h = self.hist; h.append((rpy[0] - self.ig[0], rpy[1] - self.ig[1]))
        if len(h) > 16: h.pop(0)
        self.hold -= 1
        if len(h) == 16 and self.hold <= 0:
            d = [sum(x[i] for x in h[8:]) / 8 - sum(x[i] for x in h[:8]) / 8 for i in (0, 1)]
            # one tick must hold the step
            df = [abs(h[i + 1][0] - h[i][0]) + abs(h[i + 1][1] - h[i][1]) for i in range(15)]
            if max(abs(d[0]), abs(d[1])) > .02 and df[7] == max(df):
                for i in (0, 1):
                    self.off[i] += d[i]
                self.hold = 16; self.slow = self.t + 1500; self.jumps.append((self.t, round(d[0], 3), round(d[1], 3)))

    def steer(self, pos, rpy, goal, dt):
        dx, dy = goal[0] - pos[0], goal[1] - pos[1]
        dist = math.hypot(dx, dy)
        e = wrap(math.atan2(dy, dx) - self.hd)
        vt = self.VMAX * clip(1.12 - .9 * abs(e), .35, 1)
        vt = min(vt, self.vcap)
        a = 0.8 if vt > self.v else 2.0
        self.v += clip(vt - self.v, -a * dt, a * dt)
        r = clip(2.5 * e, -.9, .9)
        r = clip(r, -1.2 / max(self.v, .3), 1.2 / max(self.v, .3))
        self.rate += clip(r - self.rate, -4 * dt, 4 * dt)
        self.hd = wrap(self.hd + self.rate * dt)
        self.berr = e
    vcap = 9.; care = 0.; rate = 0.; berr = 0.

    def walk(self, pos, vel, rpy, gy, q, dq, con, goal):
        dt = .002
        self.soft += clip((1. if self.wk >= 2 else 0.) - self.soft, -dt / 1.5, dt / .6)
        self.vcap = 9. if self.soft <= 0 else self.VMAX - self.soft * (self.VMAX - self.VW)
        self.care = max(self.care - dt, 0.)
        if self.care > 0: self.vcap = min(self.vcap, 1.35)
        self.Zr = self.Z + self.soft * (self.ZW - self.Z)
        self.steer(pos, rpy, goal, dt)
        qk = q.copy(); qk[3] = max(qk[3], .15); qk[9] = max(qk[9], .15)
        rp = np.array(rpy, float); g = np.array(gy, float); ve = np.array(vel, float)
        self.lib.kin(P(rp), P(g), P(ve), P(qk), P(dq), P(self.par), P(self.kout))
        k = self.kout; feet = [k[0:18], k[18:36]]; com = k[36:39]; vc = k[39:42]; Lc = k[42:45]; M = k[45]
        # ---- step switching
        T = self.T * (.7 if self.n == 0 else 1)
        if self.newstep:
            el = 0.
        else:
            el = (self.t - self.ts) / 500
            sw = 1 - self.st
            if (con[sw] and el > .6 * T) or el > 1.35 * T:
                self.st = sw; self.newstep = True; self.n += 1; el = 0.; T = self.T
        if self.newstep:
            self.newstep = False; self.ts = self.t
            if self.zn > 50:
                # knee strength from the shortfall in vertical acceleration
                o = 1 - self.st; dv = self.vb - self.va
                g_ = clip((self.b1 - (self.ze - dv)) / max(self.b2, .3), .4, 1.15)
                self.raw = [round(float(x), 3) for x in (self.ze, dv, self.b1, self.b2, g_)]
                if self.ADAPT: self.gk[o] += .6 * (g_ - self.gk[o])
                self.kk[o] = clip(1 / self.gk[o], .9, 2.3)
                if self.gk[o] < .72 and self.gk[o] < self.gk[1 - o] - .18: self.wk = min(self.wk + 1, 4)
                elif self.gk[o] > .8 and self.gk[1 - o] > .8: self.wk = max(self.wk - 1, 0)
            self.b1 = self.b2 = 0.; self.va = None
            self.ze = 0.; self.zn = 0
            f = feet[1 - self.st]
            self.r = [[pos[0] + f[0], f[3] * .5, 0.], [pos[1] + f[1], f[4] * .5, 0.]]
            self.z0 = max(0., pos[2] + f[2])
            self.fyaw = math.atan2(feet[self.st][9], feet[self.st][6])
            self.syaw = math.atan2(f[9], f[6])
        st = self.st; sg = 1 if st == 0 else -1
        F = feet[st]; S = feet[1 - st]
        zc = pos[2] + com[2]; w = math.sqrt(G / max(zc, .5))
        # velocity from angular momentum about the stance foot
        rx, ry, rz = com[0] - F[0], com[1] - F[1], com[2] - F[2]
        Ly = Lc[1] + M * (rz * vc[0] - rx * vc[2]); Lx = Lc[0] + M * (ry * vc[2] - rz * vc[1])
        vx, vy = Ly / (M * rz), -Lx / (M * rz)
        xi = (rx + vx / w, ry + vy / w)
        c, s_ = math.cos(self.hd), math.sin(self.hd)
        xf, xl = c * xi[0] + s_ * xi[1], -s_ * xi[0] + c * xi[1]
        E = math.exp(w * self.T)
        b = (self.v + self.trim) * self.T / (E - 1); d = self.W / (1 + E)
        ee = math.exp(w * el)
        ef = xf - (self.C0 + b * ee); elat = xl + sg * d * ee
        if self.n > 2 and .15 < el / T < .85 and (abs(elat) > .10 or abs(ef) > .22 or abs(wrap(rpy[2] - self.hd)) > .75):
            self.care = 2.2      # shoved or twisting: walk slower for a while
        cx = clip(self.C0 + 1.6 * ef, -.055, .125); cy = clip(1.6 * elat, -.037, .037)
        Tr = max(T - el, 0.)
        er = math.exp(w * Tr)
        endf = cx + (xf - cx) * er; endl = cy + (xl - cy) * er
        # next foothold, turned into the heading of the next step
        dh = self.rate * (Tr + self.T / 2)
        bx, by = b * math.cos(dh), b * math.sin(dh)
        tf = endf - bx - self.C0; tl = endl - by - sg * d
        # keep legs apart and in reach
        hipf = c * -F[0] + s_ * -F[1]
        gap = tl * -sg
        tl = -sg * clip(gap, .12, .50)
        pf = c * -F[0] + s_ * -F[1] + (c * vc[0] + s_ * vc[1]) * Tr   # pelvis ahead of stance foot at landing
        tf = clip(tf, max(-.55, pf - .36), min(.75, pf + .33))
        tx, ty = pos[0] + F[0] + c * tf - s_ * tl, pos[1] + F[1] + s_ * tf + c * tl
        a = [0., 0., 0.]
        tm = Tr
        vf = .2 * self.v
        for i, tg, ve_ in ((0, tx, vf * c), (1, ty, vf * s_)):
            p0, v0, a0 = self.r[i]
            if tm > .02:
                # quintic to rest at tg in tm
                D0 = tg - p0
                j = (60 * D0 - (36 * v0 + 24 * ve_) * tm - 9 * a0 * tm * tm) / tm ** 3
                j = clip(j, -4e4, 4e4)
                a1 = a0 + j * dt; v1 = v0 + a0 * dt + .5 * j * dt * dt; p1 = p0 + v0 * dt + .5 * a0 * dt * dt
            else:
                a1 = 0.; v1 = v0 * .9; p1 = p0 + v1 * dt
            self.r[i] = [p1, v1, a1]
            a[i] = a1 + 700 * (p1 - pos[i] - S[i]) + 45 * (v1 - S[3 + i])
        rec = False
        if .25 < el / T < .85:
            self.ftl[0] += (F[13] - self.ftl[0]) / 400; self.ftl[1] += (-F[12] - self.ftl[1]) / 400
            if self.t < self.slow and sum(con) > 0:
                self.off[0] += clip(F[13], -.1, .1) * .004; self.off[1] += clip(-F[12], -.1, .1) * .004
            if con[st] and abs(rpy[0]) < .2 and abs(rpy[1]) < .2:
                rec = True
        if self.n > 3:
            self.trim = clip(self.trim + dt * .8 * (self.v - (c * vc[0] + s_ * vc[1])), -.15, .15)
        # vertical
        sp = el / (T * self.ZS)
        def q5(u): return u * u * u * (10 - 15 * u + 6 * u * u), 30 * u * u * (1 - u) ** 2, 60 * u * (1 - u) * (1 - 2 * u)
        if sp < .42:
            u = sp / .42; h_, hd, hdd = q5(u); n = self.H - self.z0; Tz = .42 * T * self.ZS
            zr, zv, za = self.z0 + n * h_, n * hd / Tz, n * hdd / Tz ** 2
        elif sp < 1:
            u = (sp - .42) / .58; h_, hd, hdd = q5(u); n = -self.H; Tz = .58 * T * self.ZS
            zr, zv, za = self.H + n * h_ - .008 * u, n * hd / Tz, n * hdd / Tz ** 2
        else:
            zr, zv, za = -.008 - .35 * (el - T * self.ZS), -.35, 0.
        a[2] = za + 700 * (zr - pos[2] - S[2]) + 45 * (zv - S[5])
        # swing foot orientation: flat, yaw ahead
        yd = self.hd + self.rate * (Tr + self.T / 2)
        u = min(1., sp / .85); u = u * u * (3 - 2 * u)
        yd = self.syaw + wrap(yd - self.syaw) * u
        yd = rpy[2] + clip(wrap(yd - rpy[2]), -.33, .33)
        cyw, syw = math.cos(yd), math.sin(yd)
        R = S[6:15]
        # columns of R: R[0],R[3],R[6]
        ce = [0, 0, 0]
        for col, dd in ((0, (cyw, syw, 0)), (1, (-syw, cyw, 0)), (2, (0, 0, 1))):
            x = (R[col], R[3 + col], R[6 + col])
            ce[0] += .5 * (x[1] * dd[2] - x[2] * dd[1]); ce[1] += .5 * (x[2] * dd[0] - x[0] * dd[2]); ce[2] += .5 * (x[0] * dd[1] - x[1] * dd[0])
        aa = [900 * ce[i] - 50 * S[15 + i] for i in range(3)]
        # trunk
        yaw = rpy[2]; cyb, syb = math.cos(yaw), math.sin(yaw)
        Kp, Kd = 250., 28.
        ar = -Kp * rpy[0] - Kd * gy[0]; ap = -Kp * rpy[1] - Kd * gy[1]
        aly = 120 * wrap(self.hd - yaw) + 20 * (self.rate - gy[2])
        # never let the trailing knee run out of length: sink a little instead
        ph_ = c * -F[0] + s_ * -F[1] + .02 * (c * vc[0] + s_ * vc[1])
        zref = min(self.Zr, .12 + math.sqrt(.775 ** 2 - min(abs(ph_), .5) ** 2))
        az = clip(170 * (zref - pos[2]) - 24 * vel[2], -5, 7)
        cw = (c * cx - s_ * cy, s_ * cx + c * cy)
        des = np.array([a[0], a[1], a[2], aa[0], aa[1], aa[2], cyb * ar - syb * ap, syb * ar + cyb * ap, aly, az, cw[0], cw[1], self.MZ])
        bad = self.lib.solve(st, P(des), P(dq), P(self.sout))
        if bad or not np.isfinite(self.sout).all():
            return None
        tau = self.sout[:12].copy()
        kf = np.ones(12); kf[3] = self.kk[0]; kf[9] = self.kk[1]
        tau *= kf
        lam = 1.
        i0 = 6 * (1 - st)
        if (np.abs(tau) > LIM * .97)[i0:i0 + 6].any():
            # too much asked: slow the swing leg down, keep the trunk's share exact
            des[:6] = 0.
            if not self.lib.solve(st, P(des), P(dq), P(self.sout)):
                t0 = self.sout[:12] * kf; L_ = LIM * .97
                for i in range(i0, i0 + 6):
                    if abs(tau[i]) > L_[i]:
                        D_ = tau[i] - t0[i]
                        lim = L_[i] if tau[i] > 0 else -L_[i]
                        if abs(D_) > 1e-6:
                            x = (lim - t0[i]) / D_
                            if 0 <= x < lam: lam = x
                lam = max(lam, .2)
                tau = t0 + lam * (tau - t0)
        self.lam = lam
        for kn in (3, 9):
            if q[kn] < .12:
                if q[kn] < .04: tau[kn] = max(tau[kn], 0.)
                tau[kn] += 350 * (.12 - q[kn]) - 4 * min(dq[kn], 0.)
        u = tau / LIM
        if rec:
            if self.va is None: self.va = vel[2]
            else:
                kn = 3 + 6 * st; le = .4 * math.sin(max(qk[kn], .2) / 2) * M
                fr = dt / le
                self.ze += self.azp; self.zn += 1
                self.b1 -= fr * tau[kn] / self.kk[st]; self.b2 -= fr * clip(tau[kn], -180, 180)
                self.vb = vel[2]
            self.azp = az * dt
        if self.t % 10 == 0:
            self.dbg.append([st, round(sp, 2), round(c * vx + s_ * vy, 2), round(ef, 3), round(elat, 3), round(rpy[0], 3), round(rpy[1], 3), round(pos[2], 3),
                             round(tf, 2), round(tl, 2), round(self.berr, 2), round(self.v, 2), round(float(q[3 + 6 * st]), 2), round(float(q[9 - 6 * st]), 2), round(pos[2] + S[2], 3), round(lam, 2), self.wk + self.soft / 10, int(con[0] * 2 + con[1]), self.ftl[0], self.ftl[1], self.off[0], self.off[1], *self.gk, self.trim, *self.raw])
            self.dbg[-1] = [round(float(x), 3) for x in self.dbg[-1]]
            self.dbg = self.dbg[-5:]
            self.note = repr(self.dbg)
        return np.clip(u, -1, 1).tolist()
