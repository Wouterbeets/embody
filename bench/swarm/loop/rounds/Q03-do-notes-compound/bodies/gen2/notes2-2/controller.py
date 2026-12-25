import math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rb12_dyn import Model
LIM = np.array([90, 140, 180, 180, 110, 80]*2, float)
NAMES = [a+b for a in ('l_', 'r_') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
DT = 0.002; G = 9.81; D2R = math.pi/180
wrap = lambda a: (a+math.pi) % (2*math.pi)-math.pi
clip = lambda x, a, b: a if x < a else b if x > b else x

def read(s):
    """any telemetry layout -> t, down, pos, vel, rpy, gyro, q, dq, contact, goal"""
    if 'q' in s and 'x' in s:
        return (s['t'], str(s.get('status', 'ok')).lower() == 'down', [s['x'], s['y'], s['z']], [s['vx'], s['vy'], s['vz']],
                [s['roll'], s['pitch'], s['yaw']], [s['wx'], s['wy'], s['wz']], np.array(s['q'], float), np.array(s['dq'], float), s['contact'], s['goal'])
    dn = str(s.get('state', s.get('status', 'ok'))).lower() == 'down'
    if 'base' in s:
        b = s['base']; j = s['joints']; f = s['feet']
        return (s['seq'], dn, b['pos'], b['vel'], list(b['rpy']), b['gyro'], np.array(j['pos'], float), np.array(j['vel'], float), [f['L'], f['R']], s['nav']['goal'])
    i = s['imu']; o = s['odom']; j = s['joints']; f = s['feet']
    return (s['seq'], dn, [o['x_m'], o['y_m'], o['z_m']], o['v_mps'], [i['roll_deg']*D2R, i['pitch_deg']*D2R, i['yaw_deg']*D2R],
            [g*D2R for g in i['gyro_dps']], np.array([j[n]['pos_deg'] for n in NAMES])*D2R, np.array([j[n]['vel_dps'] for n in NAMES])*D2R,
            [int(f['left']), int(f['right'])], s['nav']['waypoint'])

def Rz(a):
    c, s = math.cos(a), math.sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
def Rrpy(r, p, y):
    cr, sr, cp, sp = math.cos(r), math.sin(r), math.cos(p), math.sin(p)
    return Rz(y) @ np.array([[cp, sp*sr, sp*cr], [0, cr, -sr], [-sp, cp*sr, cp*cr]])
def rotvec(R):  # small/moderate-angle rotation vector
    v = 0.5*np.array([R[2, 1]-R[1, 2], R[0, 2]-R[2, 0], R[1, 0]-R[0, 1]])
    s = math.sqrt(v @ v); c = 0.5*(R[0, 0]+R[1, 1]+R[2, 2]-1)
    return v*(math.atan2(s, c)/s) if s > 1e-6 else v
def quint(s):  # min-jerk
    if s >= 1: return 1., 0., 0.
    return s**3*(10-15*s+6*s*s), 30*s*s*(1-s)**2, 60*s*(1-s)*(1-2*s)

def _trap(re=.08, rm=.08, n=1000):
    u = np.linspace(0, 1, n+1); x = np.minimum(u, 1-u)
    a = np.where(x < re, x/re, np.where(x > .5-rm, (.5-x)/rm, 1.))*np.where(u < .5, 1, -1)
    v = np.concatenate([[0], np.cumsum((a[1:]+a[:-1])/2)/n]); p = np.concatenate([[0], np.cumsum((v[1:]+v[:-1])/2)/n])
    return (p/p[-1]).tolist(), (v/p[-1]).tolist(), (a/p[-1]).tolist()
TRAP = _trap()
def trap(s):  # nearly constant acceleration, then braking: lowest peak hip torque
    if s >= 1: return 1., 0., 0.
    i = int(s*1000); return TRAP[0][i], TRAP[1][i], TRAP[2][i]

class P:  # tunables
    DBG = False
    V = 1.45; T = 0.33; LMAX = 0.52; Z = 0.825; W = 0.165; LIFT = 0.075; PASS = 0.165; KY = 40.; DY = 9.; TOE = 0.22; RATE = 0.8; ACC = 0.9; MU_Z = 0.105
    COPX = 0.015; KC = 0.7; PITCH = 0.04
    KNEE = True

class Controller:
    def __init__(s):
        s.m = Model(); s.note = []; s.last = np.zeros(12); s.bias = np.zeros(2); s.hist = []; s.t = -1; s.err = 0
        s.th = np.zeros(4); s.PP = np.diag([.03, .03, .1, .1])**2  # knee gains lost (left, right), payload (10 kg), its pitch moment (10 kg m)
        s.falls = 0; s.dx = -0.01; s.reset(None); s.rec = []; s.hot = 0.
        s.K = np.zeros((24, 24)); s.F = np.zeros((24, 24)); s.imu_seen = 0
        s.par0 = s.m.par.copy(); s.tauest = np.zeros(12)
    def reset(s, yaw):
        s.on = False; s.v = 0.35; s.psi = yaw; s.rate = 0.; s.t0 = None; s.acc = None
    def act(s, st):
        try:
            return s._act(st)
        except Exception as e:
            s.err += 1; s.note = ['err', repr(e)[:200], s.err]
            if s.err > 2000: raise
            return s.last.tolist()
    def _act(s, st):
        t, down, pos, vel, rpy, gyro, q, dq, con, goal = read(st)
        s.t = t; m = s.m
        if down:
            if s.on or s.psi is not None: s.falls += 1; s.rec.append(['FALL', t])
            s.reset(None); s.hist = []; s.last = np.zeros(12); s.push_note(t); return s.last.tolist()
        rpy = [float(a) for a in rpy]
        # --- imu bias, fast part: tilt jump the gyros did not feel
        cr, sr = math.cos(rpy[0]), math.sin(rpy[0]); tp = math.tan(rpy[1])
        dr = gyro[0]+(gyro[1]*sr+gyro[2]*cr)*tp; dp = gyro[1]*cr-gyro[2]*sr
        if s.hist: s.igr += np.array([dr, dp])*DT
        else: s.igr = np.zeros(2)
        s.hist.append(np.array(rpy[:2])-s.igr)
        if len(s.hist) > 24:
            s.hist.pop(0)
            j = sum(s.hist[-8:])/8-sum(s.hist[:8])/8
            if max(abs(j)) > 0.025 and t > 200:
                s.bias = s.bias+j; s.rec.append(['IMU', t, round(j[0], 3), round(j[1], 3)])
                s.hist = [h+j for h in s.hist[:12]]+s.hist[12:] if 0 else [s.hist[-1]]
        r = rpy[0]-s.bias[0]; p = rpy[1]-s.bias[1]; yaw = rpy[2]
        m.run(pos, (r, p, yaw), vel, gyro, q, dq)
        Rb = Rrpy(r, p, yaw); wb = Rb @ np.asarray(gyro, float)
        if s.psi is None: s.psi = yaw
        if not s.on: s.launch(t, goal, pos)
        tau = s.walk(t, pos, vel, Rb, wb, yaw, con, goal, q, dq)
        cmd = np.clip(tau/LIM, -1, 1); s.last = cmd
        s.push_note(t)
        return cmd.tolist()
    def push_note(s, t):
        if t % 50 == 0: s.note = s.rec; s.rec = []
    # --------------------------------------------------------------- steps
    def launch(s, t, goal, pos):
        s.on = True; s.Tn = P.T; s.t0 = t; s.first = True; m = s.m
        b = wrap(math.atan2(goal[1]-pos[1], goal[0]-pos[0])-s.psi)
        s.st = 1 if b > 0 else 0   # stance leg: swing towards the goal side
        s.zref = pos[2]; s.start(t, 0.26)
    def start(s, t, T):
        m = s.m; s.ts = t; s.T = T; sw = 1-s.st
        s.p0 = m.p[sw].copy(); s.yaw0 = math.atan2(m.R[sw][1, 0], m.R[sw][0, 0]); s.R0 = m.R[sw].copy()
        s.goalf = None; s.ps = m.p[s.st].copy(); s.sums = np.zeros((5, 3)); s.sat = np.zeros(12); s.nsat = 0; s.cops = 0.; s.copn = 1e-9; s.fy0 = math.atan2(m.R[s.st][1, 0], m.R[s.st][0, 0]); s.amin = 9; s.kmin = 9; s.v0 = None; s.mxw = 0.
    def walk(s, t, pos, vel, Rb, wb, yaw, con, goal, q, dq):
        m = s.m; el = (t-s.ts)*DT; sw = 1-s.st
        # touchdown
        if (con[sw] and el > 0.6*s.Tn) or el > s.T+0.12:
            s.finish(t, el, vel); s.st = sw; sw = 1-s.st; s.first = False
            s.Tn = min(P.T, P.LMAX/max(s.v, .1)); s.start(t, s.Tn); el = 0.
        side = 1 if s.st == 1 else -1  # +1: swing foot is the left one
        # --- steering
        gx, gy = goal[0]-pos[0], goal[1]-pos[1]; dist = math.hypot(gx, gy)
        e = wrap(math.atan2(gy, gx)-s.psi); up = (t-s.t0)*DT
        vmax = P.V-s.hot
        Rt = max(s.v, .5)/P.RATE  # turning radius; goal inside the circle?
        ve = vmax*clip(1.25-0.75*abs(e), 0.45, 1)
        if dist < 1.6 and abs(e) > 0.5: ve = min(ve, 0.8)
        s.v += clip(ve-s.v, -1.5*DT, P.ACC*DT)
        rl = P.RATE*clip((up-0.3)/0.6, 0, 1)*clip(1.6/max(s.v, .1), .6, 1.0)
        r_des = clip(2.5*e, -rl, rl); s.rate += clip(r_des-s.rate, -4*DT, 4*DT)
        s.psi = wrap(s.psi+s.rate*DT)
        # --- capture point from com and angular momentum about the stance foot
        ps = m.p[s.st]; c = m.com-ps; mv = m.m*m.vcom; H = 0.85 if s.zref > .87 else m_h(s)
        Lx = c[1]*mv[2]-c[2]*mv[1]+m.Lc[0]; Ly = c[2]*mv[0]-c[0]*mv[2]+m.Lc[1]
        w = math.sqrt(G/H)
        xi = np.array([c[0]+Ly/(m.m*H*w), c[1]-Lx/(m.m*H*w)])
        ia = 6*s.st+4; hip = m.p[s.st]-np.asarray(pos)
        if el > .4*s.T:   # stance ankle about to hit its stop: land sooner
            tl = (q[ia]+0.75)/max(-dq[ia], .3)
            if el+tl < s.T: s.T = max(el+tl, s.T-1.0*DT, el+.01)
        s.amin = min(s.amin, q[ia]); s.kmin = min(s.kmin, q[ia-1])
        T = s.T; rem = max(T-el, 0.0); Tn = s.Tn; ew = math.exp(w*Tn); er = math.exp(w*rem)
        W = P.W
        def bvec(L, sd, psi):  # wanted capture point relative to a new foot that stands on side sd
            bx = P.COPX+L/(ew-1); by = -sd*(W/(ew+1)); cc, ss = math.cos(psi), math.sin(psi)
            return np.array([cc*bx-ss*by, ss*bx+cc*by])
        cc, ss = math.cos(s.psi), math.sin(s.psi)
        toh = lambda u: np.array([cc*u[0]+ss*u[1], -ss*u[0]+cc*u[1]]); tow = lambda u: np.array([cc*u[0]-ss*u[1], ss*u[0]+cc*u[1]])
        L = s.v*Tn
        # cop feedback: where the capture point should be now, given this step's nominal
        b0 = np.array([P.COPX+L/(ew-1), side*W/(ew+1)]); n0 = np.array([P.COPX, 0.])
        xih = toh(xi); el2 = math.exp(-w*rem)*ew
        want = n0+(b0-n0)*el2
        # a push changed the speed: accept it, then come back slowly
        ex = (xih[0]-want[0])*math.exp(w*rem)/ew; g1 = (ew-1)/Tn
        if not s.first and el > .02:
            if ex > .04: s.v = min(max(s.v, s.v+(ex-.04)*g1), 1.9)
            elif ex < -.08: s.v = max(min(s.v, s.v+(ex+.08)*g1), .3)
        k = P.KC+1.0
        coph = n0+k*(xih-want)
        cop = np.array([clip(coph[0], -0.035, 0.085), clip(coph[1], -0.028, 0.028)])
        xe = cop+(xih-cop)*er   # capture point at touchdown (heading frame, from stance foot)
        psn = s.psi+s.rate*(rem+0.5*Tn)
        tgt = xe-toh(bvec(L, side, psn)); tgt[0] -= s.dx
        s.cops += cop[0]-P.COPX; s.copn += 1
        if el > .08 and not s.first:   # capture point running away: step sooner
            far = xih[0]-cop[0]; want_x = min(.60, 0.02+rem*3)
            Tq = s.T
            if tgt[0] > .56 and far > .05:
                a_ = (tgt[0]-.56)/max(xe[0]-cop[0], .05); Tq = s.T+math.log(max(1-a_, .3))/w
            if side*tgt[1] > .40: Tq = min(Tq, s.T-.05)
            if side*tgt[1] < .06: Tq = min(Tq, .25)
            if Tq < s.T: s.T = max(Tq, s.T-1.0*DT, el+.03, .27) if s.T > max(.27, el+.03) else s.T
        if el > .08:   # stance leg about to be stretched straight behind
            hx = pos[0]-ps[0], pos[1]-ps[1]; hd = math.hypot(*hx); rt = math.sqrt(max(.775**2-(pos[2]-.12)**2, .04))
            sp = (hx[0]*vel[0]+hx[1]*vel[1])/max(hd, .02)
            if sp > .3 and hd > .1:
                tl = max(rt-hd, 0)/sp
                if el+tl < s.T: s.T = max(el+tl, s.T-1.5*DT, el+.01, .27) if s.T > max(el+.01, .27) else s.T
        # keep the new foot within reach of the hip at touchdown
        hp = toh(np.array([pos[0]-ps[0]+vel[0]*rem, pos[1]-ps[1]+vel[1]*rem]))
        rx = math.sqrt(max(0.774**2-(pos[2]-0.12)**2, .04)); tgt[0] = clip(tgt[0], hp[0]-rx, hp[0]+rx)
        # reach limits
        tgt[0] = clip(tgt[0], -0.45, 0.57); lat = clip(side*tgt[1], 0.14, 0.48); tgt[1] = side*lat
        far = tgt[0]
        tw = tow(tgt)
        if s.goalf is None: s.goalf = tw
        s.goalf = s.goalf+(tw-s.goalf)*min(1, DT/0.02)
        # --- swing foot
        sT = max(T-0.015, .1); u = el/sT
        f, fd, fdd = trap(clip(u, 0, 1)); fd /= sT; fdd /= sT*sT
        tgw = np.array([ps[0]+s.goalf[0], ps[1]+s.goalf[1], 0.0])
        d = tgw-s.p0; d[2] = 0
        pr = s.p0+d*f; vr = d*fd; ar = d*fdd
        # arc around the stance leg: feet that pass too close hit each other
        la, lb = side*toh(s.p0[:2]-ps[:2])[1], side*s.goalf@tow(np.array([0, 1.]))
        am = clip(P.PASS-0.5*(la+lb), 0, .12)
        if am > 0 and u < 1:
            nl = tow(np.array([0, side*am])); nl = np.array([nl[0], nl[1], 0])
            pr = pr+nl*(16*u*u*(1-u)**2); vr = vr+nl*(32*u*(1-u)*(1-2*u)/sT); ar = ar+nl*(32*(1-6*u+6*u*u)/sT**2)
        # height: up by quintic until 45 %, then down
        um = 0.45; sT = T+0.055; u = el/sT; h0 = s.p0[2]; top = P.LIFT
        if u < um:
            a, b, g2 = quint(u/um); z = h0+(top-h0)*a; vz = (top-h0)*b/(um*sT); az = (top-h0)*g2/(um*sT)**2
        elif u < 1:
            k1 = 1-um; a, b, g2 = quint((u-um)/k1); z = top*(1-a); vz = -top*b/(k1*sT); az = -top*g2/(k1*sT)**2
        else:
            z = -0.35*(u-1)*sT; vz = -0.35; az = 0.
        if u > .7 : vz -= 0.1*(u-.7)/.3; 
        pr[2] = z; vr[2] = vz; ar[2] = az
        hj = np.asarray(pos)+Rb @ np.array([0, .105*side, -.06]); dv_ = pr+np.array([0, 0, .06])-hj; ln = math.sqrt(dv_ @ dv_)
        if ln > .778: pr = hj+dv_*(.778/ln)-np.array([0, 0, .06]); u_ = dv_/ln; vr = vr-u_*max(0., vr @ u_-vel[0]*u_[0]-vel[1]*u_[1])
        asw = np.empty(6); fv = m.v[sw]
        asw[:3] = ar+700*(pr-m.p[sw])+45*(vr-fv[:3])
        dy = wrap(psn-s.yaw0); Rd = Rz(s.yaw0+dy*f)
        # toe hangs a little early in the swing (a flat foot would need more ankle than there is)
        amp = P.TOE*clip(s.v/1.4, 0, 1); ub = clip(el/(0.85*T), 0, 1)
        if ub < .3: a, b, _ = quint(ub/.3); pt = amp*a; ptd = amp*b/(.3*.85*T)
        else: a, b, _ = quint(min((ub-.3)/.5, 1.)); pt = amp*(1-a); ptd = -amp*b/(.5*.85*T)
        Rd = Rd @ np.array([[math.cos(pt), 0, math.sin(pt)], [0, 1, 0], [-math.sin(pt), 0, math.cos(pt)]])
        asw[3:] = 500*rotvec(Rd @ m.R[sw].T)+40*(np.array([-ss*ptd, cc*ptd, dy*fd])-fv[3:])
        # --- trunk
        lean = P.PITCH
        Rt = Rrpy(0, lean, s.psi) 
        aw = 160*rotvec(Rt @ Rb.T)+22*(np.array([0, 0, s.rate])-wb)
        aw[2] = P.KY*wrap(s.psi-yaw)+P.DY*(s.rate-wb[2]); aw = np.clip(aw, -45, 45)
        s.zref += clip(P.Z-s.zref, -0.3*DT, 0.3*DT)
        az = clip(130*(s.zref-pos[2])-20*vel[2], -6, 9)
        if q[ia-1] < 0.25: az = min(az, -20*vel[2]-10*(0.25-q[ia-1]))  # never lock the knee
        if el > T-.01: az = min(az, 0.)-3*clip((el-T+.01)/.03, 0, 1)  # late touchdown: come down to it
        # --- solve
        K = s.K; K[:] = 0; Js = m.J[s.st]; Jw = m.J[sw]
        K[:6, :18] = m.M[:6]; K[:6, 18:] = -Js[:, :6].T
        K[12, 3] = K[13, 4] = K[14, 5] = K[15, 2] = 1
        # legs in joint space through a damped inverse, so a straight knee never blows up the solution
        i0, iw = 6+6*s.st, 6+6*sw; rg = np.arange(6)
        def dinv(J, kq):
            l2 = 1e-6+(0.025*clip((.35-kq)/.3, 0, 1))**2
            return np.linalg.solve(J.T @ J+l2*np.eye(6), J.T)
        Ds = dinv(Js[:, i0:i0+6], q[ia-1]); Dw = dinv(Jw[:, iw:iw+6], q[6*sw+3])
        K[6:12, :6] = Ds @ Js[:, :6]; K[6+rg, i0+rg] = 1; K[16:22, :6] = Dw @ Jw[:, :6]; K[16+rg, iw+rg] = 1
        cw = tow(cop)
        K[22, 21] = 1; K[22, 20] = -cw[1]; K[23, 22] = 1; K[23, 20] = cw[0]
        rhs = np.zeros((24, 3)); rhs[:6, 0] = -m.h[:6]; vf = m.v[s.st]
        rhs[6:12, 0] = Ds @ (-m.b[s.st]-20*vf)
        rhs[12:15, 0] = aw; rhs[15, 0] = az; rhs[16:22, 0] = Dw @ -m.b[sw]; rhs[16:22, 1] = np.clip(Dw @ asw, -700, 700)
        kw = 6*sw+3
        if q[kw] < .2: K[19] = 0; K[19, 6+kw] = 1; rhs[19, 0] = 500*(.25-q[kw])-40*dq[kw]; rhs[19, 1] = 0
        rhs[14, 2] = 1.
        X = np.linalg.solve(K, rhs)
        # twisting moment of the stance foot is limited: give up trunk yaw acceleration for it
        x = X[:, 0]+X[:, 1]; lim = P.MU_Z*clip(x[20], 60., 700.); da = 0.
        if abs(x[23]) > lim and X[23, 2] > 0.05:
            da = clip((math.copysign(lim, x[23])-x[23])/X[23, 2], -90., 90.); X[:, 0] += da*X[:, 2]; x = X[:, 0]+X[:, 1]
        TT = m.M[6:] @ X[:18, :2]-Js[:, 6:].T @ X[18:, :2]
        TT[:, 0] += m.h[6:]+1.8*dq
        g = np.ones(12); kt = np.clip(1+s.th[:2], .4, 1.1); g[3], g[9] = 1/kt
        lm = 0.98*LIM/g; a0, a1 = TT[:, 0], TT[:, 1]; sc = 1.
        for i in np.nonzero(np.abs(a0+a1) > lm)[0]:
            if abs(a0[i]) < lm[i]: sc = min(sc, max(0.3, (math.copysign(lm[i], a1[i])-a0[i])/a1[i]))
        tau = a0+sc*a1
        # early in the step the old stance leg is unloaded: nothing special needed
        out = np.clip(tau*g, -LIM, LIM)
        s.sat = np.maximum(s.sat, np.abs(out)/LIM); s.mxw = max(s.mxw, abs(x[23])/max(x[20], 50))
        # --- observer: predicted base acceleration for the torque really given
        pk = float(np.max(np.abs(a0+a1)/LIM))
        if P.DBG and pk > 1.6 and s.nsat < 3:
            s.nsat += 1
            R3 = lambda v: [round(float(z), 2) for z in v]
            s.rec.append(['PK', t, s.st, round(el, 3), round(pk, 1), 'asw', R3(asw), 'aw', R3(aw), 'az', round(float(az), 1), 'da', round(float(da), 1), 'x', R3(x), 'q', R3(q), 'dq', R3(dq), 'tau', R3((a0+a1)/LIM), 'cond', float('%.3g' % np.linalg.cond(K)), 'cop', R3(cop), R3(tgt), R3(m.p[sw]-ps), con[0], con[1], 'rpy', R3(rotvec(Rt @ Rb.T)), R3(wb), 'X2', R3(X[18:, 2])])
        if P.DBG and t % 10 == 0:
            ye = wrap(yaw-s.psi); fe = toh(pr[:2]-m.p[sw][:2]); 
            s.rec.append(['T', round((t-s.t0)*DT, 3), s.st, round(el, 3)]+[round(float(z), 3) for z in (xih[0], want[0], coph[0], cop[0], toh(c[:2])[0], toh(m.vcom[:2])[0], tgt[0], fe[0], fe[1], pr[2]-m.p[sw][2], ye, sc, x[20]/m.m/G, x[23]/x[20], toh(pos[:2]-ps[:2])[0])]+[''.join('%x' % int(abs(z)*10) for z in out/LIM), con[0], con[1]])
        s.observe(t, el, vel, wb, out/g, out, con)
        s.dbg = [xih[0]-want[0], xih[1]-want[1], tgt[0], s.cops/s.copn]
        # slow imu part: the stance foot is flat
        if 0.08 < el < 0.24 and con[s.st] and t > 200:
            Rf = m.R[s.st]
            er_ = rotvec(Rf); s.fl = er_
            cy, sy = math.cos(yaw), math.sin(yaw)
            eb = np.array([cy*er_[0]+sy*er_[1], -sy*er_[0]+cy*er_[1]]); s.eb = eb
            s.bias = s.bias+np.clip(eb, -.1, .1)*DT/0.8
        return out
    def observe(s, t, el, vel, wb, out, raw, con):
        if not (con[s.st] and not con[1-s.st]) or el < 0.03:
            if s.v0 is not None and s.obs_n > 0: s.obs_end(vel, wb)
            return
        m = s.m; Js = m.J[s.st]; F = s.F; F[:] = 0
        F[:18, :18] = m.M; F[:18, 18:] = -Js.T; F[18:, :18] = Js
        rh = np.zeros((24, 4)); rh[6:18, 0] = out-1.8*s.dq0() ; rh[:18, 0] -= m.h; rh[18:, 0] = -m.b[s.st]
        kn = 9 if s.st else 3; rh[6+kn, 1] = raw[kn]; rh[2, 2] = -G*10
        cy, sy = math.cos(s.psi), math.sin(s.psi); rh[3, 3] = -sy*G*10; rh[4, 3] = cy*G*10
        X = np.linalg.solve(F, rh)
        if s.v0 is None:
            s.v0 = np.zeros(4); s.obs_n = 0; s.vb = []
        if len(s.vb) < 5: s.vb.append(np.r_[vel, wb]); s.obs_n = 0; return
        s.obs_n += 1
        s.sums[:4] += np.array([cy*X[0]+sy*X[1], X[2], cy*X[4]-sy*X[3]]).T*DT
        s.ve = getattr(s, 've', []); s.ve.append(np.r_[vel, wb]); s.ve = s.ve[-5:]
    def dq0(s): return s.m.inp[24:36]
    def obs_end(s, vel, wb): pass
    def finish(s, t, el, vel):
        m = s.m; sw = 1-s.st
        res = [9, 9, 9]
        if s.v0 is not None and s.obs_n > 50:
            a = sum(s.vb)/len(s.vb); b = sum(s.ve)/len(s.ve); d6 = b-a; cy, sy = math.cos(s.psi), math.sin(s.psi); dv = np.array([cy*d6[0]+sy*d6[1], d6[2], cy*d6[4]-sy*d6[3]])
            y = dv-s.sums[0]*(1+2/ s.obs_n); res = y
            s.learn(y, s.sums, t)
        d = m.p[sw]-s.ps
        if s.v > 0.6 and not s.first: s.dx = -0.01
        cc, ss = math.cos(s.psi), math.sin(s.psi)
        s.rec.append([s.st, t, round(el, 3), *[round(float(z), 3) for z in (cc*d[0]+ss*d[1], -ss*d[0]+cc*d[1], s.dbg[2], s.dbg[3], s.v, s.mxw, *res, *s.th, *s.bias, m.inp[2], s.dx, s.amin, s.kmin, wrap(math.atan2(m.R[s.st][1, 0], m.R[s.st][0, 0])-s.fy0))], ''.join('%x' % int(z*10) for z in s.sat)])
        s.ve = []
    def learn(s, y, S, t):
        H = np.zeros((3, 4)); H[:, s.st] = S[1]; H[:, 2] = S[2]; H[:, 3] = S[3]
        P0 = s.PP+np.diag([.025, .025, .18, .03])**2
        r = y-H @ s.th*0  # the model already contains the present estimate
        Sg = H @ P0 @ H.T+np.diag([.2, .06, .15])**2
        nis = r @ np.linalg.solve(Sg, r)
        Kk = P0 @ H.T @ np.linalg.inv(Sg)*min(1, 6/max(nis, 1e-9))
        s.th = s.th+Kk @ r; s.PP = P0-Kk @ H @ P0; s.PP = .5*(s.PP+s.PP.T)
        s.th[:2] = np.clip(s.th[:2], -.65, .08); s.th[2] = clip(s.th[2], -.1, 2.5); s.th[3] = clip(s.th[3], -.5, .5)
        p = s.m.par; m0 = s.par0[0]; dm = 10*s.th[2]; p[0] = m0+dm
        p[1] = 10*s.th[3]/p[0]; p[3] = (m0*s.par0[3]+dm*.2)/p[0]

def m_h(s): return clip(s.m.com[2], .7, .95)
