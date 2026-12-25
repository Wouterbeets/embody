import math
import numpy as np

G = 9.81
HIPY, HIPZ = 0.105, -0.061
L1 = L2 = 0.40
SOLE = 0.06
MSC = np.array([1., 0.8, 1.0])
MZ = 0.065
AL = 3.0
SWT = np.array([80., 130., 140., 170., 100., 70.])
TAU = np.array([90., 140., 180., 180., 110., 80.])
QLO = np.radians([-25., -28., -75., -5., -45., -25.])
QHI = np.radians([25., 28., 55., 115., 45., 25.])
MT, MS, MF = 4.5, 3.0, 1.2
MLEG = MT + MS + MF
MTR = 31.0
CTR = 0.18  # trunk com above pelvis origin (guess)
P = dict(vmax=1.8, T=0.40, width=0.15, zref=0.795, lift=0.085, acc=1.0, yawrate=0.6,
         kpz=120., kdz=18., kpa=(500., 500., 120.), kda=(45., 45., 14.), wsw=26., zsw=0.8,
         kdcm=1.2, lean=0.03)


def rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1., 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1., 0], [-s, 0, c]])


def rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def crs(a, b):
    """rows of a cross rows (or vector) b"""
    b = np.broadcast_to(b, a.shape)
    o = np.empty(a.shape)
    o[:, 0] = a[:, 1] * b[:, 2] - a[:, 2] * b[:, 1]
    o[:, 1] = a[:, 2] * b[:, 0] - a[:, 0] * b[:, 2]
    o[:, 2] = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    return o


def cr(a, b):
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


class Leg:
    """kinematics in world axes, relative to the pelvis origin"""

    def __init__(s, Rb, q, side):
        s.hip = Rb @ np.array([0., HIPY * side, HIPZ])
        R0 = Rb @ rz(q[0])
        R1 = R0 @ rx(q[1])
        R2 = R1 @ ry(q[2])
        R3 = R2 @ ry(q[3])
        R4 = R3 @ ry(q[4])
        s.Rf = R4 @ rx(q[5])
        s.knee = s.hip - L1 * R2[:, 2]
        s.ank = s.knee - L2 * R3[:, 2]
        y = R1[:, 1]
        s.A = np.array([Rb[:, 2], R0[:, 0], y, y, y, R4[:, 0]])
        s.Pj = np.array([s.hip, s.hip, s.hip, s.knee, s.ank, s.ank])
        s.c = (0.5 * (s.hip + s.knee), 0.5 * (s.knee + s.ank), s.ank + s.Rf @ np.array([0.035, 0, -0.03]))

    def jac(s, p, n=6):
        J = crs(s.A, p - s.Pj)
        if n < 6:
            J[n:] = 0
        return J  # 6x3 (rows are joints)

    def links(s):
        s.J = (s.jac(s.c[0], 3), s.jac(s.c[1], 4), s.jac(s.c[2], 6))
        s.grav = -G * (MT * s.J[0][:, 2] + MS * s.J[1][:, 2] + MF * s.J[2][:, 2])  # J^T m g


def ik(Rb, side, ank, Rf):
    hip = Rb @ np.array([0., HIPY * side, HIPZ])
    r = Rf.T @ (hip - ank)
    d = math.sqrt(r @ r)
    dm = 0.7985
    if d > dm:
        r = r * (dm / d)
        d = dm
    ck = (d * d - L1 * L1 - L2 * L2) / (2 * L1 * L2)
    k = math.acos(max(-1., min(1., ck)))
    ar = math.atan2(r[1], r[2])
    al = math.asin(max(-1., min(1., L1 * math.sin(math.pi - k) / max(d, .05))))
    ap = -math.atan2(r[0], math.copysign(math.hypot(r[1], r[2]), r[2])) - al
    ar = -(-ar)
    # Rf = Rb Rz Rx Ry(h+k+a) Rx(ar) ;  foot sees hip at r:  Rx(-ar)Ry(-a)...
    R = Rb.T @ Rf @ rx(-ar) @ ry(-(ap) - k)
    q0 = math.atan2(-R[0, 1], R[1, 1])
    q1 = math.atan2(R[2, 1], -R[0, 1] * math.sin(q0) + R[1, 1] * math.cos(q0))
    q2 = math.atan2(-R[2, 0], R[2, 2])
    return np.array([q0, q1, q2, k, ap, ar])


from reader import read


