import ctypes, os, subprocess, tempfile, math
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np
from numpy import array, zeros, dot
HERE = os.path.dirname(os.path.abspath(__file__))
PD = ctypes.POINTER(ctypes.c_double)
GEAR = array([90, 140, 180, 180, 110, 80] * 2, float)
NAMES = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
DT = 0.002
G = 9.81
D2R = math.pi / 180

P = dict(vmax=2.0, T=0.31, W=0.14, sep=0.12, clr=0.122, ti=0.2, vturn=1.68, racc=2.5, kpy=250., kdy=30., zp=0.81, lift=1.0, toe=0.4, pnx=0.03, acc=1.4, dec=2.0, kcop=1.6, pitch=0.03,
         wmax=0.65, alat=0.95, kpo=250., kdo=30., kpz=160., kdz=25., kps=700., kds=50., kpr=500., kdr=40., mz=0.11,
         reach=0.38, ki=0.25, kflat=0.5, wv=1.7, wz=0.022, wp=0.12, wx=0.02, Tmin=0.9, hyl=0.38, svt=0.15, lw=0.35, fbx=55., vey=2.0, dec2=2.0, rf=0.32, vx=0.6, cx0=-0.045, cx1=0.1, vsh=1.7, wslow=1.4, mu=0.65, mt=31., cz=0.2, cx=0.0, launch=0.35)


def build():
    src = os.path.join(HERE, "dyn.c")
    for d in (HERE, tempfile.gettempdir()):
        out = os.path.join(d, "dyn_%d.so" % os.getpid())
        for fl in (["-O3", "-march=native"], ["-O2"]):
            try:
                subprocess.run(["cc", *fl, "-shared", "-fPIC", "-o", out, src, "-lm"], check=True, capture_output=True)
                lib = ctypes.CDLL(out)
                try: os.remove(out)
                except OSError: pass
                return lib
            except Exception as e:
                err = e
    raise err


CX = [0.0, 0.0, 0.0132, 0.0346, 0.1427, 0.3626, 0.6671, 0.8539, 0.9705, 0.9999, 1.0]
CZ = [0.0, 0.0, 0.0061, 0.0377, 0.139, 0.1288, 0.1098, 0.058, 0.0162, 0.004, 0.0]


def table(c, k=5, n=1001):
    K = len(c); t = np.concatenate([[0] * k, np.linspace(0, 1, K - k + 1), [1] * k]); x = np.minimum(np.linspace(0, 1, n), 1 - 1e-12)
    N = [((t[i] <= x) & (x < t[i + 1])) * 1. for i in range(len(t) - 1)]
    for d in range(1, k + 1):
        N = [(0 if t[i+d] == t[i] else (x-t[i])/(t[i+d]-t[i])*N[i]) + (0 if t[i+d+1] == t[i+1] else (t[i+d+1]-x)/(t[i+d+1]-t[i+1])*N[i+1]) for i in range(len(N)-1)]
    p = sum(a * b for a, b in zip(c, N)); v = np.gradient(p, 1 / (n - 1)); a = np.gradient(v, 1 / (n - 1))
    a[:3] = a[3]; a[-3:] = a[-4]
    return p.tolist(), v.tolist(), a.tolist()


def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def clip(x, a, b): return a if x < a else b if x > b else x


def Rrpy(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return array([[cy*cp, cy*sp*sr - sy*cr, cy*sp*cr + sy*sr], [sy*cp, sy*sp*sr + cy*cr, sy*sp*cr - cy*sr], [-sp, cp*sr, cp*cr]])


def roterr(Rd, R):
    E = Rd @ R.T
    return 0.5 * array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])


