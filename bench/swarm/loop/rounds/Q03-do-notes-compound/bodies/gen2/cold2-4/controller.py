import numpy as np
from math import sin, cos, atan2, asin, acos, sqrt, cosh, sinh, tanh, pi, exp
L = 0.40; HY = 0.105; HZ = -0.06; G = 9.81
TM = np.array([90, 140, 180, 180, 110, 80.] * 2)
LO = np.radians([-25, -28, -75, -5, -45, -25]); HI = np.radians([25, 28, 55, 115, 45, 25])
MT, MTH, MS, MF = 31., 4.5, 3., 1.2
P = dict(kr=8., mz=33, yr=0.75, ff=1., fa=1., v=1.3, T=0.36, z=0.85, W=0.11, clr=0.09, ct=0.15)

def Rx(a):
    c, s = cos(a), sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def Ry(a):
    c, s = cos(a), sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
def Rz(a):
    c, s = cos(a), sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
def cr(a, b):
    return np.array([a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]])
def clip(x, a, b): return a if x < a else b if x > b else x
def wrap(a): return (a + pi) % (2*pi) - pi
AX = [2, 0, 1, 1, 1, 0]

def fk(R, p, q, side):
    """leg in world: axes, joint positions, link coms, ankle, foot rot"""
    hip = p + R @ np.array([0, side*HY, HZ])
    R0 = R @ Rz(q[0]); R1 = R0 @ Rx(q[1]); R2 = R1 @ Ry(q[2]); R3 = R2 @ Ry(q[3]); R4 = R3 @ Ry(q[4]); R5 = R4 @ Rx(q[5])
    kn = hip - L*R2[:, 2]; an = kn - L*R3[:, 2]
    ax = [R0[:, 2], R1[:, 0], R2[:, 1], R3[:, 1], R4[:, 1], R5[:, 0]]
    pos = [hip, hip, hip, kn, an, an]
    c = [hip - 0.5*L*R2[:, 2], kn - 0.5*L*R3[:, 2], an + R5 @ np.array([0.035, 0, -0.03])]
    return ax, pos, c, an, R5

def ik(d, Rf):
    """d: ankle rel hip, Rf: foot rot, both in pelvis frame"""
    n = sqrt(d @ d)
    if n > 0.797: d = d*(0.797/n); n = 0.797
    if n < 0.35: d = d*(0.35/n); n = 0.35
    r = -(Rf.T @ d)
    q5 = clip(atan2(r[1], r[2]), LO[5], HI[5])
    Rp = Rf @ Rx(-q5)
    q1 = asin(clip(Rp[2, 1], -1, 1)); q0 = atan2(-Rp[0, 1], Rp[1, 1]); th = atan2(-Rp[2, 0], Rp[2, 2])
    q0 = clip(q0, LO[0], HI[0])
    e = Rz(-q0) @ d
    # recompute roll so the ankle position is honoured
    q1 = clip(atan2(e[1], -e[2]), LO[1], HI[1])
    e = Rx(-q1) @ e
    k = 2*acos(clip(n/(2*L), -1, 1))
    q2 = atan2(-e[0], -e[2]) - k/2
    return np.clip(np.array([q0, q1, q2, k, th - q2 - k, q5]), LO, HI)

def legtau(leg, F, m, stance):
    ax, pos, c, an, _ = leg
    t = np.zeros(6); w = (MTH, MS, MF)
    first = (0, 0, 0, 1, 2, 2)
    for i in range(6):
        M = np.zeros(3)
        for k in range(first[i], 3):
            r = c[k] - pos[i]; M = M + np.array([-r[1]*w[k]*G, r[0]*w[k]*G, 0])
        if stance: M = M + cr(an - pos[i], F) + m
        t[i] = -(ax[i] @ M)
    return t