class Controller:
    def __init__(self):
        self.note = []
        self.first = None
        self.bias = np.zeros(2)
        self.nb = 0
        self.falls = 0
        self.vcap = 9.
        self.reset()

    def reset(self):
        self.on = False
        self.ts = 0.
        self.side = 0
        self.vd = np.zeros(2)
        self.mass = 1.0
        self.kf = [1., 1.]
        self.ld = 0.
        self.calm = 0.
        self.el = 0.
        self.T = P['T'] - (0.05 if self.calm > 0 else 0.)
        self.fzl = 475.
        self.rho = [None, None]
        self.nf = 0
        self.sf = self.v0 = self.v1 = 0.
        self.weak = 0.
        self.nstep = 0
        self.slip = 0.
        self.last_t = None

    def act(self, st):
        s = read(st)
        if s is None:
            self.note = repr(st)[:1500]
            return [0.] * 12
        if s['down']:
            if self.on:
                self.falls += 1
                self.vcap = max(0.9, min(self.vcap, P['vmax']) - 0.25)
            m, wk, ld, kf = self.mass, self.weak, self.ld, self.kf
            self.reset()
            self.mass, self.weak, self.ld, self.kf = min(m, 1.35), wk, ld, kf
            self.note = 'down'
            return [0.] * 12
        return self.ctl(s)

    def ctl(self, s):
        q, dq = s['q'], s['dq']
        t = s['t']
        dt = 0.002
        rpy = s['rpy']
        rl, pt, yaw = rpy[0] - self.bias[0], rpy[1] - self.bias[1], rpy[2]
        Rb = rz(yaw) @ ry(pt) @ rx(rl)
        w = Rb @ s['w']
        pos, vel = s['p'], s['v']
        legs = (Leg(Rb, q[:6], 1), Leg(Rb, q[6:], -1))
        for L in legs:
            L.links()
        if not self.on:
            self.on = True
            self.yawd = yaw
            self.ts = 0.
            self.side = 0
            self.vd = np.zeros(2)
            self.start_swing(1, pos + legs[1].ank)
            self.zr = pos[2]
        # --- com
        com = MTR * (Rb[:, 2] * CTR)
        vcom = MTR * (vel + cr(w, Rb[:, 2] * CTR))
        for i, L in enumerate(legs):
            dqi = dq[6 * i:6 * i + 6]
            for k, m in enumerate((MT, MS, MF)):
                com = com + m * L.c[k]
                vcom = vcom + m * (vel + cr(w, L.c[k]) + dqi @ L.J[k])
        M0 = MTR + 2 * MLEG
        com = com / M0
        vcom = vcom / M0
        cw = pos + com
        # --- goal
        T = self.T
        d = s['goal'] - pos[:2]
        dist = math.hypot(*d)
        ga = math.atan2(d[1], d[0])
        e = wrap(ga - self.yawd)
        spd = math.hypot(*self.vd)
        yr = P['yawrate'] * (1.0 if spd > 0.9 else 1.0 + 0.8 * (0.9 - spd) / 0.9)
        self.yawd = wrap(self.yawd + max(-yr, min(yr, 3 * e)) * dt)
        e = wrap(self.yawd - yaw)
        if abs(e) > 0.35:
            self.yawd = wrap(yaw + math.copysign(0.35, e))
        ey = wrap(ga - yaw)
        sp = min(self.vcap, P['vmax']) - 0.25 * self.weak
        # after a push or a stumble, walk slower for a while
        self.calm = max(0., self.calm - dt)
        if self.nstep > 4 and (self.el > 0.13 or math.hypot(vcom[0], vcom[1]) - spd > 0.45):
            self.calm = 3.0
        if self.calm > 0:
            sp = min(sp, 1.35)
        sp *= max(0.05, min(1., (math.cos(ey) - 0.3) / 0.6))
        # sideways speed is limited, the hips have little room there
        la = max(-0.35, min(0.35, sp * math.sin(ey)))
        fo = sp * math.cos(ey)
        c, s_ = math.cos(yaw), math.sin(yaw)
        vt = np.array([c * fo - s_ * la, s_ * fo + c * la])
        dv = vt - self.vd
        n = math.hypot(*dv)
        acc = P['acc'] if vt @ vt > self.vd @ self.vd else 2.0
        self.vd = self.vd + dv * min(1., acc * dt / max(n, 1e-6))
        # --- phase
        self.ts += dt
        si, wi = self.side, 1 - self.side
        S, W = legs[si], legs[wi]
        early = s['contact'][wi] and self.ts > 0.6 * T
        reached = self.ts > T + 0.12
        if early or reached:
            self.leg_strength(si, abs(rl) < 0.2 and abs(pt) < 0.25)
            self.side = wi
            self.ts = 0.
            self.nstep += 1
            self.start_swing(si, pos + S.ank)
            si, wi = wi, si
            S, W = W, S
        sgn = 1. if si == 0 else -1.  # stance left: +1
        ts = self.ts
        om = math.sqrt(G / max(0.5, cw[2]))
        xi = cw[:2] + vcom[:2] / om
        cy, sy = math.cos(self.yawd), math.sin(self.yawd)
        ex, eyv = np.array([cy, sy]), np.array([-sy, cy])
        ank = pos + S.ank
        cyf = math.atan2(S.Rf[1, 0], S.Rf[0, 0])
        fx_, fy_ = np.array([math.cos(cyf), math.sin(cyf)]), np.array([-math.sin(cyf), math.cos(cyf)])
        cop0 = ank[:2] + 0.03 * fx_
        eT = math.exp(om * T)
        lat = P['width'] / (1 + eT)
        b = self.vd * T / (eT - 1)
        # reference dcm offset from stance cop now
        ref = (b - sgn * lat * eyv) * math.exp(om * min(ts, T))
        err = (xi - cop0) - ref
        k = P['kdcm']
        # drifting sideways: put the next foot down sooner
        el = self.el = abs(float(err @ eyv))
        Tw = P['T'] * (1 - 0.3 * max(0., min(1., (el - 0.07) / 0.13)))
        if Tw < self.T and ts < 0.7 * self.T:
            self.T = max(Tw, self.T - 1.0 * dt, ts + 0.08)
        cx = max(-0.075, min(0.085, k * float(err @ fx_)))
        cyy = max(-0.042, min(0.042, k * float(err @ fy_)))
        cop = cop0 + cx * fx_ + cyy * fy_
        Tr = max(T - ts, 0.)
        g = math.exp(om * Tr)
        xie = cop + (xi - cop) * g
        tgt = xie - b - sgn * lat * eyv
        # keep the feet apart and in reach
        rel = tgt - cop0
        a_, l_ = float(rel @ ex), float(rel @ eyv)
        l_ = -sgn * max(0.13, min(0.55, -sgn * l_))
        a_ = max(-0.6, min(0.85, a_))
        tgt = cop0 + a_ * ex + l_ * eyv - 0.03 * ex
        # --- swing reference
        if ts < 0.72 * T or self.tgt is None:
            self.tgt = tgt
        tgt = self.tgt
        Trs = max(T - ts, 0.012)
        dl = tgt - self.sp
        aT = np.clip(-AL * (tgt - self.s0) / T**2, -35, 35)
        if self.fresh:
            self.fresh = False
            self.sa = -aT
        j = 60 * dl / Trs**3 - 36 * self.sv / Trs**2 - 9 * self.sa / Trs + 3 * aT / Trs
        if Trs > 0.02:
            self.sa = np.clip(self.sa + j * dt, -90, 90)
            self.sv = self.sv + self.sa * dt
            self.sp = self.sp + self.sv * dt
        else:
            self.sa = self.sa * 0
            self.sv = self.sv * 0.8
            self.sp = self.sp + 0.1 * (tgt - self.sp)
        u = min(1., ts / T)
        H = P['lift']
        zg = SOLE - 0.012
        zs = zg + (self.z0 - zg) * (1 - u) ** 2 + H * 16 * u * u * (1 - u)**2
        vz = (-2 * (self.z0 - zg) * (1 - u) + H * 32 * u * (1 - u) * (1 - 2 * u)) / T
        az = H * 32 * (1 - 6 * u + 6 * u * u) / T**2
        if ts > T:
            zs, vz, az = zg - 0.4 * (ts - T), -0.4, 0.
        pf = np.array([self.sp[0], self.sp[1], zs]) - pos
        # keep clear of the standing leg while passing it
        rs = self.sp - ank[:2]
        ap, lp = float(rs @ fx_), -sgn * float(rs @ fy_)
        if abs(ap) < 0.3 and lp < 0.14 and ts < 0.85 * T:
            self.bump += min(0.6 * dt, max(-0.6 * dt, (0.14 - max(lp, 0.02)) * math.cos(ap / 0.3 * 1.57) - self.bump))
        else:
            self.bump -= min(self.bump, 0.6 * dt)
        pf[:2] -= sgn * self.bump * fy_
        vf = np.array([self.sv[0], self.sv[1], vz])
        af = np.array([self.sa[0], self.sa[1], az])
        fy = self.yawd
        qd = ik(Rb, 1 if wi == 0 else -1, pf, rz(fy))
        qd = np.minimum(np.maximum(qd, QLO + 0.02), QHI - 0.02)
        J6 = np.hstack([W.jac(W.ank), W.A]).T
        JJ = J6 @ J6.T + 1e-3 * np.eye(6)
        rhs = np.empty((6, 2))
        rhs[:3, 0] = vf - vel - cr(w, W.ank)
        rhs[3:, 0] = -w
        rhs[:3, 1] = af
        rhs[3:, 1] = 0
        sol = J6.T @ np.linalg.solve(JJ, rhs)
        dqd = np.clip(sol[:, 0], -14, 14)
        qdd = np.clip(sol[:, 1], -150, 150)
        qw, dqw = q[6 * wi:6 * wi + 6], dq[6 * wi:6 * wi + 6]
        ws = P['wsw']
        acc = qdd + ws * ws * (qd - qw) + 2 * P['zsw'] * ws * (dqd - dqw)
        Mm = 0.08 * np.eye(6)
        for kk, (m, I, n) in enumerate(((MT, .06, 3), (MS, .04, 4), (MF, .008, 6))):
            Jk = W.J[kk]
            Aa = W.A[:n]
            Mm = Mm + m * (Jk @ Jk.T)
            Mm[:n, :n] += I * (Aa @ Aa.T)
        tw = Mm @ acc - W.grav + 1.8 * dqw
        tw = np.clip(tw, -SWT, SWT)
        # --- swing reaction on trunk
        acc = np.linalg.solve(Mm, tw + W.grav - 1.8 * dqw)
        ct = Rb[:, 2] * CTR
        fs = np.array([0, 0, -MLEG * G])
        for kk, m in enumerate((MT, MS, MF)):
            fs = fs - m * (acc @ W.J[kk])
        fs = np.clip(fs, -250, 250)
        Ms = -(tw[:3] - 1.8 * dqw[:3]) @ W.A[:3] + cr(W.hip - ct, fs)
        # --- stance
        self.zr += max(-0.3 * dt, min(0.3 * dt, P['zref'] + 0.04 * self.weak - self.zr))
        ez = self.zr - pos[2]
        self.mass = max(0.8, min(1.6, self.mass + 8 * dt * max(-.05, min(.05, ez))))
        if ts > 0.05 and s['contact'][si]:
            if self.nf == 0:
                self.v0 = vel[2]
            self.nf += 1
            self.sf += self.fzl
            self.v1 += 0.1 * (vel[2] - self.v1) if self.nf > 1 else vel[2] - self.v1
        self.weak = max(0., min(1., (max(self.kf) - 1.12) / 0.15), self.weak - 0.1 * dt)
        fz = M0 * (G * self.mass + P['kpz'] * ez - P['kdz'] * vel[2])
        fz = max(100., min(1100., fz))
        self.fzl = fz
        lean = P['lean']
        kp, kd = P['kpa'], P['kda']
        # errors in yaw frame
        c, s_ = math.cos(yaw), math.sin(yaw)
        wl = np.array([c * w[0] + s_ * w[1], -s_ * w[0] + c * w[1], w[2]])
        ml = np.array([-kp[0] * rl - kd[0] * wl[0], kp[1] * (lean - pt) - kd[1] * wl[1],
                       kp[2] * wrap(self.yawd - yaw) - kd[2] * wl[2]])
        ml = np.clip(ml, [-140, -160, -50], [140, 160, 50])
        Mt = np.array([c * ml[0] - s_ * ml[1], s_ * ml[0] + c * ml[1], ml[2]]) - Ms * MSC
        cp = np.array([cop[0] - pos[0], cop[1] - pos[1], S.ank[2] - SOLE])
        r = cp - ct
        ft = fz - MLEG * G
        fx = (Mt[1] + r[0] * ft) / r[2]
        fyy = (r[1] * ft - Mt[0]) / r[2]
        hh = math.hypot(fx, fyy)
        mx = 0.55 * fz
        if hh > mx:
            fx *= mx / hh
            fyy *= mx / hh
        mzl = MZ * fz
        mz = max(-mzl, min(mzl, Mt[2] - (r[0] * fyy - r[1] * fx)))
        f = np.array([fx, fyy, fz])
        dqs = dq[6 * si:6 * si + 6]
        qs = q[6 * si:6 * si + 6]
        tS = -(S.jac(cp) @ f) - S.A[:, 2] * mz - S.grav + 1.8 * dqs
        # keep the sole flat
        tilt = cr(S.Rf[:, 2], np.array([0, 0, 1.]))
        wf = w + dqs @ S.A
        for jn in (4, 5):
            tS[jn] += 150 * float(tilt @ S.A[jn]) - 3. * float(wf @ S.A[jn])
        tS[3] *= min(2.6, self.kf[si] * (1 + 0.8 * max(0., min(1., (ez - 0.03) / 0.04))))
        # joint limit guard: knee must not hyperextend
        if qs[3] < 0.12:
            tS[3] += 400 * (0.12 - qs[3]) - 6 * min(0., dqs[3])
        if not s['contact'][si]:
            tS[4:] = 0.3 * tS[4:] - 1.0 * dqs[4:]
        # --- attitude bias from the flat stance foot
        if s['contact'][si] and 0.25 * T < ts < 0.75 * T:
            nz = rz(-yaw) @ S.Rf[:, 2]
            self.fl = (float(-nz[1]), float(nz[0]))
            self.obs(self.fl, dt)
        out = np.empty(12)
        out[6 * si:6 * si + 6] = tS / TAU
        out[6 * wi:6 * wi + 6] = tw / TAU
        out = np.clip(out, -1, 1)
        vs = vel + cr(w, S.ank) + dqs @ S.jac(S.ank)
        if round(t * 500) % 5 == 0:
            self.fine = getattr(self, 'fine', [])[-9:] + [' '.join('%d' % round(100 * z) for z in (
                ts, rl, pt, yaw, *w, S.Rf[0, 2], S.Rf[1, 2], cyf, *vs, ank[2], s['contact'][si], s['contact'][wi], fx/10, fyy/10, fz/10, mz/10, *(tS / TAU), W.ank[2] + pos[2], pf[2]-W.ank[2], *vel, *Ms/10))]
        self.note = [self.fine, si, round(ts, 3), *[round(float(z), 3) for z in (
            vcom[0] * cy + vcom[1] * sy, -vcom[0] * sy + vcom[1] * cy, err @ ex, err @ eyv, a_, l_,
            (pf - W.ank) @ [cy, sy, 0], (pf - W.ank) @ [-sy, cy, 0], pf[2] - W.ank[2], self.mass, *self.kf, *self.bias,
            self.calm, self.yawd, fz, fx * cy + fyy * sy, dist, S.Rf[2, 0], ank[2])], self.nstep,
            [round(float(z), 2) for z in out]]
        return out.tolist()

    def leg_strength(self, i, ok):
        """compare the lift each leg really gave with the lift asked for"""
        if self.nf > 60 and ok and self.nstep > 3:
            real = (G + (self.v1 - self.v0) / (self.nf * 0.002)) * (MTR + 2 * MLEG)
            self.rho[i] = max(0.3, min(2.5, real / (self.sf / self.nf)))
            if None not in self.rho:
                e = math.log(self.rho[1] / self.rho[0])
                if abs(e) > 0.04:
                    self.ld = max(-0.9, min(0.9, self.ld + 0.6 * max(-.6, min(.6, e))))
                self.kf = [math.exp(max(0., self.ld)), math.exp(max(0., -self.ld))]
        elif not ok:
            self.rho = [None, None]
        self.nf = 0
        self.sf = self.v0 = self.v1 = 0.

    def obs(self, fl, dt):
        """the stance sole is flat, so what tilt it seems to have is the IMU's error"""
        self.nb += 1
        g = max(dt / (0.12 if max(abs(fl[0]), abs(fl[1])) > 0.03 else 0.6), 1. / (self.nb + 100))
        for i in (0, 1):
            self.bias[i] = max(-.3, min(.3, self.bias[i] + g * max(-.12, min(.12, fl[i]))))

    def start_swing(self, i, p):
        self.sp = p[:2].copy()
        self.s0 = self.sp
        self.bump = 0.
        self.fresh = True
        self.sv = np.zeros(2)
        self.sa = np.zeros(2)
        self.z0 = p[2]
        self.tgt = None
        self.T = P['T'] - (0.05 if self.calm > 0 else 0.)
