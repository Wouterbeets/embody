import math
from math import sin, cos, atan2, acos, sqrt, exp
G = 9.81
TAU = [90., 140., 180., 180., 110., 80.] * 2
QLO = [math.radians(a) for a in (-25, -28, -75, -5, -45, -25)]
QHI = [math.radians(a) for a in (25, 28, 55, 115, 45, 25)]
LL = 0.40
HZ = -0.06
HY = 0.105
SOLE = 0.06
MT, M1, M2, M3 = 31., 4.5, 3., 1.2
M = MT + 2 * (M1 + M2 + M3)
TC = 0.15     # torso com above pelvis origin
CX0 = 0.03


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def dot(a, b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def rpy(r, p, y):
    cr, sr, cp, sp, cy, sy = cos(r), sin(r), cos(p), sin(p), cos(y), sin(y)
    return ((cy*cp, cy*sp*sr-sy*cr, cy*sp*cr+sy*sr),
            (sy*cp, sy*sp*sr+cy*cr, sy*sp*cr-cy*sr),
            (-sp, cp*sr, cp*cr))


def mv(R, v):
    return (R[0][0]*v[0]+R[0][1]*v[1]+R[0][2]*v[2], R[1][0]*v[0]+R[1][1]*v[1]+R[1][2]*v[2], R[2][0]*v[0]+R[2][1]*v[1]+R[2][2]*v[2])


def mtv(R, v):
    return (R[0][0]*v[0]+R[1][0]*v[1]+R[2][0]*v[2], R[0][1]*v[0]+R[1][1]*v[1]+R[2][1]*v[2], R[0][2]*v[0]+R[1][2]*v[1]+R[2][2]*v[2])


def fk(P, R, side, q):
    """world: hip, knee, ankle, joint axes, foot x/y/z axes"""
    hip = mv(R, (0., side*HY, HZ))
    hip = (hip[0]+P[0], hip[1]+P[1], hip[2]+P[2])
    c0, s0, c1, s1 = cos(q[0]), sin(q[0]), cos(q[1]), sin(q[1])
    # columns of Rz Rx in pelvis frame
    X = mv(R, (c0, s0, 0.))
    Y = mv(R, (-s0*c1, c0*c1, s1))
    Z = mv(R, (s0*s1, -c0*s1, c1))
    a = q[2]; s, c = sin(a), cos(a)
    kn = tuple(hip[i] - LL*(s*X[i]+c*Z[i]) for i in (0, 1, 2))
    a += q[3]; s, c = sin(a), cos(a)
    an = tuple(kn[i] - LL*(s*X[i]+c*Z[i]) for i in (0, 1, 2))
    a += q[4]; s, c = sin(a), cos(a)
    fx = tuple(c*X[i]-s*Z[i] for i in (0, 1, 2))
    z4 = tuple(s*X[i]+c*Z[i] for i in (0, 1, 2))
    s, c = sin(q[5]), cos(q[5])
    fy = tuple(c*Y[i]+s*z4[i] for i in (0, 1, 2))
    fz = tuple(-s*Y[i]+c*z4[i] for i in (0, 1, 2))
    zz = (R[0][2], R[1][2], R[2][2])
    return hip, kn, an, (zz, X, Y, Y, Y, fx), fx, fy, fz


def masses(f):
    hip, kn, an, _, fx, fy, fz = f
    return (tuple(hip[i]*.57+kn[i]*.43 for i in (0, 1, 2)), tuple(kn[i]*.57+an[i]*.43 for i in (0, 1, 2)),
            tuple(an[i]+.035*fx[i]-.03*fz[i] for i in (0, 1, 2)))


def ik(P, R, side, A, yawf, pitf=0.):
    hip = mv(R, (0., side*HY, HZ))
    d = mtv(R, (A[0]-P[0]-hip[0], A[1]-P[1]-hip[1], A[2]-P[2]-hip[2]))
    L = sqrt(dot(d, d))
    if L > 0.796:
        k = 0.796/L; d = (d[0]*k, d[1]*k, d[2]*k); L = 0.796
    F = rpy(0., pitf, yawf)
    c = [mtv(R, (F[0][j], F[1][j], F[2][j])) for j in (0, 1, 2)]  # columns of Rf in pelvis frame
    vy = -dot(c[1], d); vz = -dot(c[2], d)
    q5 = atan2(vy, vz)
    s, co = sin(q5), cos(q5)
    # A = Rf Rx(-q5): col1 = c1*cos - c2*sin ; col2 = c1*sin + c2*cos
    a1 = tuple(co*c[1][i]-s*c[2][i] for i in (0, 1, 2))
    a2z = s*c[1][2]+co*c[2][2]
    q1 = math.asin(clamp(a1[2], -1, 1))
    q0 = atan2(-a1[0], a1[1])
    p = atan2(-c[0][2], a2z)
    q3 = acos(clamp((L*L-2*LL*LL)/(2*LL*LL), -1, 1))
    c0, s0 = cos(q0), sin(q0)
    ex = c0*d[0]+s0*d[1]
    ey = -s0*d[0]+c0*d[1]
    ez = -sin(q1)*ey+cos(q1)*d[2]
    q2 = atan2(-ex, -ez)-q3/2
    q = [q0, q1, q2, q3, p-q2-q3, q5]
    return [clamp(q[i], QLO[i], QHI[i]) for i in range(6)]


JN = ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")


def leaves(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items():
            leaves(v, path+[t for t in str(k).lower().replace("-", "_").replace(".", "_").split("_") if t], out)
    elif isinstance(o, (list, tuple)):
        if o and all(isinstance(v, (int, float)) for v in o):
            out.append((path, [float(v) for v in o]))
        else:
            for k, v in enumerate(o):
                leaves(v, path+[str(k)], out)
    else:
        out.append((path, o))


UN = {"deg": math.pi/180, "dps": math.pi/180, "mm": .001, "cm": .01, "mrad": .001, "mmps": .001, "cmps": .01, "degps": math.pi/180, "ms": 1.}
VELT = {"vel", "velocity", "dq", "qd", "speed", "speeds", "dps", "rate", "rates", "v", "twist", "linvel", "mps", "dqs", "qdot"}
JT = {"joints", "joint", "q", "dq", "qd", "qdot", "motors", "motor", "legs", "leg", "encoders", "hip", "knee", "ankle", "j", "act", "actuators"}
GYT = {"gyro", "omega", "angvel", "w", "ang", "wx", "wy", "wz", "angular"}
RPT = {"rpy", "euler", "roll", "pitch", "yaw", "att", "attitude", "orientation", "quat", "quaternion", "heading"}
GLT = {"goal", "waypoint", "wp", "target", "next", "nav"}
FTT = {"feet", "foot", "contact", "contacts", "touch", "soles"}
PERMS = [list(range(12)), [6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5], [i//2+6*(i % 2) for i in range(12)], [i//2+6*(1-i % 2) for i in range(12)],
         [5, 4, 3, 2, 1, 0, 11, 10, 9, 8, 7, 6], list(range(11, -1, -1))]
LFT, RGT = {"l", "left", "lf"}, {"r", "right", "rt"}


def fit(v, ref, scales=(1., math.pi/180, .001, .01)):
    """pick the unit by continuity with the last good value"""
    if ref is None or len(ref) != len(v):
        return v
    c = lambda k: sum((a*k-b)**2 for a, b in zip(v, ref))
    k0 = min(scales, key=c)
    if c(1.) < 4*c(k0)+1e-3*len(v):
        k0 = 1.
    return [a*k0 for a in v]


def convert(S, last, mem):
    """state in another layout -> the documented one, by names, units in the names, and continuity"""
    out = []
    leaves(S, [], out)
    g = {}
    jp, jv = [None]*12, [None]*12
    ax = {"x": 0, "y": 1, "z": 2, "roll": 0, "pitch": 1, "yaw": 2, "wx": 0, "wy": 1, "wz": 2, "vx": 0, "vy": 1, "vz": 2, "heading": 2}
    def put(k, i, v, n=3):
        if isinstance(v, list):
            if k not in g and len(v) >= n:
                g[k] = v[:4]
        else:
            g.setdefault(k, [0.]*n)
            if i < n:
                g[k][i] = v
    for path, v in out:
        ts = set(path)
        if isinstance(v, str) or v is None:
            if ts & {"state", "status", "mode"}:
                g["status"] = v
            continue
        if ts & FTT and not ts & {"hip", "knee"}:
            if isinstance(v, list):
                g["contact"] = [int(x > 0.5) for x in v[:2]]
            else:
                c = g.setdefault("contact", [0, 0])
                c[1 if ts & RGT else 0] = int(v > 0.5)
            continue
        if isinstance(v, bool):
            if ts & {"ok", "upright"}: g["status"] = "ok" if v else "down"
            if ts & {"down", "fallen"}: g["status"] = "down" if v else "ok"
            continue
        if ts & {"t", "seq", "tick", "time", "stamp"} and not isinstance(v, list):
            g["t"] = v
            continue
        f = 1.
        for t in path:
            f *= UN.get(t, 1.)
        if "deg" in ts and "dps" in ts: f = math.pi/180
        v = [x*f for x in v] if isinstance(v, list) else v*f
        if ts & JT:
            tgt = jv if ts & VELT else jp
            sd = 6 if ts & RGT else 0
            if isinstance(v, list):
                if len(v) == 12: tgt[:] = v
                elif len(v) == 6: tgt[sd:sd+6] = v
                elif len(v) == 2 and any(t in ts for t in ("hip", "knee", "ankle")):
                    pass
            else:
                nm = None
                if "knee" in ts: nm = 3
                elif "hip" in ts: nm = 0 if "yaw" in ts else 1 if "roll" in ts else 2
                elif "ankle" in ts: nm = 5 if "roll" in ts else 4
                else:
                    d = [int(t) for t in path if t.isdigit()]
                    if d: sd, nm = 0, d[-1]
                if nm is not None and sd+nm < 12: tgt[sd+nm] = v
            continue
        a = next((ax[t] for t in reversed(path) if t in ax), 0)
        if ts & GLT: put("goal", a, v, 2)
        elif ts & GYT: put("gyro", a, v)
        elif ts & RPT: put("rpy", a, v)
        elif ts & (VELT | {"vx", "vy", "vz"}): put("vel", a, v)
        else: put("pos", a, v)
    L = last or {}
    ref = lambda ks: [L[k] for k in ks] if L else None
    r = {"t": int(g.get("t", L.get("t", 0)+1))}
    if L and not 0 <= r["t"]-L["t"] < 2000:
        r["t"] = L["t"]+1
    st = str(g.get("status", "ok")).lower()
    r["status"] = "down" if any(w in st for w in ("down", "fall", "fell", "limp", "false")) else "ok"
    e = g["rpy"]
    if len(e) == 4:
        w, x, y, z = e
        e = [atan2(2*(w*x+y*z), 1-2*(x*x+y*y)), math.asin(clamp(2*(w*y-z*x), -1, 1)), atan2(2*(w*z+x*y), 1-2*(y*y+z*z))]
    if "scale" not in mem and L:
        mem["scale"] = {}
        for n, v, ks in (("rpy", e, ("roll", "pitch", "yaw")), ("vel", g["vel"], ("vx", "vy", "vz")), ("pos", g["pos"], ("x", "y", "z")), ("gyro", g["gyro"], ("wx", "wy", "wz"))):
            rf = ref(ks); w = fit(v, rf)
            m = max(range(3), key=lambda i: abs(v[i]))
            mem["scale"][n] = w[m]/v[m] if v[m] else 1.
        best = None
        for pi, p in enumerate(PERMS):
            for k in (1., math.pi/180):
                c = sum((jp[p[i]]*k-L["q"][i])**2 for i in range(12))+(0. if pi == 0 and k == 1. else 0.02)
                if best is None or c < best[0]: best = (c, p, k)
        mem["perm"], mem["jk"] = best[1], best[2]
        mem["jvk"] = best[2]
    sc = mem.get("scale", {}); p = mem.get("perm", PERMS[0]); k = mem.get("jk", 1.)
    for n, v, ks in (("rpy", e, ("roll", "pitch", "yaw")), ("vel", g["vel"], ("vx", "vy", "vz")), ("pos", g["pos"], ("x", "y", "z")), ("gyro", g["gyro"], ("wx", "wy", "wz"))):
        for i in range(3):
            r[ks[i]] = v[i]*sc.get(n, 1.)
    r["q"] = [jp[p[i]]*k for i in range(12)]; r["dq"] = [jv[p[i]]*k for i in range(12)]
    r["contact"] = g["contact"]
    r["goal"] = [x*sc.get("pos", 1.) for x in g["goal"][:2]]
    return r


class Params:
    v = 2.0; T = 0.33; zd = 0.79; w = 0.10; hc = 0.11; lean = 0.03; acc = 1.5
    kz = 150.; kdz = 18.; kpt = 700.; kdt = 70.; kpp = 500.; kdp = 45.; mu = 0.7; yawrate = 1.2; mz = 45.; vbm = 0.85; tg = 0.; kms = 0.55; blg = 0.03; latm = 0.10; cxl = -0.025; cxh = 0.04; alat = 0.6
    KP = (150., 350., 350., 250., 120., 80.)
    KD = (8., 18., 18., 12., 5., 3.)


class Controller:
    P = Params

    def __init__(self):
        self.note = []
        self.reset()

        self.bias = [0., 0., 0.]
        self.zl = [-1.2, -1.2]
        self.hist = []; self.last = None; self.mem = {}
        self.kk = [1., 1.]; self.eb = [0., 0.]; self.ee = [0., 0.]; self.nb = [0, 0]; self.ef = [0., 0.]; self.nf = [0, 0]
        self.tab = [x/1.6 for x in (0., .04, .07, .12, .14, .12, .08, .04, .01, 0.)]
        self.vb = 0.3

    def reset(self):
        self.st = None
        self.steps = 0
        self.mz = 0.
        self.vcmd = 0.2
        self.buf = []

    def act(self, S):
        try:
            if not ("q" in S and "status" in S and "roll" in S):
                S = convert(S, self.last, self.mem)
            self.last = S
            return self.act2(S)
        except Exception as e:
            self.note = "%r %.1500s" % (e, repr(S))
            return None

    def act2(self, S):
        if S["status"] != "ok":
            if self.st is not None and self.hist:
                h = self.hist[0]
                self.bias, self.zl, self.vb = list(h[0]), list(h[1]), min(h[2], 0.8)
                self.hist = self.hist[:1]
            self.reset()
            return [0.]*12
        P = self.P
        dt = 0.002
        now = S["t"]*dt
        pos = (S["x"], S["y"], S["z"]); vel = (S["vx"], S["vy"], S["vz"])
        bb = self.bias
        roll, pitch, yaw = S["roll"]-bb[0], S["pitch"]-bb[1], S["yaw"]-bb[2]
        w = (S["wx"], S["wy"], S["wz"])
        q, dq = S["q"], S["dq"]
        R = rpy(roll, pitch, yaw)
        QQ = (q[:6], q[6:]); DQ = (dq[:6], dq[6:])
        F = [fk(pos, R, 1, QQ[0]), fk(pos, R, -1, QQ[1])]
        ww = mv(R, w)
        # com & com velocity
        c = [MT*(pos[i]+TC*R[i][2]) for i in (0, 1, 2)]
        tv = cross(ww, (TC*R[0][2], TC*R[1][2], TC*R[2][2]))
        cv = [MT*(vel[i]+tv[i]) for i in (0, 1, 2)]
        e = 0.004
        P2 = tuple(pos[i]+e*vel[i] for i in (0, 1, 2))
        # rpy rates approx
        R2 = rpy(roll+e*(w[0]+w[2]*pitch), pitch+e*(w[1]-w[2]*roll), yaw+e*w[2])
        fvel = []
        for k in (0, 1):
            g = fk(P2, R2, 1-2*k, [QQ[k][i]+e*DQ[k][i] for i in range(6)])
            for m, a, b in zip((M1, M2, M3), masses(F[k]), masses(g)):
                for i in (0, 1, 2):
                    c[i] += m*a[i]; cv[i] += m*(b[i]-a[i])/e
            fvel.append(tuple((g[2][i]-F[k][2][i])/e for i in (0, 1, 2)))
        c = [x/M for x in c]; cv = [x/M for x in cv]
        om = sqrt(G/max(0.6, c[2]))
        xi = (c[0]+cv[0]/om, c[1]+cv[1]/om)

        # direction
        gx, gy = S["goal"]
        gd = atan2(gy-pos[1], gx-pos[0])
        if self.st is None:
            self.st = 1; self.t0 = now; self.psi = yaw; self.tdT = 0.2; self.nc = 0; self.raw = {}; self.sr = [0., 0., 0]; self.vzh = []
            self.sw0 = F[0][2]; self.tgt = None; self.syaw = yaw; self.steps = 0
            self.vcmd = 0.2; self.vf = 0.; self.psid = 0.; self.ey = 0.; self.syaw0 = [yaw, yaw]
        err = wrap(gd-self.psi)
        rl = min(P.yawrate, P.alat/max(0.5, self.vf))
        rt = clamp(err*2.5, -rl, rl)
        self.psid += clamp(rt-self.psid, -2.5*dt, 2.5*dt)
        self.ey += (wrap(self.psi-yaw)-self.ey)*dt/0.3
        g = clamp(1.3-abs(self.ey)/0.15, 0., 1.) if self.ey*self.psid > 0 else 1.
        self.psi += self.psid*dt*g
        if abs(self.ey) > 0.2:
            self.psi -= 1.5*self.ey*dt
        ch, sh = cos(self.psi), sin(self.psi)
        vf = ch*cv[0]+sh*cv[1]
        self.vf += (vf-self.vf)*dt/0.4
        vt = P.v*max(0.4, 1-0.7*abs(err))
        if self.steps > 6 and abs(self.vcmd-self.vb-vt) < 0.15:
            self.vb = clamp(self.vb+0.7*dt*(vt-self.vf), -0.2, P.vbm)
        vt = vt*(1-0.5*clamp(0.95-min(self.kk), 0., 0.5))+self.vb
        self.vcmd += clamp(vt-self.vcmd, -2.5*dt, P.acc*dt)

        if S["t"] % 250 == 0 and self.steps > 5:
            self.hist.append((list(self.bias), list(self.zl), self.vb)); self.hist = self.hist[-4:]
        st = self.st; sw = 1-st
        T = self.tdT
        s = (now-self.t0)/T
        con = S["contact"]
        self.nc = self.nc+1 if con[sw] else 0
        if (con[sw] and s > 0.86) or (self.nc > 7 and s > 0.4) or (s > 1.05 and F[sw][2][2] < SOLE+0.005) or s > 1.6:
            # switch
            if self.sr[1] > 0 and self.sr[2] > 60 and self.steps > 4 and abs(self.ey) < 0.12 and abs(roll) < 0.15 and abs(pitch) < 0.2:
                e1 = clamp(self.sr[0]/self.sr[1], -0.8, 0.5)
                if now < 9.9:
                    self.nb[st] += 1; self.eb[st] += (e1-self.eb[st])/min(self.nb[st], 12)
                    self.ee[st] = 0.
                else:
                    self.ee[st] = e1-self.eb[st]
                    d = self.ee[st]-self.ee[sw]
                    if (d < -0.2) or (abs(d) > 0.08 and self.kk[st] < 1):
                        self.kk[st] = clamp(self.kk[st]*(1+(0.6 if d < 0 else 1.2)*d), 0.35, 1.)
                        self.ee[st] *= 0.4
                        if self.kk[st] < self.kk[sw]: self.kk[sw] = 1.
                        else: self.kk[st] = 1.
            self.sr = [0., 0., 0]
            self.lastT = now-self.t0
            self.st, self.t0 = sw, now
            st, sw = sw, st
            self.sw0 = F[sw][2]; self.tgt = None
            self.syaw0[sw] = atan2(F[sw][4][1], F[sw][4][0])
            self.steps += 1
            self.nc = 0
            if self.steps > 6 and 9 in self.raw and self.vf > 0.6:
                for kb, vv in self.raw.items():
                    self.tab[kb] += 0.08*(clamp((vv-self.raw[9])/self.vf, -.1, .25)-self.tab[kb])
            self.raw = {}
            self.tdT = T = P.T
            s = 0.
        tr = max(T-(now-self.t0), 0.)
        sgn = 1-2*st   # stance side sign (+1 left)
        ch, sh = cos(self.psi), sin(self.psi)
        an, fx, fy, fz = F[st][2], F[st][4], F[st][5], F[st][6]
        p0 = (an[0]+CX0*fx[0], an[1]+CX0*fx[1])
        # frame: heading
        dx, dy = xi[0]-p0[0], xi[1]-p0[1]
        X = ch*dx+sh*dy; Y = -sh*dx+ch*dy     # icp rel. foot
        TT = P.T
        ET = exp(om*TT)
        Ls = self.vcmd*TT
        bx = Ls/(ET-1); by = P.w/(1+ET)
        Er = exp(om*tr)
        # cop regulating the icp at touchdown
        Xd = Ls+bx; Yd = -sgn*(P.w-by)
        if Er > 1.03:
            cx = (Xd-X*Er)/(1-Er); cy = (Yd-Y*Er)/(1-Er)
        else:
            cx = 0.2 if X > Xd else -0.2; cy = 0.
        cx = clamp(cx, P.cxl, P.cxh); cy = clamp(cy, -0.025, 0.025)
        Xp = cx+(X-cx)*Er; Yp = cy+(Y-cy)*Er
        # shorten the step when the landing point runs out of reach
        for a0, a1, lim in ((X-cx, bx-cx-P.tg*self.vf*self.tab[min(9, int(s*10))], 0.80), (-sgn*(Y-cy), by+sgn*cy, 0.42)):
            if a0 > 0.02 and a0*Er-a1 > lim and tr > 0.03 and T > 0.25:
                tm = math.log(max(1.0, (lim+a1)/a0))/om
                if tr > tm:
                    self.tdT = T = max(0.25, T-min(tr-tm, 0.0015))
        tx = Xp-bx; ty = Yp-sgn*by
        kb = min(9, int(s*10))
        self.raw[kb] = tx if kb not in self.raw else self.raw[kb]+0.2*(tx-self.raw[kb])
        fb = clamp(s*10-0.5, 0., 9.); ib = min(8, int(fb)); fb -= ib
        tx -= P.tg*clamp(self.vf, 0., 2.5)*(self.tab[ib]*(1-fb)+self.tab[ib+1]*fb)
        lat = clamp(-sgn*ty, P.latm, 0.55); ty = -sgn*lat
        tx = clamp(tx, -0.6, 1.0)
        # target world, foot reference -> ankle
        tw = (p0[0]+ch*(tx-CX0)-sh*ty, p0[1]+sh*(tx-CX0)+ch*ty)
        if self.tgt is None:
            self.tgt = tw
        else:
            a = 0.08
            self.tgt = (self.tgt[0]+a*(tw[0]-self.tgt[0]), self.tgt[1]+a*(tw[1]-self.tgt[1]))
        # sensor offsets, seen from the flat stance foot
        if 0.25 < s < 0.7 and con[st] and self.steps > 1 and abs(roll) < 0.2 and abs(pitch) < 0.25:
            k = dt/0.4
            cyw, syw = cos(yaw), sin(yaw)
            sp, sr = cyw*fz[0]+syw*fz[1], syw*fz[0]-cyw*fz[1]
            if abs(sp) < 0.4 and abs(sr) < 0.4:
                bb[0] = clamp(bb[0]+k*clamp(sr, -.1, .1), -0.35, 0.35); bb[1] = clamp(bb[1]+k*clamp(sp, -.1, .1), -0.35, 0.35)
            vk = (vel[0]-fvel[st][0], vel[1]-fvel[st][1])
            vv = vel[0]*vk[0]+vel[1]*vk[1]
            if vv > 0.5:
                bb[2] = clamp(bb[2]+k*clamp((vel[0]*vk[1]-vel[1]*vk[0])/vv, -.2, .2), -0.6, 0.6)
        kw = min(self.kk)
        zd = P.zd+0.05*clamp((1-kw)/0.4, 0., 1.)
        # ---- swing leg
        ss = 1-2*sw
        eps = 0.01
        qs = []; ms = []
        s0y = self.syaw0[sw]; dyaw = wrap(self.psi+self.psid*(tr+0.5*P.T)-s0y)
        for k in (-1, 0, 1):
            tk = now-self.t0+k*eps
            sk = tk/T
            u = clamp(sk/0.93, 0., 1.)
            h = u*u*u*(10-15*u+6*u*u)
            sc = clamp(sk, 0., 1.)
            z = P.hc*16*(sc*(1-sc))**2*(1.25-0.5*sc)
            if sk > 0.9:
                z -= 0.25*(sk-0.9)*T
            A = (self.sw0[0]+(self.tgt[0]-self.sw0[0])*h, self.sw0[1]+(self.tgt[1]-self.sw0[1])*h,
                 SOLE+z+(self.sw0[2]-SOLE)*(1-h))
            bl = P.blg*16*(sc*(1-sc))**2*ss
            A = (A[0]-bl*sh, A[1]+bl*ch, A[2])
            Pk = tuple(pos[i]+k*eps*vel[i] for i in (0, 1, 2))
            Rk = rpy(roll+k*eps*w[0], pitch+k*eps*w[1], yaw+k*eps*w[2])
            qk = ik(Pk, Rk, ss, A, s0y+dyaw*h)
            qs.append(qk); ms.append(masses(fk(Pk, Rk, ss, qk)))
        qd = qs[1]
        dqd = [(qs[2][i]-qs[0][i])/(2*eps) for i in range(6)]
        ddq = [clamp((qs[2][i]-2*qs[1][i]+qs[0][i])/eps**2, -250, 250) for i in range(6)]
        hip, kn, ank, ax = F[sw][:4]
        O = (hip, hip, hip, kn, ank, ank)
        mm = masses(F[sw])
        fm = []
        for j, m in enumerate((M1, M2, M3)):
            fm.append(tuple(m*(clamp((ms[2][j][i]-2*ms[1][j][i]+ms[0][j][i])/eps**2, -80, 80)+(G if i == 2 else 0.)) for i in (0, 1, 2)))
        tau = [0.]*12
        b = 6*sw
        tpd = [0.]*6
        if pos[2] > zd+0.03 and vel[2] > 0:
            self.kk = [k+(1-k)*dt/0.4 for k in self.kk]
        for i in range(6):
            jm = 0 if i < 3 else 1 if i == 3 else 2
            t = 0.
            for j in range(jm, 3):
                o = O[i]
                t += dot(ax[i], cross((mm[j][0]-o[0], mm[j][1]-o[1], mm[j][2]-o[2]), fm[j]))
            t += 0.08*ddq[i]+1.8*dqd[i]
            t += P.KP[i]*(qd[i]-QQ[sw][i])+P.KD[i]*(dqd[i]-DQ[sw][i])
            t = clamp(t, -TAU[i], TAU[i])
            tau[b+i] = t; tpd[i] = t-1.8*DQ[sw][i]
        # moment that the torso gives to the swing leg about the torso com
        tc = tuple(pos[i]+TC*R[i][2] for i in (0, 1, 2))
        Ft = [fm[0][i]+fm[1][i]+fm[2][i] for i in (0, 1, 2)]
        Ms = list(cross((hip[0]-tc[0], hip[1]-tc[1], hip[2]-tc[2]), Ft))
        for i in range(3):
            for j in range(3):
                Ms[j] += ax[i][j]*tpd[i]
        # ---- stance leg
        ez = clamp(zd-pos[2], -0.1, 0.1)
        self.zl[st] = clamp(self.zl[st]+ez*dt*40., -3.5, 8.)
        Fz = M*(G+P.kz*ez-P.kdz*vel[2]+self.zl[st])
        Fz = clamp(Fz, 0.5*M*G, 1.9*M*G)
        cyw, syw = cos(yaw), sin(yaw)
        mxh = clamp(-P.kpt*roll-P.kdt*w[0], -120, 120)
        myh = clamp(-P.kpp*(pitch-P.lean)-P.kdp*w[1], -150, 150)
        Mx = cyw*mxh-syw*myh; My = syw*mxh+cyw*myh
        cxw, cyf = cx+CX0, cy
        # cop in heading frame -> foot frame
        fyaw = atan2(fx[1], fx[0]); dl = self.psi-fyaw
        cfx = CX0+cx*cos(dl)-cy*sin(dl); cfy = cx*sin(dl)+cy*cos(dl)
        cfx = clamp(cfx, -0.06, 0.125); cfy = clamp(cfy, -0.035, 0.035)
        cop = tuple(an[i]+cfx*fx[i]+cfy*fy[i]-SOLE*fz[i] for i in (0, 1, 2))
        r = (cop[0]-tc[0], cop[1]-tc[1], cop[2]-tc[2])
        H = -r[2]
        Fx = -(My+P.kms*Ms[1]+r[0]*Fz)/H
        Fy = (Mx+Ms[0]-r[1]*Fz)/H
        fh = sqrt(Fx*Fx+Fy*Fy); lim = P.mu*Fz
        if fh > lim:
            Fx *= lim/fh; Fy *= lim/fh
        eyaw = wrap(self.psi-yaw)
        Mz = clamp(200*eyaw-20*(w[2]-self.psid)+Ms[2]-(r[0]*Fy-r[1]*Fx), -P.mz, P.mz)
        wf = w[2]+DQ[st][0]
        if wf*Mz < 0 and abs(wf) > 0.8:
            Mz *= max(0.3, 1-(abs(wf)-0.8)/2.5)
        W = (Fx, Fy, Fz)
        hip, kn, ank, ax = F[st][:4]
        O = (hip, hip, hip, kn, ank, ank)
        b = 6*st
        for i in range(6):
            o = O[i]
            m = cross((cop[0]-o[0], cop[1]-o[1], cop[2]-o[2]), W)
            tau[b+i] = -(ax[i][0]*m[0]+ax[i][1]*m[1]+ax[i][2]*(m[2]+Mz))+1.0*DQ[st][i]*(i < 3)
        kq = QQ[st][3]
        if kq < 0.08:
            tau[b+3] += 400*(0.08-kq)-5*DQ[st][3]
        self.vzh.append(vel[2]); self.vzh = self.vzh[-9:]
        if len(self.vzh) == 9 and 0.12 < s < 0.9:
            az = (self.vzh[8]+self.vzh[7]+self.vzh[6]-self.vzh[0]-self.vzh[1]-self.vzh[2])/(18*dt)
            kt = -clamp(tau[b+3], -180*self.kk[st], 180*self.kk[st])
            dtk = (az+G)*M-Fz
            self.sr[0] += dtk*LL*sin(max(kq, 0.1)/2)*kt; self.sr[1] += kt*kt; self.sr[2] += 1
            if self.sr[2] == 50 and self.sr[1] > 0 and self.steps > 4 and abs(self.ey) < 0.12 and abs(roll) < 0.2 and abs(pitch) < 0.2:
                e1 = clamp(self.sr[0]/self.sr[1], -0.8, 0.5)
                if now < 9.9:
                    self.nf[st] += 1; self.ef[st] += (e1-self.ef[st])/min(self.nf[st], 12)
                elif self.nf[st] > 5:
                    d = e1-self.ef[st]-self.ee[sw]
                    if d < -0.3 and self.kk[st] <= self.kk[sw] and pos[2] < zd-0.015 and vel[2] < 0.05:
                        self.kk[st] = clamp(self.kk[st]*(1+0.9*max(d, -0.55)), 0.35, 1.); self.kk[sw] = 1.
                        self.sr = [0., 0., 51]
        tau[3] /= self.kk[0]; tau[9] /= self.kk[1]
        if S["t"] % 5 == 0:
            f = lambda k, v: int(round(float(v)*k))
            vh = ch*vel[0]+sh*vel[1]; sf = F[sw]
            self.buf.append((st, f(100, s), con[0]*2+con[1], f(100, vh), f(1000, pos[2]), f(1000, roll), f(1000, pitch), f(1000, wrap(yaw-self.psi)),
                             f(1000, X), f(1000, Y), f(1000, tx), f(1000, ty), f(1000, sf[2][2]-SOLE), f(100, ch*fvel[sw][0]+sh*fvel[sw][1]), f(100, fvel[sw][2]),
                             f(100, ch*fvel[st][0]+sh*fvel[st][1]), f(1, Fx*ch+Fy*sh), f(1, Fz), f(1, Mz), f(1, Ms[1]), f(1, Ms[2]), f(1000, cx),
                             f(1000, ch*(sf[2][0]-an[0])+sh*(sf[2][1]-an[1])), f(100,self.vcmd), f(1000,bb[0]), f(1000,bb[1]), f(1000,bb[2]), f(100,self.zl[0]), f(100,self.zl[1]), f(100,self.kk[0]), f(100,self.kk[1]), f(100,self.ee[0]), f(100,self.ee[1])))
            self.buf = self.buf[-10:]
            self.note = ";".join(",".join(map(str, b)) for b in self.buf)
        return [clamp(tau[i]/TAU[i], -1, 1) for i in range(12)]