JN = [a + b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
D = pi/180
def translate31(s):
    i, o, j = s['imu'], s['odom'], s['joints']; g = i['gyro_dps']; v = o['v_mps']
    return dict(t=s['seq'], x=o['x_m'], y=o['y_m'], z=o['z_m'], vx=v[0], vy=v[1], vz=v[2],
        roll=i['roll_deg']*D, pitch=i['pitch_deg']*D, yaw=i['yaw_deg']*D, wx=g[0]*D, wy=g[1]*D, wz=g[2]*D,
        q=[j[n]['pos_deg']*D for n in JN], dq=[j[n]['vel_dps']*D for n in JN],
        contact=[int(s['feet']['left']), int(s['feet']['right'])], goal=(s.get('nav') or {}).get('waypoint'),
        status='ok' if str(s.get('state', 'OK')).lower() == 'ok' else 'down')

def flat(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items(): flat(v, path + '/' + str(k).lower(), out)
    elif isinstance(o, (list, tuple)) and o and isinstance(o[0], (dict, list)):
        for k, v in enumerate(o): flat(v, path + '/%d' % k, out)
    else: out.append((path, o))

def generic(s):
    """best guess at an unknown message layout, from the names and the unit suffixes"""
    out = []; flat(s, '', out); r = {}; jq = {}; jd = {}
    def unit(p):
        w = p.replace('/', '_').split('_')
        return D if ('deg' in w or 'dps' in w or 'degps' in w or 'degs' in w) else 0.001 if ('mm' in w or 'mmps' in w) else 0.01 if 'cm' in w else 1.
    for p, v in out:
        u = unit(p); w = p.replace('/', '_').split('_'); last = p.split('/')[-1]; W = set(w)
        num = isinstance(v, (list, tuple)); has = lambda *a: any(x in W for x in a)
        if num: vv = [float(a) for a in v] if all(isinstance(a, (int, float)) for a in v) else v
        isv = has('vel', 'velocity', 'dq', 'qd', 'speed', 'dps', 'rate', 'rates', 'v', 'qdot', 'mps')
        jn = next((k for k in range(12) if all(x in W or x in p for x in JN[k].split('_')[1:]) and
                   (has('l', 'left') if k < 6 else has('r', 'right'))), None)
        if num and len(v) == 12: r['dq' if isv else 'q'] = [a*u for a in vv]
        elif num and len(v) == 6 and has('left', 'right', 'l', 'r'): (jd if isv else jq)[0 if has('left', 'l') else 1] = [a*u for a in vv]
        elif jn is not None and not num: (jd if isv else jq)[JN[jn]] = v*u
        elif has('goal', 'waypoint', 'target', 'wp'):
            if num: r['goal'] = [a*u for a in vv[:2]]
            elif v is not None: r.setdefault('goal', [0., 0.])[1 if has('y') else 0] = v*u
        elif has('feet', 'contact', 'contacts', 'foot', 'touch'):
            if num: r['contact'] = [int(bool(a)) for a in v[:2]]
            else: r.setdefault('contact', [0, 0])[0 if has('l', 'left') else 1] = int(bool(v))
        elif num and len(v) == 4 and has('quat', 'quaternion', 'orientation'):
            a, b, c, d = vv if 'xyzw' not in p else (vv[3], *vv[:3])
            r['roll'] = atan2(2*(a*b+c*d), 1-2*(b*b+c*c)); r['pitch'] = asin(clip(2*(a*c-d*b), -1, 1)); r['yaw'] = atan2(2*(a*d+b*c), 1-2*(c*c+d*d))
        elif num and len(v) == 3:
            k = ('wx', 'wy', 'wz') if has('gyro', 'omega', 'ang', 'angular', 'w', 'dps') else ('roll', 'pitch', 'yaw') if has('rpy', 'euler', 'attitude', 'orientation') else ('vx', 'vy', 'vz') if isv or has('linear') else ('x', 'y', 'z')
            r.update(zip(k, (a*u for a in vv)))
        elif isinstance(v, str):
            if has('status', 'state', 'mode'): r['status'] = 'ok' if v.lower() in ('ok', 'up', 'run', 'running', 'normal', 'active', 'upright') else 'down'
        elif has('fallen', 'down'): r['status'] = 'down' if v else 'ok'
        elif isinstance(v, (int, float)):
            for k in ('roll', 'pitch', 'yaw', 'wx', 'wy', 'wz', 'vx', 'vy', 'vz', 'x', 'y', 'z'):
                if k in W: r[('v' + k) if k in 'xyz' and isv else k] = v*u; break
            else:
                if has('seq', 't', 'tick', 'ticks'): r['t'] = v
    for n, J in (('q', jq), ('dq', jd)):
        if n not in r and J: r[n] = list(J[0]) + list(J[1]) if 0 in J else [J[k] for k in JN]
    r.setdefault('status', 'ok'); r.setdefault('goal', None)
    for k in ('x', 'y', 'z', 'vx', 'vy', 'vz', 'roll', 'pitch', 'yaw', 'wx', 'wy', 'wz', 'q', 'dq', 'contact'): r[k]
    return r

def translate(s):
    try: return translate31(s)
    except Exception: return generic(s)

class Controller:
    def __init__(self):
        self.note = []; self.b = np.zeros(2); self.kg = [1., 1.]; self.reset()
    def reset(self):
        self.st = None; self.vd = 0.; self.iz = 0.; self.nstep = 0; self.pred = None; self.vn = np.zeros(3); self.nn = 0; self.bv = np.zeros(3); self.ix = 0.; self.dis = 0.; self.vh = 0.; self.fzc = MT*G
    def act(self, s):
        if 'status' not in s or 'q' not in s:
            try: s = translate(s)
            except Exception:
                self.note = repr(s)[:1500]; return None
        self.n = getattr(self, 'n', -1) + 1
        s = dict(s, t=self.n)
        try: self.last = u = self.act0(s)
        except Exception as ex:
            self.err = repr(ex); self.note = 'ERR ' + self.err; self.reset(); u = getattr(self, 'last', None)
        return u
    def act0(self, s):
        if s['status'] != 'ok':
            self.reset(); return np.zeros(12).tolist()
        t = s['t']/500.
        q = np.asarray(s['q'], float); dq = np.asarray(s['dq'], float)
        roll = s['roll'] - self.b[0]; pitch = s['pitch'] - self.b[1]; yaw = s['yaw']
        p = np.array([s['x'], s['y'], s['z']]); v = np.array([s['vx'], s['vy'], s['vz']])
        RY = Rz(yaw); R = RY @ Ry(pitch) @ Rx(roll)
        om = R @ np.array([s['wx'], s['wy'], s['wz']])
        legs = [fk(R, p, q[:6], 1), fk(R, p, q[6:], -1)]
        # centre of mass
        tc = p + R @ np.array([0, 0, P['ct']])
        com = MT*tc; cv = MT*(v + cr(om, tc - p))
        M = MT + 2*(MTH+MS+MF)
        for l in (0, 1):
            ax, pos, c, an, _ = legs[l]; w = om.copy(); vv = v + cr(om, pos[0]-p); d = dq[6*l:6*l+6]
            w2 = om + ax[0]*d[0] + ax[1]*d[1] + ax[2]*d[2]; w3 = w2 + ax[3]*d[3]
            vk = vv + cr(w2, pos[3]-pos[0]); va = vk + cr(w3, an - pos[3])
            com = com + MTH*c[0] + MS*c[1] + MF*c[2]
            cv = cv + MTH*(vv+vk)/2 + MS*(vk+va)/2 + MF*va
        com /= M; cv /= M
        T = P['T']
        con = s['contact']
        if self.st is None:
            self.st = 0; self.t0 = t; self.p0 = legs[1][3].copy(); self.nstep = 0; self.T = 0.25
            self.stp = legs[0][3].copy(); self.psi = yaw
        ph = (t - self.t0)/self.T
        sw = 1 - self.st
        if (con[sw] and ph > 0.6) or ph > 1.35:
            sg = 1 if self.st == 0 else -1
            if self.pred is not None and self.nstep > 2:
                er = (Rz(self.psi).T @ cv - self.pred)*np.array([1, sg, 0])
                self.bv = np.clip(self.bv + 0.2*np.clip(er - self.bv, -0.5, 0.5), -0.6, 0.6)
            va = self.vn/max(self.nn, 1)
            if self.nstep > 2:
                self.ix = clip(self.ix + 0.04*clip(va[0] - self.vd, -0.3, 0.3), -0.12, 0.12)
            self.pred = None; self.vn = np.zeros(3); self.nn = 0
            self.st = sw; sw = 1 - sw
            self.t0 = t; self.p0 = legs[sw][3].copy(); self.T = T; ph = 0.; self.nstep += 1
        st = self.st; sg = 1 if st == 0 else -1  # side of the stance leg
        # route: psi is the walking direction, all planning is done in its frame
        g = s['goal']; head = atan2(g[1]-p[1], g[0]-p[0]) if g is not None else self.psi
        if g is not None and (g[0]-p[0])**2 + (g[1]-p[1])**2 < 0.04: head = self.psi
        e = wrap(head - self.psi)
        ye = wrap(self.psi - yaw)
        wk = clip((max(self.kg) - 1.3)/0.6, 0, 1)
        vt = P['v']*(1 - 0.15*wk)*clip(1.3 - abs(e)*0.8, 0.35, 1.0)
        dis = max(abs(ye)/0.5, abs((RY.T @ (com - legs[self.st][3]))[1])/0.22)
        self.dis = max(dis, self.dis - 0.8/500)
        vt *= clip(1.6 - 0.6*self.dis, 0.5, 1.0)
        self.vd += clip(vt - self.vd, -1.5/500, 0.7/500)
        yr = clip(3*e, -P['yr'], P['yr'])
        if abs(ye) < 0.5 or ye*yr < 0: self.psi += yr/500
        if abs(ye) > 0.6: self.psi -= clip(ye, -1, 1)*1.5/500
        RP = RY; RY = Rz(self.psi)
        # ---- foot placement in heading frame
        an = legs[st][3]
        H = com[2]; w = sqrt(G/H)
        rel = RY.T @ (com - an); vh = RY.T @ cv
        # effective cop
        tr = clip(self.T*(1-ph), 0, 1)
        C, S = cosh(w*tr), sinh(w*tr)
        ct = rel*C + vh/w*S; vT = rel*w*S + vh*C
        C1, S1 = cosh(w*T), sinh(w*T)
        # learned correction of the pendulum prediction
        if self.pred is None and ph > 0.35: self.pred = vT.copy()
        self.vn += vh; self.nn += 1
        k = min(1., (1 - clip(ph, 0, 1))/0.65)
        vT = vT + k*self.bv*np.array([1, sg, 0]); ct = ct + k*tr*0.5*self.bv*np.array([1, sg, 0])
        vyo = w*P['W']/2*tanh(w*T/2)
        vk = clip(self.vd, vT[0]/1.1 - 0.4, vT[0]/1.1 + 0.3)
        ux = (vT[0]*C1 - vk*(w*T/2)/tanh(w*T/2))/(w*S1)
        uy = (vT[1]*C1 - sg*vyo - yr*vh[0]*T*0.8)/(w*S1)
        ux = clip(ux + self.ix, -0.42, 0.42); uy = clip(uy, -0.35, 0.35)
        tx = ct[0] + ux; ty = ct[1] + uy   # relative to the stance ankle, heading frame
        if sg > 0: ty = clip(ty, -0.62, -0.125)
        else: ty = clip(ty, 0.125, 0.62)
        tgt = an + RY @ np.array([tx, ty, 0])
        # ---- swing trajectory
        gz = 0.06
        def traj(f):
            f = clip(f, 0, 2); x = clip(f/0.96, 0, 1); a = 0.5 - 0.5*cos(pi*x)
            xy = self.p0 + (tgt - self.p0)*a
            if f < 0.45: y = f/0.45; z = self.p0[2] + (gz + P['clr'] - self.p0[2])*y*y*(3-2*y)
            elif f < 1: y = (f-0.45)/0.55; z = gz + P['clr']*(1 - y*y*(3-2*y)) - 0.01*y
            else: z = gz - 0.01 - 0.25*(f-1)*self.T
            return np.array([xy[0], xy[1], z])
        hp = legs[sw][1][0]; hv = v + cr(om, hp - p); ds = 0.01
        yf = clip(yr*T*0.5, -0.3, 0.3)
        Rf = R.T @ Rz(self.psi + yf)
        qa = ik(R.T @ (traj(ph) - hp), Rf)
        qb = ik(R.T @ (traj(ph + ds/self.T) - hp - hv*ds), Rf)
        qd = np.clip((qb - qa)/ds, -15, 15)
        iw = slice(6*sw, 6*sw+6); ist = slice(6*st, 6*st+6)
        KP = np.array([250, 800, 800, 500, 120, 80.]); KD = np.array([12, 40, 40, 20, 5, 4.])
        fb = KP*(qa - q[iw]) + KD*(qd - dq[iw]) + 1.8*qd
        qc = ik(R.T @ (traj(max(ph - ds/self.T, 0)) - hp + hv*ds), Rf)
        qdd = np.clip((qb - 2*qa + qc)/ds**2, -250, 250) if ph*self.T > ds else np.zeros(6)
        ax, pos, cc, _, _ = legs[sw]
        J = np.zeros((9, 6))
        for k, mk, n in ((0, MTH, 3), (1, MS, 4), (2, MF, 6)):
            for i in range(n): J[3*k:3*k+3, i] = sqrt(mk)*cr(ax[i], cc[k] - pos[i])
        fb = fb + P['fa']*((J.T @ J) @ qdd + 0.08*qdd)
        tsw = legtau(legs[sw], None, None, False) + fb
        # ---- stance wrench
        hr = legs[st][1][0] - an; r2 = hr[0]**2 + hr[1]**2
        zr = min(P['z'] + 0.025*wk, 0.12 + sqrt(max(0.785**2 - r2, 0.3)))
        dv = v[2] - self.vh; dd = 30*dv
        self.vh += (self.fzc/M - G + dd)/500 + 0.15*dv*0
        if 0.1 < ph < 0.9 and con[st] and not con[sw] and self.fzc < 1090:
            ex = -dd*M/self.fzc
            self.kg[st] = clip(self.kg[st] + P['kr']/500*clip(ex - (0.1 if ex > 0.1 else -0.1 if ex < -0.1 else ex), -0.3, 0.6), 0.9, 2.4)
        self.iz = clip(self.iz + (zr - p[2])*2000/500, -150, 300)
        Fz = clip(M*G + 9000*(zr - p[2]) - 750*v[2] + self.iz, 150, 1100)
        # torso balance: stance foot wrench + weights of the legs + reaction of the swinging leg = wanted moment
        self.fzc = Fz
        ax, pos, cc, _, _ = legs[sw]
        f2 = [traj(ph + k*0.02/self.T) for k in (0, 1, 2)]
        al = 0.53*(f2[2] - 2*f2[1] + f2[0])/0.0004
        al = np.clip(al, -40, 40)*P['ff']
        Fw = -(MTH+MS+MF)*(al + np.array([0, 0, G]))
        Mw = -(ax[0]*tsw[0] + ax[1]*tsw[1] + ax[2]*tsw[2])
        Q = cr(pos[0] - tc, Fw) + Mw
        cs = legs[st][2]
        for k, mk in ((0, MTH), (1, MS), (2, MF)):
            rk = cs[k] - tc; Q = Q + np.array([-rk[1]*mk*G, rk[0]*mk*G, 0])
        Mx, My, Mz = -(RY.T @ Q)
        rt = RY.T @ (tc - an)
        oh = RY.T @ om
        te = RY.T @ RP @ np.array([-600*roll, -600*(pitch - 0.03), 0])
        Mx += te[0] - 60*oh[0]
        My += te[1] - 60*oh[1]
        # ankle: move the pressure point to correct speed
        dx = clip(0.10*(vh[0] - self.vd), -0.05, 0.09)
        dy = clip(0.12*(vT[1] + sg*vyo), -0.035, 0.035)
        fl = clip((t - self.t0)/0.04, 0, 1)
        mx = dy*Fz*fl; my = -dx*Fz*fl
        Fy = (Mx - mx + rt[1]*Fz)/rt[2]
        Fx = (my + rt[0]*Fz - My)/rt[2]
        mu = 0.8
        Fx = clip(Fx, -mu*Fz, mu*Fz); Fy = clip(Fy, -mu*Fz, mu*Fz)
        mz = clip(Mz + 60*ye + 8*(yr - oh[2]) + rt[0]*Fy - rt[1]*Fx, -P['mz'], P['mz'])
        F = RY @ np.array([Fx, Fy, Fz]); m = RY @ np.array([mx, my, mz])
        tst = legtau(legs[st], F, m, True) + 1.0*dq[ist]
        tst[3] += 0. if q[ist][3] > 0.05 else 200*(0.05 - q[ist][3])
        tst[3] *= self.kg[st]
        u = np.zeros(12); u[iw] = tsw; u[ist] = tst
        kin = (RY.T @ legs[st][4])[:, 2]
        ky = (RP.T @ legs[st][4])[:, 2]
        if 0.3 < ph < 0.85 and con[st]:
            self.b[1] += 2.5/500*clip(ky[0], -0.1, 0.1); self.b[0] -= 2.5/500*clip(ky[1], -0.1, 0.1)
        self.note = [round(float(a), 3) for a in (st, ph, vh[0], vh[1], rel[0], rel[1], tx, ty, self.vd, e, Fz, Fx, Fy, My, Mx, kin[0], kin[1], mz, yaw, *(RY.T@(legs[sw][3]-an)), *(RY.T@(traj(ph)-an)), q[ist][3], atan2(legs[st][4][1,0],legs[st][4][0,0])-self.psi, self.bv[0], self.bv[1], self.ix, *self.kg, *self.b, dd, self.dis, zr, tst[3]/180)]
        return np.clip(u/TM, -1, 1).tolist()
