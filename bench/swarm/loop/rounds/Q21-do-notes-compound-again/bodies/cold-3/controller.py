"""DCM-stepping walker: stance legs realise a ground wrench by J^T, swing leg tracks a foot path by computed torque."""
import json, os
from math import sin, cos, sqrt, exp, atan2, asin, acos, pi, hypot
import numpy as np

P = dict(btau=0.12, dtoe=0.765, kfl=0.4, wkf=0.2, kh=0.005, tlim=0.95, wq=0.05, dbg=0, vtau=0.5, vki=0, ixx=1.3, iyy=1.2, izz=0.5, kwp=130., kwd=18., kwy=50., kwyd=12., wr=1.0, wy=0.3, wz=1.0, ws=0.1, wc=0.01, wmz=1e-6, fz0=150., reach=0.765,
         v=1.4, T=0.33, Tds=0.0, W=0.14, dmin=0.13, hipp=0.7, mzk=0.08, zd=0.84, zfast=0.07, clr=0.08, lean=0.03, hc=0.20,
         kpp=600, kdp=70, kpr=600., kdr=70., kpy=40., kdy=14, kz=120., kdz=18.,
         kpsw=550., kdsw=38., kcop=1.5, copx=0.02, mu=0.6, acc=0.9, yawrate=1.0, hipc=1.0, mzm=32., fzmin=150, cxlo=-0.05, cxhi=0.085, vkp=0.0)
_f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'params.json')
if os.path.exists(_f):
    P.update(json.load(open(_f)))
G = 9.81
TMAX = np.array([90, 140, 180, 180, 110, 80.] * 2)
QLO = np.radians([-25, -28, -75, -5, -45, -25.])
QHI = np.radians([25, 28, 55, 115, 45, 25.])
MT, MTH, MSH, MF = 31., 4.5, 3., 1.2
MTOT = MT + 2 * (MTH + MSH + MF)
L = 0.40
AXI = (2, 0, 1, 1, 1, 0)


def rx(a):
    c, s = cos(a), sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def ry(a):
    c, s = cos(a), sin(a); return np.array([[c, 0, s], [0, 1., 0], [-s, 0, c]])
def rz(a):
    c, s = cos(a), sin(a); return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.]])
RF = (rz, rx, ry, ry, ry, rx)
def crs(a, b):  # columns
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])
def clip(x, a, b):
    return a if x < a else b if x > b else x
def wrap(a):
    return (a + pi) % (2 * pi) - pi


def _mk():
    n = 400; u = np.linspace(0, 1, n + 1)
    k = [0, .10, .36, .60, .88, 1.0]; a = [0.35, 1, 1, -1, -1, -0.1]
    A = np.interp(u, k, a)
    # scale the braking part so that the final speed is zero, then the distance to one
    pos_ = np.maximum(A, 0).sum(); neg = np.maximum(-A, 0).sum()
    A = np.where(A < 0, A * pos_ / neg, A)
    V = np.concatenate([[0], np.cumsum((A[1:] + A[:-1]) / 2)]) / n
    X = np.concatenate([[0], np.cumsum((V[1:] + V[:-1]) / 2)]) / n
    return X / X[-1], V / X[-1], A / X[-1]
_X, _V, _A = _mk()
_G = (np.arange(40) + .5) / 40; _AG = np.interp(_G, np.linspace(0, 1, 401), _A)
def prof(u):
    i = u * 400; j = min(int(i), 399); f = i - j
    if u <= 0: return 0., 0., 0.
    if u >= 1: return 1., 0., 0.
    return _X[j] + f * (_X[j + 1] - _X[j]), _V[j] + f * (_V[j + 1] - _V[j]), _A[j] + f * (_A[j + 1] - _A[j])


