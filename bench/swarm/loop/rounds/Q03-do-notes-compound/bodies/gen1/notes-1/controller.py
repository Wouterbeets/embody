import ctypes, json, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
def build():
    src = os.path.join(HERE, "dyn.c")
    for d in (HERE, tempfile.gettempdir()):
        so = os.path.join(d, "dyn_%d.so" % os.getpid())
        try:
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"], check=True)
            lib = ctypes.CDLL(so)
            try: os.remove(so)
            except OSError: pass
            return lib
        except Exception as e: err = e
    raise err
TL = np.array([90, 140, 180, 180, 110, 80.] * 2)
P = dict(v=1.5, T=0.39, rch=.745, vim=.2, W=0.21, z=0.835, clr=0.07, acc=1.0, yr=0.9, lean=0.05, mz=0.055, mu=0.5, wt=0.5)
LO = np.radians([-25, -28, -75, -5, -45, -25] * 2); HI = np.radians([25, 28, 55, 115, 45, 25] * 2)
def rot(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr], [sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr], [-sp, cp*sr, cp*cr]])
def rv(E):
    return 0.5 * np.array([E[2, 1]-E[1, 2], E[0, 2]-E[2, 0], E[1, 0]-E[0, 1]])
def wrap(a): return (a + math.pi) % (2*math.pi) - math.pi
def ptr(a): return a.ctypes.data_as(ctypes.c_void_p)