class Controller:
    def __init__(self):
        self.lib = build(); self.tx = table(CX); self.tz = table(CZ)
        self.o = dict(M=zeros((18, 18)), h=zeros(18), com=zeros(3), L=zeros(3), P=zeros(3), m=zeros(1), fp=zeros((2, 3)), fR=zeros((2, 3, 3)),
                      fJ=zeros((2, 6, 18)), fa=zeros((2, 6)), fv=zeros((2, 6)), hip=zeros((2, 3)))
        self.i = [zeros(3), zeros(3), zeros((3, 3)), zeros(3), zeros(12), zeros(12), array([P['mt'], P['cx'], 0, P['cz'], 1.0, 0.9, 0.3])]
        self.args = [a.ctypes.data_as(PD) for a in self.i + list(self.o.values())]
        self.lib.dyn.restype = None
        self.u = 0.0; self.st = 0; self.bias = zeros(2); self.est = None; self.innov = zeros(2)
        self.ks = [1.0, 1.0]; self.ratio = [1.0, 1.0]; self.svm = 0.0; self.res = zeros(2); self.pv = None; self.npush = 0; self.tpush = -10**6; self.wk = 0.0; self.shoved = 0.0; self.dm = 0.0; self.dfc = [0.0, 0.0]; self.ftm = zeros(2)
        self.fmt = 1; self.nfall = 0; self.tick = 0
        self.note = ""; self.steps = []
        self.yw = 0.0; self.active = False; self.cm = zeros(12)

    # ---- telemetry
    def read(self, s):
        if 'imu' in s:
            self.fmt = 3
            i, o, j = s['imu'], s['odom'], s['joints']
            r, p, y = i['roll_deg'] * D2R, i['pitch_deg'] * D2R, i['yaw_deg'] * D2R
            w = array(i['gyro_dps'], float) * D2R
            pos = array([o['x_m'], o['y_m'], o['z_m']], float); v = array(o['v_mps'], float)
            q = array([j[n]['pos_deg'] for n in NAMES]) * D2R; dq = array([j[n]['vel_dps'] for n in NAMES]) * D2R
            c = (bool(s['feet']['left']), bool(s['feet']['right'])); g = s['nav']['waypoint']; st = s['state']
        elif 'base' in s:
            self.fmt = 2
            b = s['base']; pos = array(b['pos'], float); v = array(b['vel'], float); r, p, y = b['rpy']; w = array(b['gyro'], float)
            q = array(s['joints']['pos'], float); dq = array(s['joints']['vel'], float)
            c = (s['feet']['L'] > 0.5, s['feet']['R'] > 0.5); g = s['nav']['goal']; st = s['state']
        else:
            pos = array([s['x'], s['y'], s['z']], float); v = array([s['vx'], s['vy'], s['vz']], float)
            r, p, y = s['roll'], s['pitch'], s['yaw']; w = array([s['wx'], s['wy'], s['wz']], float)
            q = array(s['q'], float); dq = array(s['dq'], float); c = (s['contact'][0] > 0.5, s['contact'][1] > 0.5)
            g = s['goal']; st = s.get('status', 'ok')
        return pos, v, r, p, y, w, q, dq, c, g, str(st).lower() == 'down'

    def tilt(self, r, p, w):
        rep = array([r, p])
        if self.est is None: self.est = rep - self.bias
        r0, p0 = self.est
        cr, sr, tp = math.cos(r0), math.sin(r0), math.tan(clip(p0, -1.2, 1.2))
        self.est = self.est + DT * array([w[0] + (sr * w[1] + cr * w[2]) * tp, cr * w[1] - sr * w[2]])
        inn = rep - self.bias - self.est
        self.innov += 0.12 * (inn - self.innov)
        if self.tick > 100 and np.abs(self.innov).max() > 0.02 :
            self.jump = getattr(self, 'jump', 0) + 1
            if self.jump > 12:
                self.bias = self.bias + self.innov; self.innov = zeros(2); self.jump = 0
        else:
            self.jump = 0
            self.est = self.est + 0.01 * inn
        return self.est

    def start(self, pos, yaw, fp):
        self.active = True; self.pv = None; self.svm = 0.0
        self.t0 = self.tick
        self.psi = yaw; self.xem = 0.0; self.eym = 0.0; self.eyf = 0.0; self.rate = 0.0; self.vref = 0.0; self.vi = 0.0; self.vlp = 0.0
        self.st = 0; self.T = 0.22; self.newstep(fp, first=True)

    def adapt(self, i, d):
        self.dfc[i] = d; a, b = self.dfc
        c = min(a, b) if min(a, b) > 0 else max(a, b) if max(a, b) < 0 else 0.0
        self.dm = clip(self.dm + 0.25 * 48 * c, -3.0, 25.0)
        self.ks[i] = clip(self.ks[i] * math.exp(0.5 * (d - c)), 1.0, 2.3)

    def newstep(self, fp, first=False):
        sw = 1 - self.st
        self.p0 = fp[sw].copy(); self.ftf = None; self.kap = 0.0; self.bmp = 0.0; self.sp = fp[sw].copy(); self.sv = zeros(3) if first else self.o['fv'][sw, :3].copy(); self.sa = zeros(3)
        self.pz0 = fp[sw, 2]
        self.anch = fp[self.st].copy()
        self.blat = None if first else getattr(self, 'bnext', None)
        self.tau_ph = 0.0; self.u = 0.0; self.fre = [0., 0.]; self.rec = [0., 0., 0]; self.vz0 = None

    def act(self, s):
        pos, v, r, p, y, w, q, dq, con, goal, down = self.read(s)
        self.tick += 1
        if down:
            if self.active: self.nfall += 1; self.steps.append('FALL%.1f' % (self.tick * DT))
            self.active = False; self.est = None; self.note = 'down'; self.tdown = self.tick
            return [0.0] * 12
        r, p = self.tilt(r, p, w)
        R = Rrpy(r, p, y); ww = R @ w
        I = self.i; o = self.o
        I[0][:] = pos; I[1][:] = v; I[2][:] = R; I[3][:] = ww; I[4][:] = q; I[5][:] = dq; I[6][0] = P['mt'] + self.dm
        self.lib.dyn(*self.args)
        fp = o['fp']; m = o['m'][0]; com = o['com']
        if not self.active: self.start(pos, y, fp)
        age = (self.tick - self.t0) * DT
        # flat stance foot tells the tilt error
        if 0.25 < self.u < 0.8 and age > 0.5:
            Rs = o['fR'][self.st]; cy_, sy_ = math.cos(self.psi), math.sin(self.psi)
            z_ = Rs[:, 2]; fr = -( -sy_ * z_[0] + cy_ * z_[1]); fpit = cy_ * z_[0] + sy_ * z_[1]
            fl = array([clip(fr, -0.1, 0.1), clip(fpit, -0.1, 0.1)])
            self.ftm += 0.002 * (fl - self.ftm)
            if P['kflat'] and self.tick > 1500: self.bias = self.bias + P['kflat'] * DT * fl; self.est = self.est - P['kflat'] * DT * fl
        # push detector: velocity change that the commanded ground force does not explain
        cv = o['P'][:2] / m
        if self.pv is not None and age > 0.5: self.res = self.res * (1 - DT / 0.15) + (cv - self.pv - self.afc * DT)
        else: self.res = zeros(2); self.afc = zeros(2)
        self.pv = cv.copy()
        self.svm = max(self.svm * (1 - DT / 0.1), math.hypot(*self.res))
        # --- navigation
        ey0 = wrap(y - self.psi)
        gx, gy = goal[0] - pos[0], goal[1] - pos[1]
        be = wrap(math.atan2(gy, gx) - self.psi); dist = math.hypot(gx, gy)
        spd = max(0.3, self.vlp)
        rmax = min(P['wmax'] + (P['wslow'] - P['wmax']) * clip((1.3 - spd) / 0.6, 0, 1), P['alat'] / spd) * clip((age - 0.3) / 0.8, 0, 1)
        rd = clip(2.5 * be, -rmax, rmax)
        self.rate += clip(rd - self.rate, -P['racc'] * DT, P['racc'] * DT)
        self.psi = wrap(self.psi + self.rate * DT)
        vt = P['vmax'] - (P['vmax'] - P['vturn']) * clip((abs(be) - 0.08) / 0.2, 0, 1) - 1.3 * clip(abs(be) - 0.45, 0, 1.05)
        tl = (self.tick - self.tpush) * DT
        if self.tick > 4900 and self.svm > P['svt'] and tl > 4.0 and age > 1.0 and self.wk < 0.2:
            self.npush += 1; self.tpush = self.tick; tl = 0.0
        self.shoved = 1.0 if self.npush and (tl < 1.5 or (self.npush < 4 and 6.9 < tl < 10.0)) else 0.0
        vt = min(vt, P['vmax'] + self.shoved * (P['vsh'] - P['vmax']))
        if age < 3.0 : vt = min(vt, 1.6)
        self.wk += 0.003 * (clip((max(self.ks) - 1.3) / 0.5, 0, 1) - self.wk); wk = self.wk
        vt = min(vt, P['vmax'] + wk * (P['wv'] - P['vmax']))
        vt = min(vt, max(P['vmax'] - 4 * max(self.xem - 0.08, 0), 1.3))
        self.eym = max(self.eym * (1 - DT / 0.5), abs(ey0))
        vt = min(vt, max(1.3, P['vmax'] - P['vey'] * max(self.eym - 0.33, 0)))
        dec = P['dec2'] if self.xem > 0.1 or self.eym > 0.4 else P['dec']
        self.vref += clip(vt - self.vref, -dec * DT, P['acc'] * DT) if age > P['launch'] else 0.0
        ey = wrap(y - self.psi)
        self.yw += DT * (abs(ey) - self.yw) / 2.0
        self.eyf += DT / 0.3 * (ey - self.eyf)
        if abs(self.eyf) > 0.25:
            dpsi = 5.0 * DT * (self.eyf - math.copysign(0.25, self.eyf)); self.psi = wrap(self.psi + dpsi); self.eyf -= dpsi
        c, sn = math.cos(self.psi), math.sin(self.psi)
        H = array([[c, -sn], [sn, c]])
        self.vlp += 0.008 * (c * v[0] + sn * v[1] - self.vlp)
        if age > 2 and abs(self.vref - vt) < 0.05: self.vi = clip(self.vi + P['ki'] * DT * (self.vref - self.vlp), -0.4, 0.4)
        if age > 1.5: self.vref = min(self.vref, max(self.vlp + 0.45, 0.35))
        vd = self.vref + self.vi
        # --- phase
        T = self.T
        self.tau_ph += DT
        self.u += DT / T
        sw = 1 - self.st
        if (con[sw] and self.u > 0.7) or self.u > 1.4:
            n = self.rec[2]
            if n > 20:
                a_c = self.rec[0] / n; a_m = self.rec[1] / n
                rr = clip((G + a_m) / (G + a_c), 0.4, 1.6)
                self.ratio[self.st] += 0.3 * (rr - self.ratio[self.st])
                if age > 2.0 and self.xem < 0.12 and self.u > 0.85: self.adapt(self.st, -math.log(rr))
            self.steps.append('%.2f' % self.tau_ph); self.steps = self.steps[-3:]
            self.st = sw; self.T = P['T']; self.newstep(fp); sw = 1 - self.st; T = self.T
        st = self.st; trem = max((1 - self.u) * T, 0.0)
        sgn = 1.0 if st == 0 else -1.0  # stance is left -> +1 ; swing lands at -sgn side
        # --- capture point
        zc = com[2]; om = math.sqrt(G / zc)
        a = fp[st]; a0 = array([a[0], a[1], 0.0])
        L = o['L'] - np.cross(a0, o['P'])
        xi = array([com[0] - a[0] + L[1] / (m * zc) / om, com[1] - a[1] - L[0] / (m * zc) / om])
        xih = H.T @ xi
        TT = P['T']; e = math.exp(om * TT)
        th = self.rate * TT; ct, stt = math.cos(th), math.sin(th)
        A = array([[e - ct, stt], [-stt, e - ct]])
        b = np.linalg.solve(A, array([vd * TT, 0.0]))     # capture point relative to CoP right after touchdown
        by = P['W'] / (e + 1)
        pn = array([P['pnx'] + wk * P['wx'], 0.0])
        # reference inside this step
        ph = math.exp(om * min(self.u * P['T'], P['T']))
        if self.blat is None: self.blat = array([b[0], b[1] - sgn * by])
        xref = pn + self.blat * ph
        xe = xih - xref; out = abs(xe[1])
        self.xem = max(self.xem * (1 - DT / 0.8), out)
        if age > 1.0:
            Tw = P['T'] * clip(1.0 - 2.5 * (out - 0.05), P['Tmin'] if sgn * xe[1] < 0 else 0.8, 1.0)
            if self.u < 0.75 and Tw < self.T: self.T = max(Tw, self.T - 1.0 * DT)
        T = self.T; trem = max((1 - self.u) * T, 0.0)
        cop = pn + P['kcop'] * (xih - xref)
        cop = array([clip(cop[0], P['cx0'], P['cx1']), clip(cop[1], -0.045, 0.045)])
        # --- foothold
        xT = cop + (xih - cop) * math.exp(om * trem)
        ft = xT - array([b[0], b[1] + sgn * by]) - pn
        Rs = o['fR'][st]; yst = math.atan2(Rs[1, 0], Rs[0, 0])
        ti = sgn * wrap(self.psi + self.rate * (trem + 0.5 * TT) - yst); toein = P['ti'] * min(ti, 0.4) if ti > 0 else 0.08 * min(-ti, 0.4)
        toein += 0.12 * clip(self.xem - 0.08, 0, 0.2)
        sep = P['sep'] + toein
        self.bnext = array([b[0], b[1] + sgn * by])
        ft[1] = -sgn * clip(-sgn * ft[1], sep, 0.61)
        comh = H.T @ (com[:2] - a[:2])
        hipT = (H.T @ (pos[:2] - com[:2])) + comh * math.cosh(om * trem) + (xih - comh) * math.sinh(om * trem) - cop * (math.cosh(om * trem) - 1)
        ft[0] = clip(ft[0], hipT[0] - P['reach'], hipT[0] + min(P['rf'], math.sqrt(max(0.765**2 - (max(pos[2], 0.8) - 0.12)**2, 0.02))))
        tgt = a[:2] + H @ ft
        # --- swing reference
        if self.ftf is None: self.ftf = tgt.copy()
        if trem > 0.03: self.ftf += 0.12 * (tgt - self.ftf)
        u = min(self.u, 1.0); iu = int(u * 1000); z0 = self.pz0 - 0.06; pi = math.pi
        D = self.ftf - self.p0[:2]; kz = P['lift']
        # sideways part of the swing: come in early, go out late, so that the foot passes close to the stance leg (less yaw torque)
        Dh = H.T @ D; dout = -sgn * Dh[1]
        if trem > 0.4 * T: self.kap += 0.12 * (clip(dout / 0.2, -1, 1) - self.kap)
        fr = 1 - P['lw'] * abs(self.kap)
        uy = u / fr if self.kap < 0 else (u - (1 - fr)) / fr
        iy = int(clip(uy, 0, 1) * 1000); on = 1.0 if 0 < uy < 1 else 0.0
        ex = H[:, 0] * Dh[0]; ey_ = H[:, 1] * Dh[1]
        self.sp[:2] = self.p0[:2] + ex * self.tx[0][iu] + ey_ * self.tx[0][iy]
        self.sv[:2] = ex * self.tx[1][iu] / T + ey_ * on * self.tx[1][iy] / (fr * T)
        self.sa[:2] = ex * self.tx[2][iu] / T**2 + ey_ * on * self.tx[2][iy] / (fr * T)**2
        y0 = -sgn * (H.T @ (self.p0[:2] - a[:2]))[1]; y1 = -sgn * (H.T @ (self.ftf - a[:2]))[1]
        sm = 0.45 - 0.45 * self.kap; bump = max(0.0, P['clr'] + toein - ((1 - sm) * y0 + sm * y1)); self.bmp += 0.1 * (bump - self.bmp)
        nn = H @ array([0.0, -sgn * self.bmp])
        self.sp[:2] += nn * math.sin(pi * u)**2; self.sv[:2] += nn * pi * math.sin(2 * pi * u) / T; self.sa[:2] += nn * 2 * pi * pi * math.cos(2 * pi * u) / T**2
        zf = 0.06 + kz * self.tz[0][iu] + z0 * (1 - u)**3
        zd = (kz * self.tz[1][iu] - 3 * z0 * (1 - u)**2) / T
        zdd = (kz * self.tz[2][iu] + 6 * z0 * (1 - u)) / T**2
        if u >= 1: self.sv[:2] = 0; self.sa[:2] = 0; zf = 0.06 - 0.35 * (self.u - 1) * T; zd = -0.35; zdd = 0.0
        # toe-down pitch bump, peak at u=.33 : 6.75*u*(1-u)^2 smooth start by u^2
        u7 = u / 0.75; tpdd = 0.0
        if u7 < 1:
            tp = P['toe'] * math.sin(pi * u7)**2; tpd = P['toe'] * pi * math.sin(2 * pi * u7) / (0.75 * T); tpdd = 2 * P['toe'] * pi * pi * math.cos(2 * pi * u7) / (0.75 * T)**2
        else: tp = tpd = 0.0
        fv = o['fv'][sw]; fR = o['fR'][sw]
        yawf = self.psi + self.rate * (trem + 0.5 * TT)
        yawf = y + clip(wrap(yawf - y), -P['hyl'], P['hyl'])
        cf, sf = math.cos(yawf), math.sin(yawf); cp_, sp_ = math.cos(tp), math.sin(tp)
        Rd = array([[cf * cp_, -sf, cf * sp_], [sf * cp_, cf, sf * sp_], [-sp_, 0, cp_]])
        pd = array([self.sp[0], self.sp[1], zf]); vdv = array([self.sv[0], self.sv[1], zd]); ad = array([self.sa[0], self.sa[1], zdd])
        asw = zeros(6)
        asw[:3] = ad + np.clip(P['kps'] * (pd - fp[sw]) + P['kds'] * (vdv - fv[:3]), -P['fbx'], P['fbx'])
        er = roterr(Rd, fR)
        er[2] = clip(er[2], -0.3, 0.3)
        asw[3:] = np.clip(P['kpr'] * er + P['kdr'] * (array([-sf * tpd, cf * tpd, 0.0]) - fv[3:]) + array([-sf * tpdd, cf * tpdd, 0.0]), -400, 400)
        # --- trunk
        Rt = Rrpy(0.0, P['pitch'] + wk * P['wp'], self.psi)
        eo = roterr(Rt, R)
        ao = P['kpo'] * eo + P['kdo'] * (array([0, 0, self.rate]) - ww)
        ao[2] = P['kpy'] * eo[2] + P['kdy'] * (self.rate - ww[2])
        hd = o['hip'][st] - fp[st]
        d2 = hd[0]**2 + hd[1]**2
        ztop = math.sqrt(max(0.785**2 - d2, 0.3)) + 0.12
        zt = min(P['zp'] + wk * P['wz'], ztop)
        az = clip(P['kpz'] * (zt - pos[2]) - P['kdz'] * v[2], -7, 10)
        # --- solve : unknown vdot(18), wrench at sole under stance ankle (6)
        M, h = o['M'], o['h']
        Jst = o['fJ'][st]; Jsw = o['fJ'][sw]
        Jc = Jst.copy()  # wrench about ground point under ankle : ankle wrench; transform
        zr = fp[st, 2]
        pc = H @ cop
        ast = -10.0 * o['fv'][st]
        AA = zeros((25, 24)); bb = zeros(25)
        AA[:6, :18] = M[:6] / 100
        # force F at ground point g=(ax,ay,0), moment N: generalized = J_lin(g)^T F + J_ang^T N ; J_lin(g)= J_lin(ankle) - [rg]x Jang, rg=(0,0,-zr)
        Jg = Jst.copy()
        Jg[0] = Jst[0] - zr * Jst[4]; Jg[1] = Jst[1] + zr * Jst[3]
        AA[:6, 18:] = -Jg.T[:6] / 100 * 100; bb[:6] = -h[:6] / 100   # wrench unit: 100 N
        AA[6:12, :18] = Jst; bb[6:12] = ast - o['fa'][st]
        AA[12:18, :18] = Jsw * 0.3; bb[12:18] = (asw - o['fa'][sw]) * 0.3
        AA[18, 2] = 1; bb[18] = az
        AA[19, 3] = AA[20, 4] = AA[21, 5] = 1; bb[19:22] = ao
        AA[22, 21] = 1; AA[22, 20] = -pc[1]
        AA[23, 22] = 1; AA[23, 20] = pc[0]
        x = self.solve(AA[:24], bb[:24])
        fz = max(x[20], 0.5); 
        ux = clip((cop[0] + 0.08) / 0.23, 0, 1); uy = clip((cop[1] + 0.055) / 0.11, 0, 1)
        rad = 0.0
        for wx_, X in ((ux, 0.15), (1 - ux, -0.08)):
            for wy_, Y in ((uy, 0.055), (1 - uy, -0.055)): rad += wx_ * wy_ * math.hypot(X - cop[0], Y - cop[1])
        mz = min(P['mz'], P['mu'] * rad); lim = mz * fz
        if abs(x[23]) > lim:
            AA[21] = 0; AA[21, 23] = 1; AA[21, 20] = -math.copysign(mz, x[23]); bb[21] = 0
            x = self.solve(AA[:24], bb[:24])
        qdd = x[:18]; f = x[18:] * 100
        tau = M[6:] @ qdd + h[6:] - Jg[:, 6:].T @ f
        self.afc = f[:2] / m
        if self.tau_ph > 0.05 and trem > 0.02:
            vzc = o['P'][2] / m
            if self.vz0 is None: self.vz0 = (vzc, self.tau_ph)
            self.rec[0] += f[2] / m - G; self.rec[2] += 1
            self.rec[1] = (vzc - self.vz0[0]) / max(self.tau_ph - self.vz0[1], DT) * self.rec[2]
        tau[6 * st + 3] *= self.ks[st]
        self.cm = np.maximum(self.cm, np.abs(tau / GEAR))
        cmd = np.clip(tau / GEAR, -1, 1)
        if not np.all(np.isfinite(cmd)): cmd = zeros(12)
        if self.tick % 50 < 2:
            self.note = ' '.join(['%s%d ph%.2f' % ('LR'[st], self.fmt, self.tau_ph), 'v%.2f/%.2f vi%.2f' % (self.vlp, self.vref, self.vi), 'be%.2f r%.2f' % (be, self.rate),
                'xe%.2f,%.2f' % tuple(xih - xref), 'cop%.2f,%.2f' % tuple(cop), 'ft%.2f,%.2f' % tuple(ft), 'eo%.2f,%.2f,%.2f' % tuple(eo), 'z%.3f' % (pos[2] - zt),
                'rat%.2f,%.2f k%.2f,%.2f dm%.1f ff%.3f,%.3f' % (*self.ratio, *self.ks, self.dm, *self.ftm), 'b%.2f,%.2f' % tuple(self.bias), 'sw%.2f,%.2f,%.2f' % tuple(pd - fp[sw]), 'stz%.3f' % fp[st, 2], 'cm' + ','.join('%d' % (10 * c) for c in self.cm),
                'mz%.2f' % (f[5] / max(f[2], 1)), 'st' + ','.join(self.steps), 'yw%.2f' % self.yw, 'sv%.2f' % self.svm, 'sh%d' % (10 * self.npush + self.shoved), 'N%d' % self.nfall])
            if self.tick % 50 == 1 or 1: self.cmz = True
        elif getattr(self, 'cmz', False): self.cm[:] = 0; self.cmz = False
        return cmd.tolist()

    def solve(self, A, b):
        try:
            AtA = A.T @ A
            AtA.flat[::25] += 1e-7
            return np.linalg.solve(AtA, A.T @ b)
        except Exception:
            return np.linalg.lstsq(A, b, rcond=None)[0]
