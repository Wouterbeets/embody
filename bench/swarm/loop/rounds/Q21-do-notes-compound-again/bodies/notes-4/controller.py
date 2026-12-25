import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
_lib = None
def lib():
    global _lib
    if _lib is None:
        src = os.path.join(HERE, 'wbc.c')
        d = HERE if os.access(HERE, os.W_OK) else tempfile.mkdtemp()
        so = os.path.join(d, 'wbc_%d.so' % os.getpid())
        subprocess.check_call(['cc', '-O2', '-w', '-shared', '-fPIC', '-o', so, src, '-lm'])
        _lib = ctypes.CDLL(so)
        try: os.remove(so)
        except OSError: pass
    return _lib
LIM = np.array([90, 140, 180, 180, 110, 80] * 2, float)
D2R = math.pi / 180
JN = [s + n for s in ('l_', 'r_') for n in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
def rpy2R(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr], [sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr], [-sp, cp*sr, cp*cr]])
def rerr(R, Rd):
    E = Rd @ R.T
    return np.array([E[2, 1]-E[1, 2], E[0, 2]-E[2, 0], E[1, 0]-E[0, 1]]) * 0.5
def parse(s):
    if 'base' in s:
        b, j, f = s['base'], s['joints'], s['feet']
        return (s['seq'], b['pos'], b['vel'], b['rpy'], b['gyro'], j['pos'], j['vel'], (f['L'], f['R']), s['nav']['goal'], s['state'])
    if 'imu' in s:
        i, o, j, f = s['imu'], s['odom'], s['joints'], s['feet']
        return (s['seq'], (o['x_m'], o['y_m'], o['z_m']), o['v_mps'], (i['roll_deg']*D2R, i['pitch_deg']*D2R, i['yaw_deg']*D2R),
                [g*D2R for g in i['gyro_dps']], [j[n]['pos_deg']*D2R for n in JN], [j[n]['vel_dps']*D2R for n in JN],
                (f['left'], f['right']), s['nav']['waypoint'], s['state'])
    return (s['t'], (s['x'], s['y'], s['z']), (s['vx'], s['vy'], s['vz']), (s['roll'], s['pitch'], s['yaw']), (s['wx'], s['wy'], s['wz']),
            s['q'], s['dq'], s['contact'], s['goal'], s.get('status', 'ok'))

def _mkprof(xc=0.57, r=0.16, m=0.09):
    # smooth start-stop motion; acceleration up to xc, stronger deceleration after
    n = 1000; a = np.zeros(n+1)
    for i in range(n+1):
        x = i/n
        y = x if x <= xc else 1-x
        v = min(1.0, y/r, abs(xc-x)/m); v = 0.5-0.5*math.cos(math.pi*v)
        a[i] = v if x <= xc else -v
    a[a < 0] *= a[a > 0].sum()/-a[a < 0].sum()
    v = np.cumsum(a)/n; p = np.cumsum(v)/n; c = p[-1]
    return p/c, v/c, a/c
_P = _mkprof()
def prof(x):
    i = int(x*1000)
    return _P[0][i], _P[1][i], _P[2][i]

