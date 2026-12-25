import os, math, ctypes, subprocess, tempfile, base64
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D2R = math.pi / 180
NAMES = [s + j for s in ('l_', 'r_') for j in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
TMAX = np.array([90, 140, 180, 180, 110, 80] * 2, float)
G = 9.81
DT = 0.002


def build():
    d = HERE
    out = os.path.join(d, 'dyn_%d.so' % os.getpid())
    try:
        subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', out, os.path.join(HERE, 'dyn.c'), '-lm'])
    except Exception:
        out = os.path.join(tempfile.mkdtemp(), 'dyn.so')
        subprocess.check_call(['cc', '-O2', '-shared', '-fPIC', '-o', out, os.path.join(HERE, 'dyn.c'), '-lm'])
    lib = ctypes.CDLL(out)
    try:
        os.remove(out)
    except OSError:
        pass
    return lib


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def rpyR(r, p, y):
    cr, sr, cp, sp = math.cos(r), math.sin(r), math.cos(p), math.sin(p)
    return Rz(y) @ np.array([[cp, sp * sr, sp * cr], [0, cr, -sr], [-sp, cp * sr, cp * cr]])


def rotvec(E):
    """small rotation vector of a rotation matrix"""
    v = 0.5 * np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])
    return v


def read(s):
    """any known telemetry layout -> (t, down, pos, vel, rpy, gyro, q, dq, contact, goal)"""
    if 'q' in s:
        return (s['t'], str(s.get('status', 'ok')).lower() == 'down', [s['x'], s['y'], s['z']], [s['vx'], s['vy'], s['vz']],
                [s['roll'], s['pitch'], s['yaw']], [s['wx'], s['wy'], s['wz']], s['q'], s['dq'], s['contact'], s['goal'])
    down = str(s.get('state', 'ok')).lower() == 'down'
    f = s['feet']
    if 'base' in s:
        b = s['base']
        return (s['seq'], down, b['pos'], b['vel'], b['rpy'], b['gyro'], s['joints']['pos'], s['joints']['vel'], [f['L'], f['R']], s['nav']['goal'])
    i, o, j = s['imu'], s['odom'], s['joints']
    return (s['seq'], down, [o['x_m'], o['y_m'], o['z_m']], o['v_mps'], [i['roll_deg'] * D2R, i['pitch_deg'] * D2R, i['yaw_deg'] * D2R],
            [g * D2R for g in i['gyro_dps']], [j[n]['pos_deg'] * D2R for n in NAMES], [j[n]['vel_dps'] * D2R for n in NAMES],
            [float(f['left']), float(f['right'])], s['nav']['waypoint'])


P = dict(
    zref=0.82, T=0.32, W=0.19, vmax=2.03, vturn=0.9, turn=0.9, lift=0.085, mz=0.055, pitch=0.03,
    cop0=-0.02, copd=0.11, kcop=1.5, trunk=(31.0, 0.0, 0.21, 0.95, 0.85, 0.48), ramp=1.0,
)