class Controller:
    def __init__(self):
        self.lib = build(); self.note = ""
        self.par = np.array([31, 1.2, 1.1, .35, 0, 0, .2, 4.5, .065, .065, .012, 0, 0, -.2, 3, .042, .042, .006, 0, 0, -.2,
                             1.2, .002, .006, .006, .035, 0, -.035, .105, -.06, .035, -.06])
        self.M = np.zeros((18, 18)); self.h = np.zeros(18); self.com = np.zeros(3); self.Jc = np.zeros((3, 18))
        self.fp = np.zeros((2, 3)); self.fR = np.zeros((2, 3, 3)); self.fJ = np.zeros((2, 6, 18)); self.fb = np.zeros((2, 6))
        self.bias = np.zeros(2); self.on = False; self.last = np.zeros(12); self.odd = None; self.nstep = 0
    def read(self, s):
        if 'q' in s: return s
        fw = str(s.get('fw', '')); D = math.pi/180
        o = dict(t=s.get('seq', 0), status=str(s.get('state', s.get('status', 'ok'))).lower())
        if 'base' in s:
            b = s['base']; o['x'], o['y'], o['z'] = b['pos']; o['vx'], o['vy'], o['vz'] = b['vel']
            o['roll'], o['pitch'], o['yaw'] = b['rpy']; o['wx'], o['wy'], o['wz'] = b['gyro']
        else:
            b = s['imu']; o['roll'], o['pitch'], o['yaw'] = (b[k+'_deg']*D for k in ('roll', 'pitch', 'yaw'))
            o['wx'], o['wy'], o['wz'] = (k*D for k in b['gyro_dps'])
            b = s['odom']; o['x'], o['y'], o['z'] = b['x_m'], b['y_m'], b['z_m']; o['vx'], o['vy'], o['vz'] = b['v_mps']
        j = s['joints']
        if 'pos' in j: o['q'], o['dq'] = j['pos'], j['vel']
        else:
            n = [a+'_'+k for a in 'lr' for k in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
            o['q'] = [j[k]['pos_deg']*D for k in n]; o['dq'] = [j[k]['vel_dps']*D for k in n]
        f = s['feet']; o['contact'] = [int(f['L']), int(f['R'])] if 'L' in f else [int(f['left']), int(f['right'])]
        n = s['nav']; o['goal'] = n['goal'] if 'goal' in n else n['waypoint']
        return o
    def start(self, yaw):
        self.on = True; self.st = 1; self.ts = 0.12; self.yd = yaw; self.vc = np.zeros(2); self.I = np.zeros(3); self.Iz = np.zeros(2); self.vl = np.zeros(2); self.vi = 0.
        self.sw = None; self.cop = np.zeros(2); self.T = P['T']; self.zd = None; self.t0 = 0
    def act(self, raw):
        try:
            s = self.read(raw)
            s['q'][0]
        except Exception as e:
            if self.odd is None: self.odd = 1
            self.note = repr(e) + json.dumps(raw)[:1800]
            return np.zeros(12)
        if s['status'] != 'ok':
            self.on = False; self.note = "down"
            return [0.]*12
        dt = 0.002
        if not self.on: self.start(s['yaw'])
        self.t0 += dt
        q = np.array(s['q'], float); dq = np.array(s['dq'], float)
        pos = np.array([s['x'], s['y'], s['z']]); yaw = s['yaw']
        R = rot(s['roll']-self.bias[0], s['pitch']-self.bias[1], yaw)
        v = np.concatenate([[s['vx'], s['vy'], s['vz']], R @ np.array([s['wx'], s['wy'], s['wz']]), dq])
        self.lib.dyn(*[ptr(a) for a in (pos, R, q, v, self.par, self.M, self.h, self.com, self.Jc, self.fp, self.fR, self.fJ, self.fb)])
        M, h, fp, fR, fJ, fb = self.M, self.h, self.fp, self.fR, self.fJ, self.fb
        con = s['contact']; self.ts += dt
        st = self.st; sw = 1 - st
        # imu bias from flat stance foot
        n = fR[st][2, :]  # world z in foot frame ; flat -> (0,0,1)
        if con[st] and self.ts > 0.08 and self.ts < self.T - 0.05:
            nw = fR[st][:, 2]; c, sn = math.cos(yaw), math.sin(yaw)
            ep = c*nw[0]+sn*nw[1]; er = -(-sn*nw[0]+c*nw[1])
            self.bias += 0.01*np.clip([er, ep], -.1, .1)
            self.bias = np.clip(self.bias, -.35, .35)
        if self.sw is None: self.sw = [fp[sw].copy(), np.zeros(3)]
        # touchdown
        if (con[sw] and self.ts > 0.6*self.T and self.sw[1][2] <= 0) or self.ts > self.T + 0.15:
            self.st = sw; st, sw = sw, st; self.ts = 0.; self.T = P['T']
            self.sw = [fp[sw].copy(), np.zeros(3)]; self.nstep += 1; self.cop[:] = 0
        # command
        g = np.array(s['goal'], float) - pos[:2]; dist = math.hypot(*g)
        gy = math.atan2(g[1], g[0]); ey = wrap(gy - self.yd)
        yr = float(np.clip(3*ey, -P['yr'], P['yr'])); 
        if abs(wrap(self.yd-yaw)) < 0.35: self.yd = wrap(self.yd + yr*dt)
        vmax = P['v'] * max(0.35, math.cos(min(abs(ey), 1.4))) if self.t0 > 0.45 else 0.
        c, sn = math.cos(self.yd), math.sin(self.yd); fx = np.array([c, sn]); fy = np.array([-sn, c])
        dirv = g/max(dist, 1e-3); vt = vmax*(fx*max(0.2, dirv@fx) + fy*np.clip(dirv@fy, -.15, .15))
        dv = vt - self.vc; nn = math.hypot(*dv); self.vc = self.vc + dv*min(1, P['acc']*dt/max(nn, 1e-9))
        # DCM
        cz = max(self.com[2], .6); w = math.sqrt(9.81/cz)
        cv = self.Jc @ v; xi = self.com[:2] + cv[:2]/w; u = fp[st][:2]
        side = 1 if sw == 0 else -1  # next foot is left -> +1
        T0 = P['T']; sp = math.hypot(*self.vc)
        eT = math.exp(w*T0)
        self.vl += dt/.4*(cv[:2]-self.vl)
        self.vi = min(max(self.vi + dt*.5*(self.vc-self.vl)@fx, 0.), P['vim']) if self.t0 > 1 else 0.
        vs_ = self.vc + fx*self.vi*min(1., sp); sp = math.hypot(*vs_)
        L = vs_*T0; b = L/(eT-1) - fy*side*P['W']/(1+eT)
        nom = L + fy*side*P['W']
        # timing: choose the end of the step
        tmin = max(self.ts+0.03, 0.22); cand = np.linspace(tmin, max(T0, tmin), 8)
        tau = np.maximum(cand - self.ts, 0.0); e = np.exp(w*tau)[:, None]
        d = self.cop
        un = d*(1-e) + e*(xi-u) - b
        lat = un@fy*side; lon = un@fx
        viol = np.maximum(0, np.maximum(.13-lat, lat-.42)) + np.maximum(0, abs(lon)-.68)
        cost = 40*viol**2 + ((un-nom)**2).sum(1) + 3*(cand-T0)**2
        k = int(np.argmin(cost)); 
        if self.T - self.ts > 0.05 and self.t0 > 0.3: self.T += 0.1*(cand[k]-self.T)
        rem = max(self.T - self.ts, 0.0); ee = math.exp(w*rem)
        # cop
        want = (ee*(xi-u) - (nom+b)) / max(ee-1, .15)
        fc, fs = fR[st][0, 0], fR[st][1, 0]; nf = math.hypot(fc, fs); fc /= nf; fs /= nf
        wx = np.clip(want[0]*fc+want[1]*fs, -.085, .085); wy = np.clip(-want[0]*fs+want[1]*fc, -.035, .035)
        self.cop = self.cop + 0.1*(np.array([wx*fc-wy*fs, wx*fs+wy*fc])-self.cop); d = self.cop
        un = d*(1-ee) + ee*(xi-u) - b
        lat = float(np.clip(un@fy*side, .13, .45)); lon = float(np.clip(un@fx, -.6, .72))
        tgt = u + fx*lon + fy*side*lat
        # swing foot
        ps, vs = self.sw; trem = max(rem, .05)
        a = np.zeros(3)
        if rem > 0.03: a[:2] = 6*(tgt-ps[:2])/trem**2 - 4*vs[:2]/trem
        else: a[:2] = -vs[:2]*20
        an = math.hypot(a[0], a[1]); al = min(20+500*self.ts, 80.) ; a[:2] *= min(1, al/max(an, 1e-6))
        ph = self.ts/self.T
        if ph < .45:
            tr = max(.45*self.T-self.ts, .03); a[2] = 6*(P['clr']-ps[2])/tr**2-4*vs[2]/tr
        elif rem > .03:
            a[2] = 6*(-.008-ps[2])/trem**2-(4*vs[2]+2*(-.25))/trem
        else: a[2] = 30*(-.35-vs[2])
        a[2] = np.clip(a[2], -80, 80)
        vs = vs + a*dt; ps = ps + vs*dt; self.sw = [ps, vs]
        # accelerations
        Kp, Kd = 700., 45.
        fvs = fJ[sw] @ v
        asw = a + Kp*(ps-fp[sw]) + Kd*(vs-fvs[:3])
        Rd = rot(0, 0, self.yd + yr*0.1)
        alsw = 600*rv(Rd @ fR[sw].T) - 40*fvs[3:]
        # height limited by the reach of the stance leg
        hip = pos + R @ np.array([0, .105*(1 if st == 0 else -1), -.06])
        ank = fp[st] - .035*fR[st][:, 0]; dh = math.hypot(hip[0]-ank[0], hip[1]-ank[1])
        zl = .12 + math.sqrt(max(.785**2-dh*dh, .3))
        zt = min(P['z'], zl, .12 + math.sqrt(P['rch']**2-(sp*T0/2+.06)**2))
        if self.zd is None: self.zd = pos[2]
        self.zd += np.clip(zt-self.zd, -.5*dt, .3*dt)
        ez = self.zd-pos[2]
        Rb = rot(0, P['lean']*min(1, sp), self.yd); er = rv(Rb @ R.T)
        self.I = np.clip(self.I + dt*np.array([ez*300, *(er[:2]*300)]), -np.array([4, 25, 25]), np.array([6, 25, 25]))
        self.Iz[st] = np.clip(self.Iz[st] + dt*ez*300, -3, 7)
        self.I[0] = self.Iz[st]
        az = 150*ez - 22*v[2] + self.Iz[st]; az = min(max(az, -7.), 9.)
        ab = np.array([220, 220, 200.])*er + np.array([26, 26, 26.])*(np.array([0, 0, yr])-v[3:6]); ab[:2] += self.I[1:]
        ab = np.clip(ab, -130, 130)
        self.qk = q
        tau = self.solve(v, st, sw, d, az, ab, np.concatenate([asw, alsw]))
        tau = tau + 1.8*dq
        tau += 150*np.maximum(LO+.06-q, 0) - 150*np.maximum(q-HI+.06, 0)
        u_ = np.clip(tau/TL, -1, 1)
        if s['t'] % 5 == 0:
            fv = fJ[st] @ v; i0 = 6*st
            self.hist = (getattr(self, 'hist', []) + ['%d %.2f %d%d z%.2f r%.2f p%.2f y%.2f|fv %.1f %.1f %.1f w %.1f %.1f %.1f tilt %.2f %.2f h%.2f|f %d %d %d mz%d|kn %.2f %.2f|u %s|sw %.2f %.2f %.2f v%.1f e %.2f %.2f %.2f' % (st, self.ts, con[0], con[1], pos[2], s['roll'], s['pitch'], yaw, *fv, fR[st][0, 2], fR[st][1, 2], fp[st][2], *self.f[:3], self.f[5], q[i0+3], q[9-i0], ' '.join('%.1f' % k for k in u_[i0:i0+6]), *(ps-fp[st]), vs[2], *(ps-fp[sw]))])[-10:]
        if s['t'] % 10 == 0:
            r3 = lambda x: [round(float(i), 3) for i in x]
            self.note = [st, round(self.ts, 3), round(self.T, 3), r3(self.vc), r3(cv[:2]), r3(self.bias), r3(self.I), r3(d), round(self.zd, 3), r3([lon, lat]), r3(u_), r3(er), r3(ps-fp[sw]), r3(self.f), r3(fJ[st, :3] @ v), r3(fR[st][:, 2]), list(self.hist)]
        return [float(i) for i in u_]
    def solve(self, v, st, sw, cop, az, ab, asw):
        M, h, J, Js = self.M, self.h, self.fJ[st], self.fJ[sw]
        A = np.zeros((24, 24)); y = np.zeros(24); S = 100.
        A[:6, :18] = M[:6]/20; A[:6, 18:] = -J[:, :6].T*S/20; y[:6] = -h[:6]/20
        A[6:12, :18] = J; y[6:12] = -self.fb[st] - 15*(J @ v)
        # moment about sole point: mx = py fz, my = -px fz
        A[12, 21] = 20; A[12, 20] = -20*cop[1]; A[13, 22] = 20; A[13, 20] = 20*cop[0]
        A[14, 2] = 1; y[14] = az
        A[15:18, 3:6] = np.eye(3); y[15:18] = ab
        A[18:24, :18] = Js; y[18:24] = asw - self.fb[sw]
        G = np.zeros((12, 24)); wt = (P['wt']/TL)[:, None]
        G[:, :18] = wt*M[6:]; G[:, 18:] = -wt*J.T[6:]*S; gy = -wt[:, 0]*h[6:]
        GG = G.T @ G + 1e-5*np.eye(24); Gy = G.T @ gy
        x = np.linalg.solve(A.T @ A + GG, A.T @ y + Gy)
        rows = []; rhs = []; fixed = set()
        A[:14] *= 6; y[:14] *= 6
        A[17] *= .6; y[17] *= .6
        for i_ in (3, 9):
            if self.qk[i_] < .16:
                a = np.zeros(24); kw = 2. if i_ == 6*st+3 else .6; a[6+i_] = kw; rows.append(a); rhs.append(kw*(400*(.2-self.qk[i_]) - 30*v[6+i_]))
        if rows:
            A2 = np.vstack([A]+rows); y2 = np.concatenate([y, rhs]); x = np.linalg.solve(A2.T @ A2 + GG, A2.T @ y2 + Gy)
        for it in range(3):
            fx, fy, fz, mz = x[18]*S, x[19]*S, x[20]*S, x[23]*S
            tq = J.T[6:] @ (x[18:]*S); tq = M[6:] @ x[:18] + h[6:] - tq + 1.8*v[6:]; new = False
            def add(key, idx, val, r):
                nonlocal new
                if key in fixed: return
                fixed.add(key); a = np.zeros(24)
                for i_, v_ in zip(idx, val): a[i_] = v_
                rows.append(a); rhs.append(r); new = True
            if fz < 80: add('z', [20], [60], 60*80/S); fz = 80.
            if fz > 1000: add('Z', [20], [60], 60*1000/S); fz = 1000.
            ft = math.hypot(fx, fy); mu = P['mu']
            if ft > mu*fz:
                add('t', [18, 19, 20], [60*fx/ft, 60*fy/ft, -60*mu], 0.)
            if abs(mz) > P['mz']*fz: add('m', [23, 20], [60, -60*math.copysign(P['mz'], mz)], 0.)
            for i_ in np.nonzero(abs(tq) > 1.02*TL)[0]:
                if i_ in fixed: continue
                fixed.add(i_); a = np.zeros(24); k = 10/TL[i_]; a[:18] = k*M[6+i_]; a[18:] = -k*S*J[:, 6+i_]
                rows.append(a); rhs.append(k*(math.copysign(TL[i_], tq[i_]) - h[6+i_] - 1.8*v[6+i_])); new = True
            if not new: break
            A2 = np.vstack([A]+rows); y2 = np.concatenate([y, rhs])
            x = np.linalg.solve(A2.T @ A2 + GG, A2.T @ y2 + Gy)
        qdd = x[:18]; f = x[18:]*S; self.f = f
        return (M @ qdd + h - J.T @ f)[6:]
