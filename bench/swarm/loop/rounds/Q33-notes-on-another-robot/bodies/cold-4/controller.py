import math
from math import sin, cos, atan2, sqrt, exp, acos

G = 9.81
UMAX = (60., 95., 240., 240., 190., 120.)
QLO = [math.radians(a) for a in (-15, -45, -5, -75, -28, -25)]
QHI = [math.radians(a) for a in (15, 45, 115, 55, 28, 25)]
L1, L2 = 0.48, 0.36
HIPZ, HIPY = -0.05, 0.105
ANK = 0.06


def clip(a, lo, hi):
    return lo if a < lo else hi if a > hi else a


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def rpy(r, p, y):
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    return (cy*cp, cy*sp*sr - sy*cr, cy*sp*cr + sy*sr,
            sy*cp, sy*sp*sr + cy*cr, sy*sp*cr - cy*sr,
            -sp, cp*sr, cp*cr)


def mm(a, b):
    return (a[0]*b[0]+a[1]*b[3]+a[2]*b[6], a[0]*b[1]+a[1]*b[4]+a[2]*b[7], a[0]*b[2]+a[1]*b[5]+a[2]*b[8],
            a[3]*b[0]+a[4]*b[3]+a[5]*b[6], a[3]*b[1]+a[4]*b[4]+a[5]*b[7], a[3]*b[2]+a[4]*b[5]+a[5]*b[8],
            a[6]*b[0]+a[7]*b[3]+a[8]*b[6], a[6]*b[1]+a[7]*b[4]+a[8]*b[7], a[6]*b[2]+a[7]*b[5]+a[8]*b[8])


def mv(a, v):
    return (a[0]*v[0]+a[1]*v[1]+a[2]*v[2], a[3]*v[0]+a[4]*v[1]+a[5]*v[2], a[6]*v[0]+a[7]*v[1]+a[8]*v[2])


def mtv(a, v):
    return (a[0]*v[0]+a[3]*v[1]+a[6]*v[2], a[1]*v[0]+a[4]*v[1]+a[7]*v[2], a[2]*v[0]+a[5]*v[1]+a[8]*v[2])


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def rx(a):
    c, s = cos(a), sin(a)
    return (1., 0., 0., 0., c, -s, 0., s, c)


def ry(a):
    c, s = cos(a), sin(a)
    return (c, 0., s, 0., 1., 0., -s, 0., c)


def rz(a):
    c, s = cos(a), sin(a)
    return (c, -s, 0., s, c, 0., 0., 0., 1.)


def leg_fk(R, q, side):
    """side 0 right, 1 left; positions relative to the pelvis, world axes.
    -> joint positions and axes in q order, foot rotation, ankle position"""
    hy = HIPY if side else -HIPY
    hip = mv(R, (0., hy, HIPZ))
    A = mm(R, rz(q[5]))
    a5 = (R[2], R[5], R[8])
    a4 = (A[0], A[3], A[6])
    B = mm(A, rx(q[4]))
    a3 = (B[1], B[4], B[7])
    C = mm(B, ry(q[3]))
    kn = (hip[0]-L1*C[2], hip[1]-L1*C[5], hip[2]-L1*C[8])
    D = mm(C, ry(q[2]))
    an = (kn[0]-L2*D[2], kn[1]-L2*D[5], kn[2]-L2*D[8])
    E = mm(D, ry(q[1]))
    a0 = (E[0], E[3], E[6])
    F = mm(E, rx(q[0]))
    return (an, an, kn, hip, hip, hip), (a0, a3, a3, a3, a4, a5), F, an