class Controller:
    # tuning
    VMAX = 1.75; T = 0.335; ZP = 0.78; W = 0.20; APEX = 0.075; ACC = 1.2
    RMAX = 0.43; P0 = 0.035; PITCH0 = 0.0; MU = 0.7; AZ = 0.0; PROF = 0; SWMIN = 0.16; TRUNK = 5.0; RAMP = 0; VARS = [{}]
    YM = 0.13; WZ = 0.85; WV = 1.2
    PAR = [31.0, 0.0, 0.2, 1.0, 0.9, 0.35]
    def __init__(self):
        self.L = lib(); self.note = ''
        self.o = np.zeros(46); self.i = np.zeros(48); self.qi = np.zeros(40); self.qo = np.zeros(36)
        dp = ctypes.POINTER(ctypes.c_double); g = lambda a: a.ctypes.data_as(dp)
        self.pi, self.po, self.pqi, self.pqo = g(self.i), g(self.o), g(self.qi), g(self.qo)
        self.i[42:48] = self.PAR
        self.up = False; self.wk = 0.0; self.log = []; self.n = 0; self.cmd = [0.0]*12
        self.boost = np.ones(12); self.off = [0.0, 0.0]; self.pr = None; self.dh = []; self.jumps = 0; self.age = 0.0; self.D = [0.0, 0.0]; self.tilt = [0.0, 0.0]; self.seen = [0, 0]; self.win = None; self.kf = 0.0
    def start(self, rpy, z):
        self.k = getattr(self, 'k', -1)+1
        for a, b in self.VARS[self.k % len(self.VARS)].items(): setattr(self, a, b)
        if self.RAMP: self.VMAX = 1.6
        self.up = True; self.age = 0.0; self.t = 0.0; self.st = 0; self.new = True
        self.seen = [0, 0]; self.psi = rpy[2]; self.v = 0.0; self.z0 = z; self.rate = 0.0; self.steps = 0; self.trb = 0.0; self.tx = 0.0
    def act(self, s):
        tk, pos, vel, rpy, gy, q, dq, con, goal, stt = parse(s)
        self.n += 1
        if str(stt).lower() != 'ok':
            self.up = False; self.note = 'down'; self.log = []
            return [0.0]*12
        rpy = self.imu(rpy, gy)
        if not self.up: self.start(rpy, pos[2])
        try:
            u = self.ctl(pos, vel, rpy, gy, q, dq, con, goal)
            if not all(map(math.isfinite, u)): raise ValueError('nan')
            self.cmd = u
        except Exception as e:
            self.note = 'ERR ' + repr(e)
        return self.cmd
    def imu(self, rpy, gy):
        dt = 0.002; r, p = rpy[0]-self.off[0], rpy[1]-self.off[1]
        if self.pr is None or not self.up: self.pr = [r, p]; self.dh = []
        cr, sr, tp = math.cos(self.pr[0]), math.sin(self.pr[0]), math.tan(max(-1.2, min(1.2, self.pr[1])))
        self.pr[0] += dt*(gy[0]+tp*(sr*gy[1]+cr*gy[2])); self.pr[1] += dt*(cr*gy[1]-sr*gy[2])
        d = (r-self.pr[0], p-self.pr[1]); self.dh.append(d)
        if len(self.dh) > 10: self.dh.pop(0)
        if len(self.dh) == 10 and self.age > 0.3:
            a = sum(x[0] for x in self.dh[2:])/8; b = sum(x[1] for x in self.dh[2:])/8
            la = max(abs(x[0]-a) for x in self.dh[2:]); lb = max(abs(x[1]-b) for x in self.dh[2:])
            if max(abs(a), abs(b)) > 0.02 and max(la, lb) < 0.025:
                self.off[0] += a; self.off[1] += b; self.dh = []; self.jumps += 1
                r -= a; p -= b; d = (r-self.pr[0], p-self.pr[1])
        self.pr[0] += 0.02*d[0]; self.pr[1] += 0.02*d[1]
        # the filtered tilt is smoother than the raw reading
        return (self.pr[0], self.pr[1], rpy[2])
    def adapt(self, st):
        # the vertical push that is missing: on both legs it is extra weight, on one leg a weak knee
        self.seen[st] += 1
        if min(self.seen) < 1 or not all(abs(d) < 14 for d in self.D): return
        com = min(self.D); m = self.o[9]
        if abs(com) > 0.25: self.i[42] = min(56.0, max(self.PAR[0], self.i[42]+0.35*com*m/10.5))
        g = 1-m*(self.D[st]-max(com, -0.3))/max(200.0, -self.kf)
        if abs(1-g) > 0.08:
            j = 3+6*st; b = self.boost[j]; g = max(0.4, min(1.5, g))
            self.boost[j] = min(2.4, max(1.0, b+0.7*(b/g-b)))
    def est(self, st, t, T, vel, tau, q, F, c, s_):
        dt = 0.002
        if 0.3*T < t < 0.75*T:
            zx, zy = F[11], F[14]
            if self.age > 1.0 and abs(zx) < 0.12 and abs(zy) < 0.12:
                self.off[0] += -(-s_*zx+c*zy)*dt/1.0; self.off[1] += (c*zx+s_*zy)*dt/1.0
            self.tilt[0] += (-(-s_*zx+c*zy)-self.tilt[0])*dt/0.5; self.tilt[1] += ((c*zx+s_*zy)-self.tilt[1])*dt/0.5
        W = self.win
        if t < 0.04: self.win = [st, vel[2], 1, 0.0, 0.0, 0.0]; return
        if W is None or W[0] != st: return
        if t < 0.05: W[1] += vel[2]; W[2] += 1; return
        if t < 0.85*T:
            kn = q[3+6*st]; W[3] += self.qo[14]*dt; W[4] += tau[3+6*st]/(0.4*math.sin(max(0.25, kn)/2))*dt; W[5] += dt; self.vzs = 0.8*getattr(self, 'vzs', vel[2])+0.2*vel[2]; return
        if W[5] > 0.1 and self.age > 1.0:
            self.D[st] = (W[3]-(self.vzs-W[1]/W[2]))/W[5]; self.kf = W[4]/W[5]
            self.adapt(st)
        self.win = None
    def ctl(self, pos, vel, rpy, gy, q, dq, con, goal):
        dt = 0.002; I = self.i; o = self.o
        R = rpy2R(*rpy); I[0:3] = pos; I[3:6] = vel; I[6:15] = R.ravel(); I[15:18] = R @ np.array(gy); I[18:30] = q; I[30:42] = dq
        self.L.fk(self.pi, self.po)
        self.age += dt; self.t += dt
        if self.RAMP and self.age > 2: self.VMAX += 0.08*dt
        f = [o[10:28], o[28:46]]
        weak = max(self.boost) > 1.35
        self.wk += max(-0.5*dt, min(0.5*dt, (1.0 if weak else 0.0)-self.wk))
        self.zp = self.ZP+(self.WZ-self.ZP)*self.wk; vmax = self.VMAX+(self.WV-self.VMAX)*self.wk
        st = self.st; T = self.T-0.025*self.wk-0.06*self.trb
        # support switch
        adv = math.cos(self.psi)*(f[1-st][0]-f[st][0])+math.sin(self.psi)*(f[1-st][1]-f[st][1])
        if not self.new and con[1-st] and self.t > 0.55*T and f[1-st][2] < 0.03 and f[1-st][5] < 0.3 and (adv > self.tx-0.2 or self.t > 1.15*T):
            st = self.st = 1-st; self.t = dt; self.new = True; self.steps += 1
        F, G = f[st], f[1-st]
        if self.new:
            self.bulge = None; self.new = False; self.sp = G[0:3]-F[0:3]; self.sp[2] = G[2]; self.sv = np.zeros(3); self.sa = np.zeros(3)
            self.fyaw = math.atan2(G[12], G[9])
        t = self.t; sg = 1 if st == 0 else -1   # stance side sign; swing goes to -sg
        # navigation
        gx, gy_ = goal[0]-pos[0], goal[1]-pos[1]; dist = math.hypot(gx, gy_)
        e = wrap(math.atan2(gy_, gx)-self.psi)
        ramp = min(1.0, self.age/1.5)
        rm = min(0.6, self.RMAX*1.7/max(0.3, self.v))*ramp
        want = max(-rm, min(rm, 1.6*e))
        self.rate += max(-1.0*dt, min(1.0*dt, want-self.rate))
        self.psi = wrap(self.psi + self.rate*dt)
        self.psi = wrap(rpy[2]+max(-0.25, min(0.25, wrap(self.psi-rpy[2]))))
        vt = vmax*max(0.33, 1-0.8*max(0, abs(e)-0.1))
        self.v += max(-1.5*dt, min(self.ACC*dt, vt-self.v))
        v = self.v*(1-0.35*self.trb) if self.age > 0.1 else 0.0
        # capture point relative to the stance sole
        com = o[0:3]; p = F[0:3]; m = o[9]; rel = com-p; hh = max(0.5, rel[2])
        Lx = o[6] + m*(rel[1]*o[5]-rel[2]*o[4]); Ly = o[7] + m*(rel[2]*o[3]-rel[0]*o[5])
        w = math.sqrt(9.81/hh)
        xi = np.array([rel[0]+Ly/(m*hh)/w, rel[1]-Lx/(m*hh)/w])
        trem = max(T-t, 0.0)
        psi2 = self.psi+self.rate*trem
        c, s_ = math.cos(psi2), math.sin(psi2)
        ex, ey = np.array([c, s_]), np.array([-s_, c])
        E = math.exp(w*T)
        lat = self.rate*v/(w*w)
        bx = v*T/(E-1); by = -self.W/(E+1)*(-sg) + lat     # next stance is on side -sg: xi sits inwards
        # after the switch stance foot at y=-sg*W/2..., capture point offset from new foot towards the middle = +sg*W/(E+1)
        by = sg*self.W/(E+1) + lat
        # desired end of step capture point relative to present foot
        dx = v*T+bx + self.P0; dy = -sg*self.W + by + self.rate*v*T*0.0
        cf, sf = F[9], F[12]; nf = math.hypot(cf, sf); cf /= nf; sf /= nf
        tr = max(trem, 0.10); k = math.exp(w*tr)
        dxi = ex*dx+ey*dy
        cp = (dxi-xi*k)/(1-k)
        cx = cf*cp[0]+sf*cp[1]; cy = -sf*cp[0]+cf*cp[1]
        early = t < 0.5*T   # the swing leg needs all the twisting friction then: keep the pressure centred
        cx = max(-0.015, min(0.03 if early else 0.085, cx)); m_ = 0.018 if early else 0.025; cy = max(-m_, min(m_, cy))
        cw = np.array([cf*cx-sf*cy, sf*cx+cf*cy])
        xe = cw+(xi-cw)*math.exp(w*trem)
        tx = ex @ xe-bx-self.P0; ty = ey @ xe-by
        tx = max(-0.45, min(0.80, tx)); ty = -sg*max(self.SWMIN, min(0.50, -sg*ty))
        self.tx = tx
        tgt = ex*tx+ey*ty
        x = max(0.0, min(1.0, max((abs(ty)-0.40)/0.10, (tx-0.61)/0.08))) if self.age > 1.0 else 0.0
        self.trb += (x-self.trb)*(dt/0.03 if x > self.trb else dt/0.4)
        # swing reference
        def mj(i, target, tau, vt=0.0):
            tau = max(tau, 0.03)
            j = 60*(target-self.sp[i])/tau**3-(36*self.sv[i]+24*vt)/tau**2-9*self.sa[i]/tau
            self.sa[i] += j*dt; self.sv[i] += self.sa[i]*dt; self.sp[i] += self.sv[i]*dt
        if self.PROF:
            if t <= dt*1.5: self.s0 = self.sp[:2].copy(); self.tf = tgt.copy()
            self.tf += (tgt-self.tf)*(dt/0.025)
            ss, ds, dds = prof(min(1.0, t/(0.98*T)))
            d = self.tf-self.s0; k = 1/(0.98*T)
            self.sp[:2] = self.s0+d*ss; self.sv[:2] = d*ds*k; self.sa[:2] = d*dds*k*k
        else:
            th = 0.98*T-t
            if th > 0.03: mj(0, tgt[0], th); mj(1, tgt[1], th)
            else:
                self.sa[:2] = 0; self.sv[:2] *= 0.8
        ta = 0.45*T
        if t < ta-0.03: mj(2, self.APEX, ta-t)
        elif T-t > 0.03: mj(2, 0.0, T-t, -0.15)
        else: self.sa[2] = 0; self.sv[2] = -0.3; self.sp[2] = max(self.sp[2]-0.3*dt, -0.06)
        if self.bulge is None:
            self.bulge = max(0.0, min(0.09, 0.215-0.5*(abs(ey @ self.sp[:2])+abs(ty))))
        sv, sa = self.sv.copy(), self.sa.copy()
        spw = self.sp+np.array([p[0], p[1], 0.0])
        if t < 0.9*T and self.bulge > 0:
            om = math.pi/(0.9*T); B = -sg*self.bulge
            y0 = B*math.sin(om*t)**2; y1 = B*om*math.sin(2*om*t); y2 = 2*B*om*om*math.cos(2*om*t)
            spw[:2] += ey*y0; sv[:2] += ey*y1; sa[:2] += ey*y2
        Qi = self.qi
        Qi[0] = st
        a = np.zeros(6); a[0:3] = -30*F[3:6]; a[3:6] = -30*F[6:9]
        RF = F[9:18].reshape(3, 3); a[3:6] += 100*rerr(RF, rpy2R(0, 0, math.atan2(sf, cf)))
        Qi[1:7] = a
        a[0:3] = sa+700*(spw-G[0:3])+45*(sv-G[3:6])
        yt = psi2+self.rate*T*0.5
        yt = rpy[2]+max(-0.3, min(0.3, wrap(yt-rpy[2])))
        self.fyaw += max(-4*dt, min(4*dt, wrap(yt-self.fyaw)))
        a[3:6] = 500*rerr(G[9:18].reshape(3, 3), rpy2R(0, 0, self.fyaw))-40*G[6:9]
        Qi[7:13] = a
        er = rerr(R, rpy2R(0, self.PITCH0, self.psi)); ww = I[15:18]
        Qi[13:16] = [250*er[0]-30*ww[0], 250*er[1]-30*ww[1], 60*er[2]-15*(ww[2]-self.rate)]
        zr = self.zp+(self.z0-self.zp)*max(0.0, 1-self.age/0.8)
        # keep the stance knee from locking: lower the pelvis when the foot trails far behind
        side = 0.105 if st == 0 else -0.105
        hx = pos[0]-side*math.sin(rpy[2])-p[0]; hy = pos[1]+side*math.cos(rpy[2])-p[1]
        d2 = hx*hx+hy*hy; zl = math.sqrt(max(0.3, 0.785**2-d2)); vz = 0.0
        if False:
            zr = max(0.68, zl+0.12); vz = max(-0.6, min(0.0, -(hx*vel[0]+hy*vel[1])/zl))
        ph = 2*math.pi/T; A = self.AZ*min(1.0, v/1.5) if t < T else 0.0
        zr -= A/ph**2*math.sin(ph*t)
        Qi[16] = 150*(zr-pos[2])+22*(vz-A/ph*math.cos(ph*t)-vel[2])+A*math.sin(ph*t)
        Qi[17] = cx; Qi[18] = cy; Qi[19] = self.MU; Qi[20] = self.YM
        Qi[22:28] = [1e3, 1.0, 0.03, self.TRUNK, 100.0, 0.01]
        Qi[28:40] = LIM/self.boost
        rc = self.L.qp(self.pqi, self.pqo)
        tau = self.qo[0:12]
        self.est(st, t, T, vel, tau, q, F, c, s_)
        u = np.clip(tau*self.boost/LIM, -1, 1).tolist()
        if self.n % 10 == 0:
            self.log.append([round(float(x), 3) for x in (self.age, st, t, *(ex@xi, ey@xi), cx, cy, tx, ty, ex@(G[:2]-p[:2]), ey@(G[:2]-p[:2]), G[2], self.sp[2], v, e, self.qo[32], *er, F[2], rc, max(map(abs, u)), int(np.argmax(np.abs(u))), math.hypot(F[3], F[4]), con[st], self.qo[35], self.qo[30], self.qo[31], self.D[0], self.D[1], self.kf, self.off[0], self.off[1], self.tilt[0], self.tilt[1], pos[2]-self.ZP, self.boost[3], self.boost[9], self.i[42])])
            if len(self.log) >= 5: self.note = str(self.log); self.log = []
        return u