class Leg:
    """forward kinematics, world axes, relative to pelvis origin"""
    def __init__(s, R, q, dq, sgn):
        A = np.empty((3, 6)); O = np.empty((3, 6))
        p = R @ np.array([0, sgn * 0.105, -0.06])
        s.hip = p
        M = R
        for j in range(6):
            A[:, j] = M[:, AXI[j]]
            O[:, j] = p
            M = M @ RF[j](q[j])
            if j == 2:
                c1 = p - M[:, 2] * L / 2; p = p - M[:, 2] * L
            elif j == 3:
                c2 = p - M[:, 2] * L / 2; p = p - M[:, 2] * L
        s.A, s.O, s.R, s.ank = A, O, M, p
        c3 = p + M @ np.array([0.035, 0, -0.03])
        s.c = (c1, c2, c3)
        s.dq = dq
        J1 = crs(A, c1[:, None] - O); J1[:, 3:] = 0
        J2 = crs(A, c2[:, None] - O); J2[:, 4:] = 0
        J3 = crs(A, c3[:, None] - O)
        s.Jc = (J1, J2, J3)
        s.mc = MTH * c1 + MSH * c2 + MF * c3
        s.mv = MTH * (J1 @ dq) + MSH * (J2 @ dq) + MF * (J3 @ dq)

    def bias(s, w, vp):
        """accelerations at zero qdd: of the 3 link coms, the ankle and the foot's angular one (pelvis origin acc = 0)"""
        def x(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
        def ad(a, b): return (a[0]+b[0], a[1]+b[1], a[2]+b[2])
        A = s.A.T.tolist(); O = s.O.T.tolist(); dq = s.dq.tolist()
        w = tuple(w); al = (0., 0., 0.); o = (0., 0., 0.); a = (0., 0., 0.); out = []
        def pt(p):
            r = (p[0]-o[0], p[1]-o[1], p[2]-o[2])
            return ad(a, ad(x(al, r), x(w, x(w, r))))
        cs = {2: s.c[0].tolist(), 3: s.c[1].tolist(), 5: s.c[2].tolist()}
        for j in range(6):
            a2 = pt(O[j]); o = O[j]; a = a2
            wj = (A[j][0]*dq[j], A[j][1]*dq[j], A[j][2]*dq[j])
            al = ad(al, x(w, wj)); w = ad(w, wj)
            if j in cs: out.append(pt(cs[j]))
        return out, a, al, w, pt

    def jac(s, pt):
        return crs(s.A, pt[:, None] - s.O)

    def mass(s):
        J1, J2, J3 = s.Jc
        M = MTH * J1.T @ J1 + MSH * J2.T @ J2 + MF * J3.T @ J3
        A1 = s.A.copy(); A1[:, 3:] = 0
        A2 = s.A.copy(); A2[:, 4:] = 0
        M += 0.06 * A1.T @ A1 + 0.04 * A2.T @ A2 + 0.006 * s.A.T @ s.A
        M[np.arange(6), np.arange(6)] += 0.08
        return M

    def grav(s):
        J1, J2, J3 = s.Jc
        return G * (MTH * J1[2] + MSH * J2[2] + MF * J3[2])


def ik(R, hip, ank, Rf):
    r = Rf.T @ (hip - ank)
    d = sqrt(r @ r)
    if d > 0.788:
        r = r * (0.788 / d); d = 0.788
    d = max(d, 0.35)
    kn = pi - acos(clip((2 * L * L - d * d) / (2 * L * L), -1, 1))
    al = kn / 2
    ar = atan2(r[1], r[2])
    ap = -atan2(r[0], sqrt(r[1] ** 2 + r[2] ** 2)) - al
    M = R.T @ Rf @ rx(-ar) @ ry(-(kn + ap))
    h0 = atan2(-M[0, 1], M[1, 1])
    h1 = asin(clip(M[2, 1], -1, 1))
    h2 = atan2(-M[2, 0], M[2, 2])
    return np.array([h0, h1, h2, kn, ap, ar])


JN = [a + '_' + b for a in ('l', 'r') for b in ('hip_yaw', 'hip_roll', 'hip_pitch', 'knee', 'ankle_pitch', 'ankle_roll')]
def _get(d, stem):
    """value whose key starts with stem, brought to SI by its unit suffix"""
    for k, v in d.items():
        if k == stem or k.startswith(stem + '_'):
            u = k[len(stem) + 1:]
            c = {'deg': pi / 180, 'dps': pi / 180, 'mm': .001, 'cm': .01, 'mmps': .001, 'cmps': .01}.get(u, 1.)
            return [x * c for x in v] if isinstance(v, (list, tuple)) else v * c
    raise KeyError(stem)
def translate(m):
    """the nested message of the newer firmware -> the documented flat state"""
    im, od, jo = m['imu'], m['odom'], m['joints']
    g = _get(im, 'gyro'); v = _get(od, 'v')
    return dict(t=m.get('seq', 0), x=_get(od, 'x'), y=_get(od, 'y'), z=_get(od, 'z'), vx=v[0], vy=v[1], vz=v[2],
                roll=_get(im, 'roll'), pitch=_get(im, 'pitch'), yaw=_get(im, 'yaw'), wx=g[0], wy=g[1], wz=g[2],
                q=[_get(jo[n], 'pos') for n in JN], dq=[_get(jo[n], 'vel') for n in JN],
                contact=[int(m['feet']['left']), int(m['feet']['right'])], goal=list(m['nav']['waypoint']),
                status='ok' if str(m['state']).lower() == 'ok' else 'down')


class Controller:
    def __init__(s):
        s.note = []; s.bp = s.br = 0.
        s.cmd = np.zeros(12)
        s.reset()
        s.lastgoal = None

    def reset(s):
        s.toe = False; s.mode = 'init'; s.tm = 0.; s.v = np.zeros(2); s.yd = None; s.est = None; s.mi = 0.; s.vi = 0.; s.va = 0.
        s.tau = np.zeros(12); s.steps = 0; s.tleg = np.zeros(3)

    def act(s, st):
        if 'status' not in st:
            st = translate(st)
        if st['status'] != 'ok':
            s.reset(); s.note = ['down']
            return [0.0] * 12
        try:
            return s.step(st)
        except Exception as e:
            s.note = ['err ' + repr(e)[:80]]
            return list(s.cmd)

    def step(s, st):
        dt = 0.002
        q = np.array(st['q'], float); dq = np.array(st['dq'], float)
        roll, pitch, yaw = st['roll'], st['pitch'], st['yaw']
        pos = np.array([st['x'], st['y'], st['z']], float); vel = np.array([st['vx'], st['vy'], st['vz']], float)
        if s.est is None or hypot(pos[0] - s.est[0], pos[1] - s.est[1]) > 0.3:
            s.est = pos.copy(); s.vf = vel.copy()
        s.vf += 0.3 * (vel - s.vf)
        s.est = s.est + vel * dt; s.est += 0.1 * (pos - s.est)
        pos = s.est; vel = s.vf
        roll -= s.br; pitch -= s.bp      # attitude bias, learnt from the stance foot lying flat on the floor
        R = rz(yaw) @ ry(pitch) @ rx(roll)
        w = R @ np.array([st['wx'], st['wy'], st['wz']], float)
        legs = [Leg(R, q[:6], dq[:6], 1), Leg(R, q[6:], dq[6:], -1)]
        ct = R[:, 2] * P['hc']
        com = (MT * ct + legs[0].mc + legs[1].mc) / MTOT
        vcom = vel + np.array([w[1] * com[2] - w[2] * com[1], w[2] * com[0] - w[0] * com[2], 0]) + (legs[0].mv + legs[1].mv) / MTOT
        # --- goal and heading
        gx, gy = st['goal'][0] - pos[0], st['goal'][1] - pos[1]
        s.gd = hypot(gx, gy)
        gdir = atan2(gy, gx)
        if s.yd is None:
            s.yd = yaw
        e = wrap(gdir - s.yd)
        s.yd = wrap(s.yd + clip(3 * e, -P['yawrate'], P['yawrate']) * dt)
        herr = wrap(gdir - yaw)
        vt = P['v'] * clip(1.15 - abs(herr) * 0.9, 0.35, 1.0)
        spd = s.v[0]
        spd = min(spd + P['acc'] * dt, vt) if spd < vt else max(spd - 2 * dt, vt)
        if s.mode == 'init':
            spd = 0.
        s.v[0] = spd
        gl = clip(e, -0.5, 0.5)
        dv = np.array([cos(s.yd + gl), sin(s.yd + gl)])
        s.va = getattr(s, 'va', 0.) if s.mode == 'walk' else 0.
        s.va += (float(vel[:2] @ dv) - s.va) * dt / P['vtau']
        s.vi = clip((s.vi if s.mode == 'walk' else 0.) + (P['vki'] * (spd - s.va) if spd >= vt - .02 else 0.) * dt, -.2, .25)
        sc = max(0., spd + s.vi)
        vd = np.array([sc * cos(gl), sc * sin(gl)])
        cd, sd = cos(s.yd), sin(s.yd); H = np.array([[cd, sd], [-sd, cd]])  # world->heading
        feet = [l.ank + l.R @ np.array([0, 0, -0.06]) for l in legs]
        i = None
        if s.mode == 'walk' and .06 < s.tm < .26 and not s.toe and st['contact'][s.sp]: i = s.sp
        elif s.mode == 'init' and .1 < s.tm and st['contact'][0] and st['contact'][1]: i = 0
        if i is not None:
            n_ = legs[i].R[:, 2]; cyw, syw = cos(yaw), sin(yaw)
            s.bp = clip(s.bp + clip(cyw * n_[0] + syw * n_[1], -.12, .12) * dt / P['btau'], -.3, .3)
            s.br = clip(s.br - clip(-syw * n_[0] + cyw * n_[1], -.12, .12) * dt / P['btau'], -.3, .3)
        fh = [H @ f[:2] for f in feet]  # rel. pelvis, heading frame
        low = [f[2] + min(0., .15 * l.R[2, 0], -.08 * l.R[2, 0]) for f, l in zip(feet, legs)]   # lowest point of each sole
        gz = min(low); s.low = low
        zc = clip(com[2] - gz, 0.6, 1.1)
        om = sqrt(G / zc)
        ch = H @ com[:2]; vh = H @ vcom[:2]
        xi = ch + vh / om
        T = P['T']
        E = exp(om * T)
        con = st['contact']
        s.tm += dt
        t = s.tm
        cx = [P['copx']] * 2; cy = [0., 0.]
        # --- state machine
        if s.mode == 'init':
            wl = 0.5
            if t > 0.25:
                wl = 0.9
                rel = xi[1] - fh[1][1]
                if rel < P['W'] / (1 + E) + 0.015 or t > 0.9:
                    s.lift(0, legs, pos, feet)
            wt = [wl, 1 - wl]
        if s.mode == 'walk':
            sw = s.sw; sp = 1 - sw
            if (t > 0.6 * T and con[sw]) or t > T + 0.2:
                s.lift(sp, legs, pos, feet)
                sw = s.sw; sp = 1 - sw; t = s.tm
            a = 1.
            wt = [0, 0]; wt[sp] = a if s.steps > 1 else 1.; wt[sw] = 1 - wt[sp]
        # --- balance
        sg = 0.
        if s.mode == 'walk':
            sg = 1. if s.sp == 0 else -1.   # +1 stance is left: xi lies to its right
            Ts = T - 0.01
            def dd(t_):
                g_ = np.maximum(_G, clip(t_ / Ts, 0, 1)); a_ = _AG * np.exp(om * T * (1 - _G)) * (_G >= t_ / Ts)
                return om * T * P['kh'] / Ts ** 2 * float(a_.sum()) / len(_G)
            Dn = np.array([2 * vd[0] * T, 2 * vd[1] * T])
            d0 = dd(0.) * Dn; s.dnow = dd(t) * Dn
            bx = (vd[0] * T - d0[0]) / (E - 1); by = (vd[1] * T - d0[1]) / (E - 1) - sg * P['W'] / (1 + E)
            s.bvy = (vd[1] * T - d0[1]) / (E - 1)
            xend = np.array([vd[0] * T + bx, vd[1] * T + s.bvy + sg * P['W'] / (1 + E) - sg * P['W']])
            tr = min(t, T)
            f = fh[sp]
            er_ = exp(-om * (T - tr))
            ex = xi[0] - f[0] - P['copx'] - (xend[0] - s.dnow[0]) * er_
            ey = xi[1] - f[1] - (xend[1] - s.dnow[1]) * er_
            cx[sp] = clip(P['copx'] + P['kcop'] * ex, P['cxlo'], P['cxhi'])
            cy[sp] = clip(P['kcop'] * ey, -0.04, 0.04)
            cx[sw] = 0.09
            if s.toe: cx[sp] = 0.13
        cops = [legs[i].ank + legs[i].R @ np.array([cx[i], cy[i], -0.06]) for i in (0, 1)]
        r = wt[0] * cops[0] + wt[1] * cops[1] - com
        zdes = P['zd'] - P['zfast'] * max(0, spd - 1)
        zz = -gz if min(con[0], con[1]) == 0 else -0.5 * (low[0] + low[1])
        s.mi = clip(s.mi + (zdes - zz) * 6 * dt, -2, 5)
        Fz = MTOT * (G + s.mi + P['kz'] * clip(zdes - zz, -.08, .08) - P['kdz'] * vel[2])
        Fz = clip(Fz, P['fzmin'], 1100.)
        cyw, syw = cos(yaw), sin(yaw)
        Mp = P['kpp'] * (P['lean'] * min(1, spd) - pitch) - P['kdp'] * (-syw * w[0] + cyw * w[1])
        Mr = P['kpr'] * (0 - roll) - P['kdr'] * (cyw * w[0] + syw * w[1])
        Mp = clip(Mp, -160, 160); Mr = clip(Mr, -120, 120)
        M = np.array([cyw * Mr - syw * Mp, syw * Mr + cyw * Mp, 0.])
        M[:2] += P['hipp'] * s.tleg[:2]
        rzz = min(r[2], -0.5)
        Fx = (M[1] + r[0] * Fz) / rzz
        Fy = (r[1] * Fz - M[0]) / rzz
        fm = hypot(Fx, Fy); lim = P['mu'] * Fz
        if fm > lim:
            Fx *= lim / fm; Fy *= lim / fm
        F = np.array([Fx, Fy, Fz])
        Mz = P['kpy'] * clip(wrap(s.yd - yaw), -.4, .4) + P['kdy'] * (0 - w[2]) + P['hipc'] * s.tleg[2]
        mzm = P['mzk'] * Fz * sqrt(max(0.1, 1 - (Fx * Fx + Fy * Fy) / (0.8 * Fz) ** 2))
        Mz = clip(Mz - (r[0] * Fy - r[1] * Fx), -mzm, mzm)
        tau = np.zeros(12)
        for i in (0, 1):
            if wt[i] > 0:
                J = legs[i].jac(cops[i])
                tau[6 * i:6 * i + 6] = -wt[i] * (J.T @ F + legs[i].A[2] * Mz) + 1.8 * dq[6 * i:6 * i + 6]
        if s.mode == 'walk':
            tau = s.wbc(legs, q, dq, R, w, pos, vel, t, T, xi, om, fh, feet, bx, vd, E, sg, cx, cy, zz, zdes, roll, pitch, yaw, spd, H)
            Fx, Fy, Fz = s.f[:3]; Mz = s.f[5]
        # --- swing leg
        s.tleg *= 0
        if False:
            lg = legs[sw]
            rem = max(T - t, 0.)
            cop = fh[sp] + np.array([cx[sp], cy[sp]])
            xe = cop + (xi - cop) * exp(om * rem)
            tx = xe[0] - bx - P['copx']; ty = xe[1] - vd[1] * T / (E - 1) - sg * P['W'] / (1 + E)
            d = (ty - fh[sp][1]) * -sg
            ty = fh[sp][1] - sg * clip(d, P['dmin'], 0.50)
            tx = clip(tx, fh[sp][0] - 0.75, fh[sp][0] + 1.0)
            tgt = H.T @ np.array([tx, ty]) + pos[:2]
            if s.tgt is None: s.tgt = tgt
            s.tgt = s.tgt + 0.12 * (tgt - s.tgt)
            Ts = T - P['Tds'] - 0.01
            u = clip((t - P['Tds']) / Ts, 0, 1)
            S, dS, ddS = prof(u); dS /= Ts; ddS /= Ts ** 2
            D = s.tgt - s.p0[:2]
            pd = np.zeros(3); vdw = np.zeros(3); ad = np.zeros(3)
            pd[:2] = s.p0[:2] + D * S; vdw[:2] = D * dS; ad[:2] = D * ddS
            gzw = pos[2] + feet[sp][2]
            z0 = s.p0[2]
            c = P['clr']; b = 8 * u * u * (1 - u) ** 2 + 3.375 * u * (1 - u) ** 2
            pd[2] = z0 + (gzw - z0) * S + c * b
            vdw[2] = (gzw - z0) * dS + c * (16 * u * (1 - u) * (1 - 2 * u) + 3.375 * (1 - u) * (1 - 3 * u)) / Ts
            ad[2] = c * (16 * (1 - 6 * u + 6 * u * u) + 3.375 * (6 * u - 4)) / Ts ** 2 if 0 < u < 1 else 0
            if t > T - 0.02:
                pd[2] -= 0.4 * (t - T + 0.02); vdw[2] = -0.4
            fp = s.fp0 * (1 - S)
            Rf = rz(s.fy0 + wrap(s.yd - s.fy0) * S) @ ry(fp)
            sole = pd - pos
            ank = sole + Rf @ np.array([0, 0, 0.06])
            hv = ank - lg.hip; dz = hv[2]; hh = hypot(hv[0], hv[1]); hm = sqrt(max(0.77 ** 2 - dz * dz, 0.0025))
            if hh > hm:
                ank = np.array([lg.hip[0] + hv[0] * hm / hh, lg.hip[1] + hv[1] * hm / hh, ank[2]])
            qd = np.clip(ik(R, lg.hip, ank, Rf), QLO + .02, QHI - .02)
            Js = np.vstack([lg.jac(lg.ank), lg.A])
            vr = np.array([*(vdw - vel - crs(w, lg.ank)), -w[0] - syw * -s.fp0 * dS, -w[1] + cyw * -s.fp0 * dS, -w[2]])
            JJ = Js @ Js.T; JJ[np.arange(6), np.arange(6)] += 4e-3
            rhs = np.linalg.solve(JJ, np.array([vr, [*ad, 0, 0, 0]]).T)
            dqd, ddq = (Js.T @ rhs).T
            dqd = np.clip(dqd, -14, 14); ddq = np.clip(ddq, -150, 150)
            qq = q[6 * sw:6 * sw + 6]; dd = dq[6 * sw:6 * sw + 6]
            acc = ddq + P['kpsw'] * (qd - qq) + P['kdsw'] * (dqd - dd)
            ts = lg.mass() @ acc
            tg = ts + lg.grav() + 1.8 * dd
            k = 1 - wt[sw]
            tau[6 * sw:6 * sw + 6] += k * tg
            J1, J2, J3 = lg.Jc
            h = MTH * crs(lg.c[0] - com, J1 @ acc) + MSH * crs(lg.c[1] - com, J2 @ acc) + MF * crs(lg.c[2] - com, J3 @ acc)
            s.tleg = np.clip(k * h, -120, 120)
            s.qe = float(np.abs(qd - qq).max())
        s.cmd = np.clip(tau / TMAX, -1, 1)
        if P['dbg'] and s.mode == 'walk':
            s.k = getattr(s, 'k', 0) + 1
            if s.k % 5 == 0:
                s.buf = (getattr(s, 'buf', []) + ['%d %.3f z%.3f vz%.2f F%d/%d/%d ty%d kn%.2f/%.2f zf%.3f qe%.2f u%.2f/%.2f c%d%d %s' % (s.sw, t, pos[2], vel[2], Fx, Fy, Fz, s.f[4], q[6*s.sp+3], q[6*s.sw+3], feet[s.sw][2] + pos[2], getattr(s, 'qe', 0), np.abs(s.cmd[6*s.sp:6*s.sp+6]).max(), np.abs(s.cmd[6*s.sw:6*s.sw+6]).max(), con[0], con[1], s.act_)])[-10:]
        s.note = [s.mode[0], getattr(s, 'sw', -1), round(t, 3)] + [round(float(x), 3) for x in
                  (*xi, *fh[0], *fh[1], *vh, spd, s.vi, Fx, Fy, Fz, Mp, Mr, cx[getattr(s, 'sp', 0)], getattr(s, 'qe', 0), gz + pos[2], wrap(s.yd - yaw), Mz)] + [getattr(s, 'act_', ''), round(s.bp, 3), round(s.br, 3)] + ([' | '.join(getattr(s, 'buf', []))] if P['dbg'] else [])
        return s.cmd.tolist()

    def wbc(s, legs, q, dq, R, w, pos, vel, t, T, xi, om, fh, feet, bx, vd, E, sg, cx, cy, zz, zdes, roll, pitch, yaw, spd, H):
        sw, sp = s.sw, s.sp
        lg, ls = legs[sw], legs[sp]
        # swing target
        rem = max(T - t, 0.)
        cop = fh[sp] + np.array([cx[sp], cy[sp]])
        xe = cop + (xi - cop) * exp(om * rem) + s.dnow
        tx = xe[0] - bx - P['copx']; ty = xe[1] - s.bvy - sg * P['W'] / (1 + E)
        ty = fh[sp][1] - sg * clip((ty - fh[sp][1]) * -sg, P['dmin'], 0.72)
        tx = clip(tx, fh[sp][0] - 0.75, fh[sp][0] + 1.0)
        tgt = H.T @ np.array([tx, ty]) + pos[:2]
        if s.tgt is None: s.tgt = tgt
        s.tgt = s.tgt + 0.12 * (tgt - s.tgt)
        Ts = T - 0.01
        u = clip(t / Ts, 0, 1)
        S, dS, ddS = prof(u); dS /= Ts; ddS /= Ts ** 2
        D = np.array([*(s.tgt - s.p0[:2]), 0.])
        gzw = pos[2] + s.low[sp]
        c = P['clr']; b = 9.6 * u * u * (1 - u) ** 2 + 2.7 * u * (1 - u) ** 2
        D[2] = gzw - s.p0[2]
        pd = s.p0 + D * S; vdw = D * dS; ad = D * ddS
        pd[2] += c * b
        vdw[2] += c * (19.2 * u * (1 - u) * (1 - 2 * u) + 2.7 * (1 - u) * (1 - 3 * u)) / Ts
        if u < 1: ad[2] += c * (19.2 * (1 - 6 * u + 6 * u * u) + 2.7 * (6 * u - 4)) / Ts ** 2
        if t > T - 0.02:
            pd[2] -= 0.4 * (t - T + 0.02); vdw[2] = -0.4
        fp = s.fp0 * (1 - S)
        fy = s.fy0 + wrap(s.yd - s.fy0) * S
        Rf = rz(fy) @ ry(fp)
        ank = pd - pos + Rf @ np.array([0, 0, 0.06])
        hv = ank - lg.hip; dz = hv[2]; hh = hypot(hv[0], hv[1]); hm = sqrt(max(P['reach'] ** 2 - dz * dz, 0.0025))
        if hh > hm:
            ank[:2] = lg.hip[:2] + hv[:2] * hm / hh
        # dynamics about the pelvis origin; order: base lin 3, base ang 3, stance leg 6, swing leg 6
        N = 18
        M = np.zeros((N, N)); h = np.zeros(N)
        def body(m, c, I, Jv, Jw, ab):
            nonlocal M, h
            M += m * Jv.T @ Jv
            if Jw is not None: M += I * Jw.T @ Jw
            h += Jv.T @ (m * (ab + np.array([0, 0, G])))
        def base(c):
            J = np.zeros((3, N)); J[0, 0] = J[1, 1] = J[2, 2] = 1
            J[:, 3:6] = [[0, c[2], -c[1]], [-c[2], 0, c[0]], [c[1], -c[0], 0]]
            return J
        ct = R[:, 2] * P['hc']
        body(MT, ct, 0, base(ct), None, crs(w, crs(w, ct)))
        Ib = R @ np.diag([P['ixx'], P['iyy'], P['izz']]) @ R.T
        M[3:6, 3:6] += Ib; h[3:6] += crs(w, Ib @ w)
        bi = []
        for k, l in ((6, ls), (12, lg)):
            out, aa, al, wf, pt = l.bias(w, None)
            bi.append((np.array(aa), np.array(al), np.array(wf)))
            for i, (m, I) in enumerate(((MTH, .06), (MSH, .04), (MF, .006))):
                Jv = base(l.c[i]); Jv[:, k:k + 6] = l.Jc[i]
                Jw = np.zeros((3, N)); Jw[0, 3] = Jw[1, 4] = Jw[2, 5] = 1
                nj = (3, 4, 6)[i]; Jw[:, k:k + nj] = l.A[:, :nj]
                body(m, l.c[i], I, Jv, Jw, np.array(out[i]))
        M[np.arange(6, N), np.arange(6, N)] += 0.08
        qd_ = np.concatenate([vel, w, dq[6 * sp:6 * sp + 6], dq[6 * sw:6 * sw + 6]])
        # contact point: under the ankle; axes: foot yaw
        cp = ls.ank + ls.R @ np.array([0, 0, -0.06])
        def full(l, k, p):
            J = np.zeros((6, N)); J[:3] = base(p); J[3, 3] = J[4, 4] = J[5, 5] = 1
            J[:3, k:k + 6] = l.jac(p); J[3:, k:k + 6] = l.A
            return J
        ex_ = ls.ank - ls.hip
        if not s.toe and t > 0.5 * T and sqrt(ex_ @ ex_) > P['dtoe'] and ex_[0] * cos(yaw) + ex_[1] * sin(yaw) < -0.12:
            s.toe = True
        Jc = full(ls, 6, cp)
        toe = ls.ank + ls.R @ np.array([0.14, 0, -0.06]) if s.toe else cp
        Jk = full(ls, 6, toe) if s.toe else Jc
        aa, al, wf = bi[0]; rr = toe - ls.ank
        ac0 = np.array([*(aa + crs(al, rr) + crs(wf, crs(wf, rr))), *al])
        fys = atan2(ls.R[1, 0], ls.R[0, 0]); cf, sf = cos(fys), sin(fys)
        Rc = np.zeros((6, 6)); Rc[0, 0] = Rc[1, 1] = Rc[3, 3] = Rc[4, 4] = cf; Rc[0, 1] = Rc[3, 4] = -sf; Rc[1, 0] = Rc[4, 3] = sf; Rc[2, 2] = Rc[5, 5] = 1
        Jcf = Jc.T @ Rc     # generalised force of a wrench given in foot axes
        Js = full(lg, 12, lg.ank)
        aa, al, wf = bi[1]
        vs = Js @ qd_
        rows = []; rhs = []
        def add(Aq, Af, b, wt):
            r = np.zeros((len(b), N + 6))
            if Aq is not None: r[:, :N] = Aq
            if Af is not None: r[:, N:] = Af
            wt = np.sqrt(np.asarray(wt, float)).reshape(-1, 1) if np.ndim(wt) else sqrt(wt)
            rows.append(r * wt); rhs.append((np.asarray(b, float).reshape(-1, 1) * wt).ravel())
        add(M[:6], -Jcf[:6], -h[:6], 30.)
        bk = -ac0 - 20 * (Jk @ qd_) * np.array([1, 1, 1, .5, .5, 1])
        add(Rc.T @ Jk, None, Rc.T @ bk, [30, 30, 30, 30, 1e-4 if s.toe else 30, 30])
        cyw, syw = cos(yaw), sin(yaw)
        ep = P['lean'] * min(1, spd) - pitch; er = -roll
        kp, kd = P['kwp'], P['kwd']
        wl = np.array([cyw * w[0] + syw * w[1], -syw * w[0] + cyw * w[1]])
        ar = clip(kp * er - kd * wl[0], -60, 60); ap = clip(kp * ep - kd * wl[1], -60, 60)
        az = clip(P['kwy'] * clip(wrap(s.yd - yaw), -.5, .5) - P['kwyd'] * w[2], -40, 40)
        X = np.zeros((3, N)); X[0, 3] = X[1, 4] = X[2, 5] = 1
        add(X, None, [cyw * ar - syw * ap, syw * ar + cyw * ap, az], [P['wr'], P['wr'], P['wy']])
        X = np.zeros((1, N)); X[0, 2] = 1
        add(X, None, [clip(s.mi + P['kz'] * clip(zdes - zz, -.08, .08) - P['kdz'] * vel[2], -7, 12)], P['wz'])
        # swing foot
        Re = Rf @ lg.R.T
        er3 = 0.5 * np.array([Re[2, 1] - Re[1, 2], Re[0, 2] - Re[2, 0], Re[1, 0] - Re[0, 1]])
        wd = np.array([syw * s.fp0 * dS, -cyw * s.fp0 * dS, wrap(s.yd - s.fy0) * dS])
        asw = np.array([*(ad + P['kpsw'] * (ank - lg.ank) + P['kdsw'] * (vdw - vs[:3]) - aa), *(700 * er3 + 45 * (wd - vs[3:]) - al)])
        n = sqrt(asw[:3] @ asw[:3])
        if n > 160: asw[:3] *= 160 / n
        asw[3:] = np.clip(asw[3:], -400, 400)
        add(Js, None, asw, [P['ws']] * 3 + [0.02] * 3)
        # regularisation, joint limits
        qs = q[6 * sw:6 * sw + 6]
        X = np.zeros((12, N)); X[np.arange(12), np.arange(6, 18)] = 1
        b = np.zeros(12); ww = np.full(12, 2e-4)
        for i, (qq, dd) in enumerate(zip([*q[6 * sp:6 * sp + 6], *qs], [*dq[6 * sp:6 * sp + 6], *dq[6 * sw:6 * sw + 6]])):
            j = i % 6; lo, hi = QLO[j] + .03, QHI[j] - .03
            if j == 3: lo = 0.05 if i < 6 or u > .7 else P['kfl']
            if qq + .03 * dd < lo: b[i] = 500 * (lo - qq) - 40 * dd; ww[i] = (P['wkf'] if j == 3 and u <= .7 else .02) if i > 5 else .002
            elif qq + .03 * dd > hi: b[i] = 500 * (hi - qq) - 40 * dd; ww[i] = .02 if i > 5 else .002
        add(X, None, b, ww)
        # wrench: wanted cop, then limits by a small active set
        cxs, cys = cx[sp], cy[sp]
        if s.toe: cxs = .135
        Z = np.zeros((2, 6)); Z[0, 4] = 1; Z[0, 2] = cxs; Z[1, 3] = 1; Z[1, 2] = -cys
        add(None, Z, [0, 0], [P['wc'], P['wc']])
        A0 = np.vstack(rows); b0 = np.concatenate(rhs)
        AtA = A0.T @ A0; Atb = A0.T @ b0
        AtA[np.arange(N, N + 6), np.arange(N, N + 6)] += np.array([1e-6, 1e-6, 1e-8, 1e-6, 1e-6, P['wmz']])
        act = {}
        mu = P['mu']; mz = P['mzk']; cc = 3.; seen = 0
        lims = (('x', 0, -mu, mu), ('y', 1, -mu * .7, mu * .7), ('t', 5, -mz, mz), ('r', 3, -.045, .045), ('p', 4, -.145 if s.toe else -.13, -.12 if s.toe else .06))
        TA = np.hstack([M[6:], -Jcf[6:]]); t0 = h[6:] + 1.8 * qd_[6:]
        TL = P['tlim'] * np.concatenate([TMAX[:6], TMAX[:6]])
        for it in range(12):
            x = np.linalg.solve(AtA, Atb)
            f = x[N:]; ch = False
            if it == 11: break
            for nm in list(act):          # release a limit that no longer pushes
                r, k, sg_ = act[nm]
                if (r @ x - k) * sg_ < -1e-7 and seen < 6:
                    AtA -= cc * np.outer(r, r); Atb -= cc * k * r; del act[nm]; ch = True; seen += 1
            fz = f[2]; viol = []
            if 'z' not in act:
                if fz < P['fz0'] - .5: viol.append((1e3, 'z', None, P['fz0'], -1))
                elif fz > 1200.5: viol.append((1e3, 'z', None, 1200., 1))
            fzc = clip(fz, P['fz0'], 1200)
            for nm, i, lo, hi in lims:
                if nm in act: continue
                if f[i] > hi * fzc + .3: viol.append(((f[i] / fzc - hi) / hi, nm, i, hi, 1))
                elif f[i] < lo * fzc - .3: viol.append(((f[i] / fzc - lo) / lo, nm, i, lo, -1))
            viol.sort(key=lambda v: -v[0])
            tq = TA @ x + t0
            for i in np.nonzero(np.abs(tq) > TL + 1.5)[0]:
                nm = 'q%d' % i
                if nm not in act:
                    sg_ = 1 if tq[i] > 0 else -1
                    c1 = sqrt(P['wq'] / cc); r = TA[i] * c1; k = (sg_ * TL[i] - t0[i]) * c1
                    act[nm] = (r, k, sg_); AtA += cc * np.outer(r, r); Atb += cc * k * r; ch = True
            for _, nm, i, v, sg_ in viol[:1 if it < 3 else 3]:
                r = np.zeros(N + 6)
                if i is None: r[N + 2] = 1; k = v
                else: r[N + i] = 1; r[N + 2] = -v; k = 0.
                act[nm] = (r, k, sg_); AtA += cc * np.outer(r, r); Atb += cc * k * r; ch = True
            if not ch: break
        s.f = f; s.act_ = ('T' if s.toe else '') + ''.join(act)
        tj = M[6:] @ x[:N] + h[6:] - Jcf[6:] @ f + 1.8 * qd_[6:]
        tau = np.zeros(12)
        tau[6 * sp:6 * sp + 6] = tj[:6]; tau[6 * sw:6 * sw + 6] = tj[6:]
        s.qe = float(sqrt(((ank - lg.ank) ** 2).sum()))
        return tau

    def lift(s, i, legs, pos, feet):
        s.mode = 'walk'; s.toe = False; s.sw = i; s.sp = 1 - i; s.tm = 0.; s.steps += 1; s.tgt = None
        s.p0 = feet[i] + pos
        Rf = legs[i].R
        s.fy0 = atan2(Rf[1, 0], Rf[0, 0]); s.fp0 = clip(asin(clip(-Rf[2, 0], -1, 1)), -.6, .8)