def leg_mass(p0, w0, ps, axs, an, F, dq):
    """first moment and momentum of a leg relative to the pelvis (which spins with w0, world axes)"""
    hip, kn = ps[3], ps[2]
    th = ((hip[0]+kn[0])/2, (hip[1]+kn[1])/2, (hip[2]+kn[2])/2)
    sh = ((an[0]+kn[0])/2, (an[1]+kn[1])/2, (an[2]+kn[2])/2)
    ft = (an[0]+.023*F[0]-.03*F[2], an[1]+.023*F[3]-.03*F[5], an[2]-.03)
    a3, a4, a5 = axs[3], axs[4], axs[5]
    w = [w0[i] + a5[i]*dq[5] + a4[i]*dq[4] + a3[i]*dq[3] for i in range(3)]
    a = cross(w0, hip)
    b = cross(w, (th[0]-hip[0], th[1]-hip[1], th[2]-hip[2]))
    vt = [a[i]+b[i] for i in range(3)]
    vk = [a[i]+2*b[i] for i in range(3)]
    w = [w[i] + a3[i]*dq[2] for i in range(3)]
    b = cross(w, (sh[0]-kn[0], sh[1]-kn[1], sh[2]-kn[2]))
    vs = [vk[i]+b[i] for i in range(3)]
    va = [vk[i]+2*b[i] for i in range(3)]
    return ([6.1*th[i]+4.1*sh[i]+1.6*ft[i] for i in range(3)],
            [6.1*vt[i]+4.1*vs[i]+1.6*va[i] for i in range(3)], va)


def leg_ik(R, d, side, yawf, yawp, pf=0.0):
    """d: ankle minus pelvis (world axes). The foot is flat with yaw yawf, pitch pf."""
    v = mtv(R, d)
    v = (v[0], v[1] - (HIPY if side else -HIPY), v[2] - HIPZ)
    q5 = clip(wrap(yawf - yawp), -0.40, 0.40)
    c, s = cos(q5), sin(q5)
    x, y, z = c*v[0]+s*v[1], -s*v[0]+c*v[1], v[2]
    q4 = clip(atan2(y, -z), -0.47, 0.47)
    l = sqrt(y*y + z*z)
    r2 = x*x + l*l
    r = sqrt(r2)
    rm = clip(r, 0.35, 0.8385)
    ck = (L1*L1 + L2*L2 - rm*rm) / (2*L1*L2)
    q2 = math.pi - acos(clip(ck, -1, 1))
    al = acos(clip((L1*L1 + rm*rm - L2*L2) / (2*L1*rm), -1, 1))
    q3 = -atan2(x, l) - al
    M = mm(R, mm(rz(q5), mm(rx(q4), ry(q3 + q2))))
    N = mm((M[0], M[3], M[6], M[1], M[4], M[7], M[2], M[5], M[8]), mm(rz(yawf), ry(pf)))
    q1 = atan2(-N[6], N[0])
    q0 = atan2(-N[5], N[4])
    q = [q0, q1, q2, q3, q4, q5]
    return [clip(q[i], QLO[i] + 0.02, QHI[i] - 0.02) for i in range(6)]


JN = [a + b for a in ("r", "l") for b in ("ankleroll", "anklepitch", "knee", "hippitch", "hiproll", "hipyaw")]