class Controller:
    def __init__(self):
        self.lib = build()
        self.lib.dyn.restype = None
        self.lib.dyn.argtypes = [ctypes.c_void_p] * 11
        self.tp = np.array(P['trunk'], float)
        self.M = np.zeros((18, 18)); self.h = np.zeros(18); self.cm = np.zeros(10); self.F = np.zeros(264)
        self.off = np.zeros(2); self.est = None; self.resid = np.zeros(2)
        self.note = ''
        self.buf = []
        self.gain = np.ones(2)
        self.dm = 0.0
        self.err = 0
        self.last = np.zeros(12)
        self.reset()

    def reset(self):
        self.walking = False
        self.wait = 0
        self.down = False
        self.vint = 0.0
        self.est = None
        self.tau = np.zeros(12)
        self.ez = np.zeros(2); self.en = [0, 0]; self.A = np.ones(2); self.B = -np.ones(2) * .2; self.vz0 = None; self.vzn = 0
        self.nstep = 0

    def act(self, state):
        try:
            return self._act(state)
        except Exception as e:
            self.err += 1
            self.note = 'ERR %d %r' % (self.err, e)
            if self.err > 200:
                self.walking = False
            return [float(v) for v in self.last]

    # ---------------------------------------------------------------- tilt
    def tilt(self, rpy, gyro):
        r, p = rpy[0], rpy[1]
        rep = np.array([r, p])
        if self.est is None:
            self.est = rep - self.off
            self.resid[:] = 0
        er, ep = self.est
        wx, wy, wz = gyro
        rd = wx + math.tan(ep) * (wy * math.sin(er) + wz * math.cos(er))
        pd = wy * math.cos(er) - wz * math.sin(er)
        self.est = self.est + DT * np.array([rd, pd])
        e = rep - self.off - self.est
        self.resid += 0.25 * (e - self.resid)
        if np.max(np.abs(self.resid)) > 0.022:
            self.jump = getattr(self, 'jump', 0) + 1
            if self.jump > 6:
                self.off = self.off + self.resid
                self.resid[:] = 0
                self.jump = 0
        else:
            self.jump = 0
            self.est = self.est + 0.02 * e
        return self.est

    # ---------------------------------------------------------------- main
    def _act(self, s):
        t, down, pos, vel, rpy, gyro, q, dq, con, goal = read(s)
        self.t = t
        if down:
            if not self.down:
                self.reset(); self.down = True
            return [0.0] * 12
        if self.down:
            self.reset()
        pos = np.array(pos, float); vel = np.array(vel, float); gyro = np.array(gyro, float)
        q = np.array(q, float); dq = np.array(dq, float); goal = np.array(goal, float)[:2]
        tl = self.tilt(rpy, gyro)
        # after a sensor jump, trim what is left of it: in mid-stance the standing foot is flat
        if (self.off[0] != 0 or self.off[1] != 0) and self.walking and 0.10 < self.ts < 0.20 and con[self.st] and self.trb < 0.1:
            j = 6 * self.st
            dev = np.array([tl[0] + q[j + 1] + q[j + 5], tl[1] + q[j + 2] + q[j + 3] + q[j + 4] + 0.004])
            if max(abs(dev)) < 0.07:
                dev = dev * DT / 0.8
                self.off = self.off + dev
                self.est = self.est - dev
                tl = self.est
        yaw = rpy[2]
        R = rpyR(tl[0], tl[1], yaw)
        w = R @ gyro
        tp = self.tp.copy(); tp[0] += self.dm
        R = np.ascontiguousarray(R)
        self.lib.dyn(*[a.ctypes.data for a in (pos, R, vel, w, q, dq, tp, self.M, self.h, self.cm, self.F)])
        F = self.F.reshape(2, 132)
        self.feet = [dict(p=f[0:3], R=f[3:12].reshape(3, 3), J=f[12:120].reshape(6, 18), a=f[120:126], v=f[126:132]) for f in F]
        if not self.walking:
            self.start(pos, yaw)
        self.plan(pos, vel, yaw, goal, con)
        tau = self.solve(pos, vel, R, w, q, dq)
        cmd = tau / TMAX
        cmd[3] *= self.gain[0]; cmd[9] *= self.gain[1]
        cmd = np.clip(cmd, -1, 1)
        self.last = cmd
        self.log(pos, vel, tl, yaw, w, q, dq, cmd, con)
        return cmd.tolist()

    def start(self, pos, yaw):
        self.walking = True
        self.t0 = self.t
        self.head = yaw; self.hrate = 0.0
        self.st = 0            # stance leg: 0 left
        self.sg = 1.0          # side of stance foot (+1 left)
        self.ts = 0.0          # time in step
        self.T = 0.22
        self.zr = pos[2]; self.zv = 0.0
        self.vcmd = 0.0
        self.trb = 0.0; self.vlp = None
        self.liftoff()

    def liftoff(self):
        f = self.feet[1 - self.st]
        self.sp = f['p'].copy(); self.sv = np.zeros(3); self.sa = np.zeros(3)
        self.syaw = math.atan2(f['R'][1, 0], f['R'][0, 0]); self.syawv = 0.0
        self.sR0 = f['R'].copy()
        self.z0 = f['p'][2]
        self.tgt = f['p'].copy()
        self.pz = 0.0

    def plan(self, pos, vel, yaw, goal, con):
        ts = self.ts = self.ts + DT
        sw = 1 - self.st
        ph = ts / self.T
        if (con[sw] and ph > 0.7 and self.sp[2] < 0.085) or ts > self.T + 0.08:
            self.endstep()
            self.st = sw; self.sg = -self.sg
            self.ts = ts = 0.0
            self.T = P['T'] if self.nstep > 0 else 0.26
            self.nstep += 1
            self.liftoff()
            sw = 1 - self.st
        self.yaw = yaw
        self.navigate(pos, goal)
        # desired pelvis height
        z = P['zref']
        # late in the step the stance leg must not lock straight
        s0 = self.feet[self.st]['p']; hp = self.hipxy(pos)
        dx = hp - s0[:2]
        ddx = dx + vel[:2] * 0.04
        z = min(z, 0.12 + math.sqrt(max(0.4, 0.782 ** 2 - ddx @ ddx)))
        self.zv = max(-0.6, min(0.35, (12 if z < self.zr else 6) * (z - self.zr)))
        self.zr += DT * self.zv
        cm = self.cm; m = cm[9]
        zc = max(0.6, cm[2])
        om = math.sqrt(G / zc)
        c = cm[0:2]; Lc = cm[6:9]
        cd = np.array([cm[3] + Lc[1] / (m * zc), cm[4] - Lc[0] / (m * zc)])
        xi = c + cd / om
        self.xi = xi
        sf = self.feet[self.st]
        fy = math.atan2(sf['R'][1, 0], sf['R'][0, 0])
        T = P['T']; W = P['W']
        Rf = np.array([[math.cos(fy), -math.sin(fy)], [math.sin(fy), math.cos(fy)]])
        foot = sf['p'][:2]
        # heading of the next stance
        rem = max(0.0, self.T - ts)
        hn = self.head + self.hrate * (rem + 0.5 * T)
        hm = self.head + self.hrate * (rem + 1.0 * T)
        def rot(a):
            return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        ew = math.exp(om * T)
        vn = self.cm[3] * math.cos(self.head) + self.cm[4] * math.sin(self.head)
        self.vlp = vn if self.vlp is None else self.vlp + DT / 0.08 * (vn - self.vlp)
        L = (self.vcmd + self.vint - 1.5 * max(0.0, self.vlp - 1.82)) * T
        # the centre of pressure rolls from heel to toe by D; capture point relative to it: D/(om T) + C e^(om t)
        D = P['copd'] * min(1.0, max(0.0, self.vcmd / 1.5)); c0 = P['cop0'] + 0.5 * (P['copd'] - D)
        pt = D / (om * T)
        kx = (L - D) / (ew - 1)
        off = rot(hm) @ np.array([kx + pt, self.sg * W / (ew + 1)])
        er = math.exp(-om * rem)
        fr = min(1.0, max(0.0, 1 - rem / T))
        cx = c0 + D * fr
        ref = Rf @ np.array([cx, 0.0]) + foot + rot(hn - self.hrate * 0.5 * T) @ np.array([pt + kx * ew * er, -self.sg * W * ew / (ew + 1) * er])
        e = Rf.T @ (xi - ref)
        k = P['kcop']
        cop = np.array([cx, 0.0]) + k * e
        cop[0] = min(0.125, max(-0.055, cop[0])); cop[1] = min(0.036, max(-0.036, cop[1]))
        self.cop = cop
        self.fyaw = fy
        copw = foot + Rf @ cop
        self.copw = copw
        # predicted capture point at touchdown, the pressure point keeps rolling (within the sole)
        ro = min(D * (1 - fr), max(0.0, 0.125 - cop[0]))
        vr = ro / (om * rem) if rem > 0.01 else 0.0
        vx = Rf @ np.array([vr, 0.0])
        xe = copw + Rf @ np.array([ro, 0.0]) + vx + (xi - copw - vx) * math.exp(om * rem)
        nxt = xe - off
        d = rot(hn).T @ (nxt - foot)
        d[0] -= c0
        lat = -self.sg * d[1]
        lat = min(0.48, max(0.15, lat))
        d[1] = -self.sg * lat
        pe = self.rel_end(pos, vel, foot, om, rem)
        d[0] = min(0.95, max(-0.6, d[0]))
        tg = foot + rot(hn) @ d
        hip = pe + rot(hn) @ np.array([0, -self.sg * 0.105])
        rr = tg - hip
        hz = self.zr - 0.06 - 0.06
        rm = math.sqrt(max(0.05, 0.772 ** 2 - hz ** 2))
        n = math.hypot(rr[0], rr[1])
        if n > rm:
            tg = hip + rr * rm / n
        # the foot often lands about 0.05 s early: it must be within reach of the hip then, too
        hip = self.rel_end(pos, vel, foot, om, max(0.0, rem - 0.055)) + rot(hn) @ np.array([0, -self.sg * 0.105])
        rr = tg - hip
        rm = math.sqrt(max(0.05, 0.785 ** 2 - hz ** 2))
        n = math.hypot(rr[0], rr[1])
        if n > rm:
            tg = hip + rr * rm / n
        if rem > 0.03 or self.nstep == 0:
            self.tgt[:2] = tg
            self.tyaw = hn
        self.lat = lat; self.fwd = d[0]
        self.swing(rem)

    def hipxy(self, pos):
        return pos[:2] + self.sg * 0.105 * np.array([-math.sin(self.head), math.cos(self.head)])

    def rel_end(self, pos, vel, foot, om, rem):
        """pelvis position at touchdown (moves with the centre of mass)"""
        ch, sh = math.cosh(om * rem), math.sinh(om * rem)
        c = self.cm[0:2]; v = self.cm[3:5]
        ce = self.copw + (c - self.copw) * ch + v * sh / om
        return ce + (pos[:2] - c)

    def navigate(self, pos, goal):
        d = goal - pos[:2]
        dist = math.hypot(d[0], d[1])
        b = wrap(math.atan2(d[1], d[0]) - self.head)
        el = (self.t - self.t0) * DT
        v = P['vmax'] - 1.3 * max(0.0, min(1.0, abs(b) - 0.05))
        # heavier body, slower; anything unusual (twisted, tilted, too fast) slows it for a while
        v -= 0.02 * self.dm + 0.08 * (max(self.gain) - 1.0)
        vn = self.cm[3] * math.cos(self.head) + self.cm[4] * math.sin(self.head)
        hy = abs(wrap(self.yaw - self.head))
        bad = max(hy - 0.18, 0) / 0.25 + max(abs(self.est[0]) - 0.04, 0) / 0.05 + max(abs(self.est[1] - 0.04) - 0.05, 0) / 0.06 + max((self.vlp or 0.0) - 1.95, 0) / 0.2
        self.trb = max(self.trb - DT / 1.5, min(1.3, bad))
        v -= 0.6 * min(1.0, self.trb)
        v = max(P['vturn'], v)
        v = min(v, 0.5 + 1.5 * el / P['ramp'])
        if el < 0.4:
            v = 0.3
        rmax = min(P['turn'], 1.0 / max(0.5, self.vcmd)) * min(1.0, el / 1.0)
        rate = max(-rmax, min(rmax, 2.5 * b))
        dr = 1.5 * DT
        self.hrate += max(-dr, min(dr, rate - self.hrate))
        self.head = wrap(self.head + self.hrate * DT)
        dv = 1.6 * DT
        self.vcmd += max(-2.0 * dv, min(dv, v - self.vcmd))
        self.bear = b
        if el > 1.0:
            vf = self.cm[3] * math.cos(self.head) + self.cm[4] * math.sin(self.head)
            self.vint = max(-0.2, min(0.5, self.vint + DT * 0.3 * (self.vcmd - vf)))
            self.vcmd = min(self.vcmd, vf + 0.45)

    def swing(self, rem):
        T = self.T; ts = self.ts
        # xy: minimum jerk replanned every tick
        r = max(rem - 0.01, 0.0)
        for i in (0, 1):
            p, v, a, g = self.sp[i], self.sv[i], self.sa[i], self.tgt[i]
            if r > 0.02:
                e = g - p
                j = 60 * e / r ** 3 - 36 * v / r ** 2 - 9 * a / r
                j = max(-9000, min(9000, j))
            else:
                j = 0; self.sa[i] = a = -40 * v
            self.sa[i] += j * DT
            self.sv[i] += self.sa[i] * DT
            self.sp[i] += self.sv[i] * DT
        # do not brush the standing leg on the way past
        sf = self.feet[self.st]['p']; ch, sh = math.cos(self.fyaw), math.sin(self.fyaw)
        dx, dy = self.sp[0] - sf[0], self.sp[1] - sf[1]
        fx = ch * dx + sh * dy; ly = -self.sg * (-sh * dx + ch * dy)
        if abs(fx) < 0.3 and ly < 0.15:
            k = -self.sg * min(0.15 - ly, 0.002)
            self.sp[0] -= sh * k; self.sp[1] += ch * k
            self.push = k
        # z: up quickly, down late
        zg = 0.06; H = P['lift']
        x = ts / T
        if x < 1:
            # s(x): bump with peak at 0.4
            u = x / 0.42 if x < 0.42 else 1 + (x - 0.42) / 0.58
            du = (1 / 0.42 if x < 0.42 else 1 / 0.58) / T
            base = zg + (self.z0 - zg) * (1 - x) ** 2
            zz = base + H * 0.5 * (1 - math.cos(math.pi * u))
            zv = H * 0.5 * math.pi * du * math.sin(math.pi * u) - 2 * (self.z0 - zg) * (1 - x) / T
            za = H * 0.5 * math.pi ** 2 * du * du * math.cos(math.pi * u)
            zv -= 0.1 * x; zz -= 0.1 * T * x * x / 2
        else:
            zv = -0.35; za = 0
            zz = self.sp[2] + zv * DT
        self.sp[2] = zz; self.sv[2] = zv; self.sa[2] = za
        # yaw
        dy = wrap(self.tyaw - self.syaw)
        if r > 0.02:
            v = dy / r * 1.3
        else:
            v = 0.0
        self.syawv += 0.08 * (v - self.syawv)
        self.syaw += self.syawv * DT

    def solve(self, pos, vel, R, w, q, dq):
        M, h = self.M, self.h
        st, sw = self.feet[self.st], self.feet[1 - self.st]
        n = 24
        J = st['J']
        C = np.zeros((12, n)); d = np.zeros(12)
        C[:6, :18] = M[:6]; C[:6, 18:] = -J[:, :6].T; d[:6] = -h[:6]
        C[6:, :18] = J
        d[6:] = -st['a']
        d[6:9] -= 20 * st['v'][:3]
        d[9:12] -= 20 * st['v'][3:6]
        A = []; b = []
        def add(row, rhs, wt):
            A.append(row * wt); b.append(rhs * wt)
        # trunk orientation
        Rd = Rz(self.head) @ rpyR(0, P['pitch'], 0)
        e = R @ rotvec(R.T @ Rd)
        wd = np.array([0, 0, self.hrate])
        al = np.array([280, 280, 130.0]) * e + np.array([30, 30, 20.0]) * (wd - w)
        al = np.clip(al, -60, 60)
        I3 = np.zeros((3, n)); I3[0, 3] = I3[1, 4] = I3[2, 5] = 1
        A.append(I3 * np.array([[1.0], [1.0], [0.25]])); b.append(al * np.array([1.0, 1.0, 0.25]))
        # height
        r = np.zeros((1, n)); r[0, 2] = 1
        az = 150 * (self.zr - pos[2]) + 22 * (self.zv - vel[2])
        az = max(-7, min(12, az)); self.azd = az
        A.append(r * 2.0); b.append(np.array([az * 2.0]))
        # swing foot
        a = np.zeros(6)
        a[:3] = self.sa + 700 * (self.sp - sw['p']) + 45 * (self.sv - sw['v'][:3])
        Rs = Rz(self.syaw)
        a[3:] = 700 * (Rs @ rotvec(Rs.T @ (Rs @ sw['R'].T) @ Rs)) + 45 * (np.array([0, 0, self.syawv]) - sw['v'][3:])
        a[:3] = np.clip(a[:3], -200, 200)
        r = np.zeros((6, n)); r[:, :18] = sw['J']
        wt = np.array([.4, .4, .4, .05, .05, .05])
        A.append(r * wt[:, None]); b.append((a - sw['a']) * wt)
        # centre of pressure, in the foot's yaw frame
        cy, sy = math.cos(self.fyaw), math.sin(self.fyaw)
        r = np.zeros((3, n))
        px, py = self.cop
        # Mx = py Fz + .06 Fy ; My = -.06 Fx - px Fz
        r[0, 21:23] = cy, sy; r[0, 18:20] = 0.06 * sy, -0.06 * cy; r[0, 20] = -py
        r[1, 21:23] = -sy, cy; r[1, 18:20] = 0.06 * cy, 0.06 * sy; r[1, 20] = px
        cpw = np.array([cy * px - sy * py, sy * px + cy * py])
        r[2, 23] = 0.05; r[2, 18] = 0.05 * cpw[1]; r[2, 19] = -0.05 * cpw[0]
        A.append(r); b.append(np.zeros(3))
        r = np.zeros((18, n)); r[np.arange(18), np.arange(18)] = 0.01
        A.append(r); b.append(np.zeros(18))
        # torque map tau = Mj qdd + hj - Jj' f
        Tq = np.hstack([M[6:], -J[:, 6:].T]); hj = h[6:]
        lim = 0.97 * TMAX.copy()
        lim[3] /= max(1.0, self.gain[0]); lim[9] /= max(1.0, self.gain[1])
        damp = 1.8 * dq
        # passive damping helps or hurts: motor torque = tau + damping
        pinned = {}
        for it in range(4):
            AA = np.vstack(A); bb = np.concatenate(b)
            K = np.zeros((36, 36))
            K[:n, :n] = AA.T @ AA
            K[:n, n:] = C.T; K[n:, :n] = C
            x = np.linalg.solve(K, np.concatenate([AA.T @ bb, d]))[:n]
            tau = Tq @ x + hj + damp
            bad = False
            for j in np.nonzero(np.abs(tau) > lim * 1.01)[0]:
                if j not in pinned:
                    lj = math.copysign(lim[j], tau[j])
                    pinned[j] = 1; bad = True
                    A.append(Tq[j:j + 1] * 1.0); b.append(np.array([(lj - hj[j] - damp[j]) * 1.0]))
            Fz = max(50.0, x[20]); tr = np.zeros((1, n)); tr[0, 23] = 1; tr[0, 18] = cpw[1]; tr[0, 19] = -cpw[0]
            mz = float(tr[0] @ x); ml = P['mz'] * Fz
            if abs(mz) > ml and 'mz' not in pinned:
                pinned['mz'] = 1; bad = True
                A.append(tr); b.append(np.array([math.copysign(ml, mz)]))
            if not bad:
                break
        self.nit = it
        self.x = x
        # expected vertical acceleration against the measured one
        ph = self.ts / self.T
        if 0.25 < ph < 0.85:
            if self.vz0 is None:
                self.vz0 = vel[2]; self.vzi = 0.0; self.vzn = 0; self.sa_ = 0.0; self.sb_ = 0.0
                self.vzl = []
            self.vzn += 1
            self.vzi += x[2] * DT
            if self.vzn % 5 == 1:
                # effect of this knee's torque and of a heavier trunk on the pelvis acceleration
                kk = 3 + 6 * self.st
                KK = np.zeros((24, 24)); KK[:18, :18] = M; KK[:18, 18:] = J.T; KK[18:, :18] = J
                rh = np.zeros((24, 2)); rh[6 + kk, 0] = 1.0; rh[2, 1] = -(G + x[2])
                so = np.linalg.solve(KK, rh)
                self.sk = so[2, 0] * tau[kk]; self.sm = so[2, 1]
            self.sa_ += self.sk; self.sb_ += self.sm
            self.vzl.append(vel[2] - self.vzi)
        return tau

    vz0 = None; vzn = 0; sc = 1.0

    def endstep(self):
        i = self.st
        if self.vzn > 40:
            n = self.vzn; l = self.vzl
            e = (np.mean(l[-8:]) - np.mean(l[:8])) / ((n - 8) * DT)
            self.A[i] = self.sa_ / n; self.B[i] = self.sb_ / n
            e = max(-9.0, min(9.0, e))
            self.ez[i] += 0.5 * (e - self.ez[i])
            self.en[i] += 1
            if min(self.en) >= 4 and self.A[i] > 2:
                dm = self.ez / np.minimum(self.B, -0.05)     # extra trunk mass each leg would imply
                lo = min(dm) if min(dm) > 0 else (max(dm) if max(dm) < 0 else 0.0)
                self.dm = max(0.0, min(25.0, self.dm + 0.12 * lo))
                r = self.ez[i] - lo * self.B[i]
                ratio = max(0.4, min(1.6, 1 + r / self.A[i]))
                if abs(r) > 0.3:
                    self.gain[i] = max(1.0, min(2.4, self.gain[i] * ratio ** -0.35))
        self.vz0 = None; self.vzn = 0

    def log(self, pos, vel, tl, yaw, w, q, dq, cmd, con):
        if self.t % 5 == 0:
            f0, f1 = self.feet
            b = np.array([pos[0], pos[1], 0.0])
            self.buf.append(np.concatenate([[(self.t % 1000) / 10], pos, vel, tl, [yaw], w, q, dq, cmd, [con[0] + 2 * con[1]],
                [self.st, self.ts, self.head, self.vcmd, self.trb], self.xi - b[:2], self.cop, self.tgt - b, self.sp - b, f0['p'] - b, f1['p'] - b, [self.lat, self.fwd],
                self.off, self.ez, self.gain, [self.dm]]).astype(np.float16))
            self.buf = self.buf[-10:]
        if self.t % 50 >= 48 or self.t % 50 == 0:
            self.note = base64.b85encode(np.array(self.buf).tobytes()).decode()