def leaves(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            leaves(v, path + (str(k).lower(),), out)
    elif isinstance(o, (list, tuple)) and any(isinstance(v, (dict, list, tuple)) for v in o):
        for k, v in enumerate(o):
            if isinstance(v, dict) and isinstance(v.get("name"), str):
                leaves(v, path + (v["name"].lower(),), out)
            else:
                leaves(v, path + (str(k),), out)
    else:
        out.append((path, o))


def unit(key, v):
    w = key.replace("-", "_").split("_")
    f = 1.0
    if "deg" in w or "dps" in w or "degs" in w:
        f = math.pi/180
    elif "mrad" in w or "mm" in w or "mmps" in w or "mrads" in w:
        f = 1e-3
    elif "cm" in w or "cmps" in w:
        f = 1e-2
    if isinstance(v, (list, tuple)):
        return [float(a)*f for a in v]
    return float(v)*f


def jname(p):
    s = "".join(p).replace("_", "").replace("-", "").replace(".", "")
    s = s.replace("joints", "").replace("joint", "").replace("motors", "").replace("right", "r").replace("left", "l")
    for i, n in enumerate(JN):
        if s.startswith(n) or s.startswith(n[1:] + n[0]):
            return i
    for i, n in enumerate(JN):
        if n in s:
            return i
    return -1


def adapt(s):
    """Newer firmware nests, renames and rescales the same numbers; bring them back to the documented layout."""
    if type(s) is not dict or ("t" in s and "q" in s and "roll" in s):
        return s
    lv = []
    leaves(s, (), lv)
    o = {"wx": 0.0, "wy": 0.0, "wz": 0.0, "status": "ok"}
    q, dq = [None]*12, [None]*12
    for p, v in lv:
        k = p[-1]
        ws = k.replace("-", "_").split("_")
        w0 = ws[0]
        full = "_".join(p)
        if isinstance(v, str):
            if k in ("state", "status", "mode"):
                o["status"] = "down" if v.lower() in ("down", "fallen", "fall", "fell") else "ok"
            continue
        ji = jname(p)
        if ji >= 0:
            if w0 in ("vel", "velocity", "speed", "dq", "qd", "v", "rate"):
                dq[ji] = unit(k, v)
            elif w0 in ("pos", "position", "angle", "q", "p"):
                q[ji] = unit(k, v)
        elif k in ("t", "seq", "tick", "ticks"):
            o["t"] = int(v)
        elif "goal" in full or "waypoint" in full or "target" in full:
            if isinstance(v, (list, tuple)):
                o["goal"] = unit(k, v)[:2]
            elif w0 in ("x", "y"):
                o.setdefault("goal", [0., 0.])["xy".index(w0)] = unit(k, v)
        elif "contact" in full or "feet" in full or "foot" in full:
            if isinstance(v, (list, tuple)):
                o["contact"] = [int(v[0] > 0), int(v[1] > 0)]
            else:
                o.setdefault("contact", [0, 0])[0 if "l" == k[0] or "left" in full else 1] = int(v > 0)
        elif isinstance(v, (list, tuple)) and len(v) == 12:
            u = unit(k, v)
            if w0 in ("vel", "velocity", "speed", "dq", "qd", "v", "rate"):
                dq = u
            else:
                q = u
        elif isinstance(v, (list, tuple)) and len(v) == 3:
            u = unit(k, v)
            if "gyro" in full or "omega" in full or "ang" in full:
                o["wx"], o["wy"], o["wz"] = u
            elif w0 in ("v", "vel", "velocity"):
                o["vx"], o["vy"], o["vz"] = u
            elif w0 in ("rpy", "euler", "attitude", "orientation"):
                o["roll"], o["pitch"], o["yaw"] = u
            elif w0 in ("pos", "position", "xyz", "p"):
                o["x"], o["y"], o["z"] = u
        elif w0 in ("roll", "pitch", "yaw", "x", "y", "z", "vx", "vy", "vz", "wx", "wy", "wz"):
            o[w0] = unit(k, v)
    o["q"], o["dq"] = q, dq
    if None in q or None in dq or "roll" not in o or "vx" not in o or "x" not in o or "t" not in o:
        raise ValueError("schema")
    return o


class P:  # tunables
    T = 0.36
    H = 0.875
    V = 1.42
    ACC = 0.6
    W = 0.22
    M = 65.2
    ZC = 0.18       # upper body com above the pelvis origin
    KZ, DZ = 130., 18.
    KR, DR = 550., 55.
    KP, DP = 550., 55.
    KY, DY = 180., 24.
    LIFT = 0.10
    SWFF = 1.0
    YR = 0.9
    PIT = 0.03
    YFF = 1.0
    SWR = 1.0
    HC = 1.8
    DIP = 0.17


SW_KP = (60., 90., 450., 800., 1000., 200.)
SW_KD = (3., 4., 25., 45., 55., 10.)


class Controller:
    def __init__(self):
        self.note = ""
        self.buf = []
        self.vcap = 1.0
        self.bp = self.br = 0.0
        self.ks = [1.0, 1.0]
        self.slip = 0.0
        self.reset()

    def reset(self):
        self.on = False
        self.t0 = None

    def start(self, s, t):
        self.on = True
        self.pa = None
        self.t0 = t
        self.tw = t
        self.v = 0.0
        self.yd = self.yl = s["yaw"]
        self.dir = s["yaw"]
        self.st = 1
        self.first = True
        self.ts = t
        self.kn = [clip(a, 0.95, 2.5) for a in self.ks]
        self.slip *= 0.5
        self.vi = 0.0
        self.ip = self.ir = 0.0
        self.steps = 0
        self.sw0 = None
        self.Tc = P.T

    def act(self, s):
        s0 = s
        try:
            s = adapt(s)
            if s is None or "t" not in s:
                self.odd = getattr(self, "odd", 0) + 1
                if self.odd % 50 < 3:
                    self.note = "ODD " + repr(s0)[:3000]
                return None
            return self._act(s)
        except Exception as e:
            if type(s) is dict and self.note[:3] == "ERR":
                self.note = "ERR " + repr(e) + repr(s0)[:2000]
                return [0.0]*12
            self.note = "ERR " + repr(e)
            return [0.0]*12

    def _act(self, s):
        t = s["t"] / 500.0
        if s["status"] != "ok":
            if self.on:
                self.vcap = max(0.6, self.vcap*0.88)
            self.reset()
            self.note = "down"
            return [0.0]*12
        if not self.on:
            self.start(s, t)
        dt = 0.002
        x, y, z = s["x"], s["y"], s["z"]
        vx, vy, vz = s["vx"], s["vy"], s["vz"]
        if self.pa is not None:         # a jump of the attitude reading that the gyro did not see
            j1 = s["roll"] - self.pa[0] - s["wx"]*dt
            j2 = s["pitch"] - self.pa[1] - s["wy"]*dt
            if abs(j1) + abs(j2) > 0.05 and abs(s["wx"]) + abs(s["wy"]) < 6:
                self.br = clip(self.br + j1, -0.3, 0.3)
                self.bp = clip(self.bp + j2, -0.3, 0.3)
        self.pa = (s["roll"], s["pitch"])
        ro, pi, ya = s["roll"] - self.br, s["pitch"] - self.bp, s["yaw"]
        q, dq = [float(a) for a in s["q"]], [float(a) for a in s["dq"]]
        con = s["contact"]
        gx, gy = s["goal"]
        T = 0.2 if self.first else self.Tc
        # ---- heading and speed
        want = atan2(gy - y, gx - x)
        yr = min(P.YR, 0.8/max(self.v, 0.5))
        self.dir += clip(wrap(want - self.dir), -yr*dt, yr*dt)
        self.yl += wrap(ya - self.yl)*dt/0.35
        self.yd = self.yl + clip(wrap(self.yd - self.yl), -0.7, 0.7)
        self.yd += clip(wrap(self.dir - self.yd), -P.YR*dt, P.YR*dt)
        turn = abs(wrap(want - self.dir))
        vt = P.V * self.vcap * clip(1.2 - 1.7*(self.slip - 0.1), 0.5, 1.0) * clip(1.0 - 0.35*(max(self.ks) - 1.9), 0.7, 1.0) * clip(1.2 - turn, 0.35, 1.0) * clip(1.3 - abs(wrap(self.yd - self.yl)), 0.3, 1.0)
        self.v += clip(vt - self.v, -2*P.ACC*dt, P.ACC*dt)
        yb = self.yl + 0.6*wrap(self.yd - self.yl)
        cyd, syd = cos(yb), sin(yb)
        cd, sd = cos(self.dir), sin(self.dir)

        R = rpy(ro, pi, ya)
        st = self.st
        sw = 1 - st
        qs, dqs = q[6*st:6*st+6], dq[6*st:6*st+6]
        qw, dqw = q[6*sw:6*sw+6], dq[6*sw:6*sw+6]
        ps, axs, Fs, ank = leg_fk(R, qs, st)
        pw, axw, Fw, ankw = leg_fk(R, qw, sw)
        if self.sw0 is None:
            self.sw0 = (x + ankw[0], y + ankw[1], z + ankw[2])
        tp = t - self.ts
        # ---- switch
        cst = con[1 - st]       # contact is [left, right]
        csw = con[1 - sw]
        if (tp > 0.7*T and csw and tp > 0.1) or tp > T + 0.15:
            self.st, self.ts, self.first = sw, t, False
            self.steps += 1
            self.sw0 = (x + ank[0], y + ank[1], z + ank[2])
            st, sw = sw, st
            qs, dqs, qw, dqw = qw, dqw, qs, dqs
            ps, axs, Fs, ank, pw, axw, Fw, ankw = pw, axw, Fw, ankw, ps, axs, Fs, ank
            tp = 0.0
            T = self.Tc = P.T
        if cst and 0.07 < tp < 0.2 and abs(Fs[6]) < 0.3 and abs(Fs[7]) < 0.3:
            k1 = dt/0.25*(1 + 4*clip((max(abs(Fs[6]), abs(Fs[7])) - 0.025)/0.03, 0., 1.))
            self.bp = clip(self.bp - Fs[6]*k1, -0.3, 0.3)
            self.br = clip(self.br + Fs[7]*k1, -0.3, 0.3)
        if abs(ro) < 0.15 and abs(pi) < 0.2:
            for i in (0, 1):
                self.ks[i] += (self.kn[i] - self.ks[i])*dt/3.0
        # ---- lipm
        wo = mv(R, (s["wx"], s["wy"], s["wz"]))
        ma, pa, va = leg_mass(None, wo, ps, axs, ank, Fs, dqs)
        if cst and 0.06 < tp < 0.25:
            sl = sqrt((vx + va[0])**2 + (vy + va[1])**2)
            self.slip += (min(sl, 1.5) - self.slip)*dt/0.5
        mb, pb, _ = leg_mass(None, wo, pw, axw, ankw, Fw, dqw)
        tc = (R[2]*P.ZC, R[5]*P.ZC, R[8]*P.ZC)
        tv = cross(wo, tc)
        cx, cy, cz = [(41.6*tc[i] + ma[i] + mb[i])/65.2 for i in range(3)]
        ux, uy, uz = [(41.6*tv[i] + pa[i] + pb[i])/65.2 for i in range(3)]
        ux, uy, uz = ux + vx, uy + vy, uz + vz
        hh = cross((mb[0]/11.8 - cx, mb[1]/11.8 - cy, mb[2]/11.8 - cz), pb)
        kh = P.HC/(65.2*clip(cz - ank[2] + ANK, 0.6, 1.1))
        ex, ey = ux + kh*hh[1], uy - kh*hh[0]
        zf = ank[2] - ANK       # floor relative to pelvis
        hc = clip(cz - zf, 0.6, 1.1)
        w = sqrt(G / hc)
        xi = (cx + ex/w - ank[0], cy + ey/w - ank[1])     # relative to the stance ankle, world axes
        rem = clip(T - tp, 0.02, T)
        e = exp(w*rem)
        eT = exp(w*P.T)
        sg = 1.0 if sw else -1.0      # side of the swing foot, + left
        vf = ux*cd + uy*sd
        self.vi = clip(self.vi + 0.8*(self.v - vf)*dt, -0.2, 1.2)
        L = (self.v + self.vi) * P.T
        bx, by = L/(eT - 1), -sg * P.W/(eT + 1)
        b = (cd*bx - syd*by, sd*bx + cyd*by)
        nom = (cd*L - syd*sg*P.W + b[0], sd*L + cyd*sg*P.W + b[1])   # wanted end dcm rel to ankle
        px = -(nom[0] - xi[0]*e)/(e - 1)
        py = -(nom[1] - xi[1]*e)/(e - 1)
        # into the foot frame
        fy_ = atan2(Fs[3], Fs[0])
        cf, sf = cos(fy_), sin(fy_)
        pfx = clip(cf*px + sf*py, -0.005, 0.06)
        pfy = clip(-sf*px + cf*py, -0.035, 0.035)
        cop = (cf*pfx - sf*pfy, sf*pfx + cf*pfy)
        xe = (cop[0] + (xi[0]-cop[0])*e, cop[1] + (xi[1]-cop[1])*e)
        ft = (xe[0] - b[0], xe[1] - b[1])          # next ankle, relative to the stance ankle
        # limits in the heading frame
        fl = cyd*ft[0] + syd*ft[1]
        fw = -syd*ft[0] + cyd*ft[1]
        if (abs(fl) > 0.75 or sg*fw > 0.5 or sg*fw < 0.03) and tp > 0.04:
            self.Tc = max(self.Tc - 0.6*dt, 0.28, tp + 0.04)
        px_ = (cx + ex*rem) - ank[0]
        py_ = (cy + ey*rem) - ank[1]
        fp = cyd*px_ + syd*py_
        early = clip(1 - tp/0.22, 0., 1.)
        fl += 0.2*self.v*early
        fw -= sg*0.04*early
        fl = clip(fl, fp - 0.45, fp + 0.45)
        fw = sg*clip(sg*fw, 0.12, 0.58)
        ft = (cyd*fl - syd*fw, syd*fl + cyd*fw)
        sax, say = x + ank[0], y + ank[1]
        tgt = (sax + ft[0], say + ft[1])
        # ---- swing leg
        yf = self.yd

        w0_ = sg*(-syd*(self.sw0[0]-sax) + cyd*(self.sw0[1]-say))
        dipk = -sg*clip(0.5*(w0_ + sg*fw) - P.DIP, 0.0, 0.2)*clip((0.48 - sg*fw)/0.12, 0., 1.)

        def ref(tau):
            u = clip(tau / (0.92*T), 0.0, 1.0)
            S = u*u*(3 - 2*u)
            S = 0.5*S + 0.5*u*u*u*(10 - 15*u + 6*u*u)
            a = self.sw0
            zz = ANK + (a[2] - ANK - (0. if True else 0))*(1-u)**2 if False else 0
            z0 = z + zf + ANK
            ua = clip(u/0.35, 0., 1.)
            ub = clip((u - 0.55)/0.45, 0., 1.)
            up = P.LIFT * ua*ua*(3 - 2*ua) * (1 - ub*ub*(3 - 2*ub))
            zd = z0 + (a[2] - z0)*(1-u)**2 + up
            if tau > 0.92*T:
                zd -= 0.5*(tau - 0.92*T)
            dp = dipk*u*u*(1-u)**3*28.9
            return (a[0] + (tgt[0]-a[0])*S - syd*dp, a[1] + (tgt[1]-a[1])*S + cyd*dp, zd)
        h = 0.012
        qq = []
        for k in (0, 1, 2):
            tt = k*h
            r = ref(tp + tt)
            qq.append(leg_ik(R, (r[0]-x-vx*tt, r[1]-y-vy*tt, r[2]-z-vz*tt), sw, yf, ya))
        qdes = qq[0]
        dqd = [(qq[1][i]-qq[0][i])/h for i in range(6)]
        ddq = [clip((qq[2][i]-2*qq[1][i]+qq[0][i])/(h*h), -150, 150) for i in range(6)]
        th1 = pi + qw[3]
        th2 = th1 + qw[2]
        d1, d2 = dqd[3], dqd[3] + dqd[2]
        a1, a2 = ddq[3], ddq[3] + ddq[2]
        sn, cs = sin(th1-th2), cos(th1-th2)
        t1 = 1.781*a1 + 0.662*cs*a2 + 0.662*sn*d2*d2 + 4.2*G*sin(th1)
        tk = 0.433*a2 + 0.662*cs*a1 - 0.662*sn*d1*d1 + 1.38*G*sin(th2)
        ff = [0., 0., tk + .08*ddq[2] + 1.8*dqd[2], t1 + tk + .08*ddq[3] + 1.8*dqd[3],
              2.7*ddq[4] + 1.8*dqd[4] + 35.*sin(ro + qw[4]), 0.]
        tw = [ff[i] + SW_KP[i]*(qdes[i]-qw[i]) + SW_KD[i]*(dqd[i]-dqw[i]) for i in range(6)]
        tw = [clip(tw[i], -UMAX[i], UMAX[i]) for i in range(6)]
        tw[5] = clip(tw[5], -25, 25)
        # ---- stance leg
        zh = -zf
        Hd = P.H + 0.025*clip((max(self.ks) - 1.3)/0.7, 0., 1.)
        fz = P.M*(G + P.KZ*(Hd - zh) - P.DZ*vz)
        fz = clip(fz, 0.25*P.M*G, 1.9*P.M*G)
        ep = P.PIT - pi*cos(0) 
        er = 0.0 - ro
        self.ip = clip(self.ip + 1.0*ep*dt*P.KP, -40, 40)
        self.ir = clip(self.ir + 1.0*er*dt*P.KR, -30, 30)
        mr = P.KR*er - P.DR*s["wx"] + self.ir
        mp = P.KP*ep - P.DP*s["wy"] + self.ip
        mr += P.SWR*clip(tw[4] - 35.*sin(ro + qw[4]), -90, 90)
        mz = P.KY*wrap(self.yd - ya) - P.DY*s["wz"]
        swy = P.SWFF*(tw[3] - 4.2*G*sin(th1) - 1.38*G*sin(th2))
        mp += clip(swy, -90, 90)
        sf_ = (4.2*a1 + 1.38*a2)*(cos(ya)*(mb[1]/11.8 - cy) - sin(ya)*(mb[0]/11.8 - cx))*P.YFF
        cy0, sy0 = cos(ya), sin(ya)
        mx, my = cy0*mr - sy0*mp, sy0*mr + cy0*mp
        dx, dy = ank[0] + cop[0] - cx, ank[1] + cop[1] - cy
        fx = (-my - dx*fz)/hc
        fy = (mx - dy*fz)/hc
        fm = sqrt(fx*fx + fy*fy)
        lim = 0.75*fz
        if fm > lim:
            fx, fy = fx*lim/fm, fy*lim/fm
        mz = clip(mz + sf_ - (dx*fy - dy*fx), -60, 60)
        c = (ank[0] + cop[0], ank[1] + cop[1], zf)
        f = (fx, fy, fz)
        ts = []
        for i in range(6):
            pj, ax = ps[i], axs[i]
            m = cross((c[0]-pj[0], c[1]-pj[1], c[2]-pj[2]), f)
            ts.append(-(ax[0]*m[0] + ax[1]*m[1] + ax[2]*(m[2] + mz)))
        if tp > 0.05 and cst:
            self.kn[st] = clip(self.kn[st] + 25*(P.H + 0.025*clip((max(self.ks) - 1.3)/0.7, 0., 1.) - zh - 0.3*vz)*dt, 0.95, 3.5)
        ts[2] *= self.kn[st]
        if qs[2] < 0.06:
            ts[2] += 250*(0.06 - qs[2])
        u = [0.0]*12
        for i in range(6):
            u[6*st+i] = clip(ts[i]/UMAX[i], -1, 1)
            u[6*sw+i] = clip(tw[i]/UMAX[i], -1, 1)
        # ---- notes
        if s["t"] % 10 == 0:
            self.buf.append([round(a, 3) for a in (
                t, st, tp, cst, csw, zh, vf, -ux*sd+uy*cd, ro, pi, wrap(self.yd-ya),
                cyd*xi[0]+syd*xi[1], -syd*xi[0]+cyd*xi[1], pfx, pfy, fl, fw,
                cyd*(ankw[0]-ank[0])+syd*(ankw[1]-ank[1]), -syd*(ankw[0]-ank[0])+cyd*(ankw[1]-ank[1]), ankw[2]-ank[2],
                Fs[6], Fs[7], self.v, self.slip, self.kn[0], self.kn[1])] + [round(a, 2) for a in u])
            self.buf = self.buf[-5:]
            self.note = repr(self.buf).replace(" ", "")
        return u
