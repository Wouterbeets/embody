import ctypes, os, subprocess, tempfile
from math import asin, sin, cos, atan2, exp, sqrt, pi, hypot, radians, tan
HERE = os.path.dirname(os.path.abspath(__file__))
D2R = pi/180
NAMES = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll"]
LIM = [120, 190, 240, 240, 95, 60]*2
DT = 0.002
RAW = []


def build():
    src = os.path.join(HERE, "wbc.c")
    for d in (HERE, tempfile.gettempdir()):
        so = os.path.join(d, "wbc_%d_%d.so" % (os.getpid(), id(src) % 99991))
        try:
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"], check=True, capture_output=True)
            lib = ctypes.CDLL(so)
            try:
                os.remove(so)
            except OSError:
                pass
            return lib
        except Exception as e:
            err = e
    raise err


def wrap(a):
    return (a+pi) % (2*pi)-pi


def clip(x, a, b):
    return a if x < a else b if x > b else x


def parse(m):
    """any known layout -> (pos, vel, rpy, gyro, q, dq, contact, goal, ok)"""
    if "q" not in m and not RAW:
        RAW.append(repr(m))
    if "base" in m:
        b = m["base"]; j = m["joints"]; f = m["feet"]
        return (list(b["pos"]), list(b["vel"]), list(b["rpy"]), list(b["gyro"]), list(j["pos"])[::-1], list(j["vel"])[::-1],
                [int(f["L"]), int(f["R"])], m["nav"]["goal"], str(m.get("state", "ok")).lower() == "ok")
    if "imu" in m:
        i = m["imu"]; o = m["odom"]; j = m["joints"]; f = m["feet"]
        js = [j[s+n] for s in ("l_", "r_") for n in NAMES]
        return ([o["x_m"], o["y_m"], o["z_m"]], list(o["v_mps"]), [i["roll_deg"]*D2R, i["pitch_deg"]*D2R, i["yaw_deg"]*D2R],
                [g*D2R for g in i["gyro_dps"]], [k["pos_deg"]*D2R for k in js], [k["vel_dps"]*D2R for k in js],
                [int(f["left"]), int(f["right"])], m["nav"]["waypoint"], str(m.get("state", "ok")).lower() == "ok")
    return ([m["x"], m["y"], m["z"]], [m["vx"], m["vy"], m["vz"]], [m["roll"], m["pitch"], m["yaw"]], [m["wx"], m["wy"], m["wz"]],
            list(m["q"])[::-1], list(m["dq"])[::-1], [int(c) for c in m["contact"]], m["goal"], m["status"] == "ok")


class Controller:
    VMAX = 2.2
    ACC = 1.3
    T0 = 0.30
    WID = 0.20
    DROP = 0.8
    ZREF = 0.83
    CX = 0.0235
    TRUNK = [41.6, 0.0, 0.20, 1.5, 1.35, 0.47, 0.06]
    LEAN = 0.0
    VWEAK = 2.05

    def __init__(self):
        self.lib = build()
        self.S = (ctypes.c_double*36)(); self.P = (ctypes.c_double*7)(); self.O = (ctypes.c_double*46)()
        self.F = (ctypes.c_double*40)(); self.X = (ctypes.c_double*35)()
        self.off = [0.0, 0.0]; self.hist = []; self.tick = 0; self.bx = 0.09; self.tg = None
        self.kg = [1.0, 1.0]; self.kn = [1.0, 1.0]; self.ae = 0.0; self.weak = 0.0; self.MH = (ctypes.c_double*342)(); self.mt = self.TRUNK[0]; self.falls = 0
        self.prog = 0.0; self.lg = None; self.log = []; self.note = []; self.was_down = False
        self.reset()

    def reset(self):
        self.zo = None; self.em = 0.0; self.slow = 0.0; self.low = 0.0; self.zup = 0.0; self.ph = 0.0; self.vh = []; self.fe = (0, 0, 0)
        self.mode = "init"; self.ts = 0.0; self.hist = []; self.vd = 0.0; self.r = 0.0; self.steps = 0; self.heel = False; self.bx = 0.09
        self.first = getattr(self, "first", 0)

    # ---- tilt sensor repair
    def tilt(self, rpy, w):
        r, p = rpy[0], rpy[1]
        ri = w[0]+tan(p)*(w[1]*sin(r)+w[2]*cos(r)); pi_ = w[1]*cos(r)-w[2]*sin(r)
        if not self.hist:
            self.ir = r; self.ip = p; self.hist = [(0.0, 0.0)]
        self.ir += ri*DT; self.ip += pi_*DT
        self.hist.append((r-self.ir, p-self.ip))
        if len(self.hist) > 24:
            self.hist.pop(0)
            H = self.hist
            a = [sum(h[k] for h in H[:8])/8 for k in (0, 1)]
            b = [sum(h[k] for h in H[-8:])/8 for k in (0, 1)]
            d = [b[0]-a[0], b[1]-a[1]]
            self.jd = d
            if abs(d[0]) > 0.02 or abs(d[1]) > 0.02:
                # wait until the jump is centred
                self.jc = getattr(self, "jc", 0)+1
                if self.jc >= 6:
                    self.off[0] += d[0]; self.off[1] += d[1]; self.jc = 0; self.hist = []
            else:
                self.jc = 0
        rpy[0] -= self.off[0]; rpy[1] -= self.off[1]

    def act(self, m):
        pos, vel, rpy, w, q, dq, con, goal, ok = parse(m)
        self.tick += 1
        self.now = m["t"] if "t" in m else m.get("seq", self.tick)
        # own count of the metres gained; there is nothing to earn beyond 80
        g = (goal[0], goal[1])
        if g == self.lg:
            d = hypot(g[0]-pos[0], g[1]-pos[1]); self.prog += self.ld-d; self.ld = d
        else:
            self.lg = g; self.ld = hypot(g[0]-pos[0], g[1]-pos[1])
        if not ok:
            if not self.was_down:
                self.falls += 1
            self.was_down = True
            self.reset()
            return [0.0]*12
        self.was_down = False
        self.tilt(rpy, w)
        S = self.S
        S[0:3] = pos; S[3:6] = vel; S[6:9] = rpy; S[9:12] = w; S[12:24] = q; S[24:36] = dq
        P = self.P; P[0:7] = self.TRUNK; P[0] = self.mt
        self.lib.wbc_update(S, P, self.O)
        O = list(self.O)
        com = O[0:3]; cv = O[3:6]; H = O[6:9]; M = O[9]
        ft = [O[10:28], O[28:46]]
        yaw = rpy[2]
        if self.mode == "init":
            self.mode = "stand"; self.ts = 0.0; self.z0 = pos[2]; self.psi = yaw; self.st = self.first
            self.zi = 0.0
        self.ts += DT
        # heading and speed
        if self.mode == "walk":
            dx, dy = goal[0]-pos[0], goal[1]-pos[1]
            dist = hypot(dx, dy); e = wrap(atan2(dy, dx)-self.psi)
            self.steer(e, dist)
        else:
            self.r = 0.0; e = 0.0
        self.psi += self.r*DT
        st = self.st; sw = 1-st
        zc = com[2]; om = sqrt(9.81/zc)
        T = self.T0; E = exp(om*T)
        s = ft[st]
        if self.mode == "walk":
            if not self.heel:
                self.sf = s
                ah = ((complex(com[0], com[1])-complex(s[0], s[1]))*complex(cos(self.psi), -sin(self.psi))).real; qa = q[4+6*st]
                if self.ts > 0.02 and (ah > self.HX and qa < self.HEEL or ah > 0.05 and qa < -0.765 or ah > 0.1 and self.ts > 0.6*T and q[3+6*st] < 0.25):
                    self.heel = True
            else:
                s = self.sf
        # momentum about the stance sole
        mvx, mvy, mvz = M*cv[0], M*cv[1], M*cv[2]
        if self.mode == "stand":
            vx, vy = cv[0], cv[1]
        else:
            hx = H[0]-(s[1]*mvz-s[2]*mvy); hy = H[1]-(s[2]*mvx-s[0]*mvz)
            vx, vy = hy/(M*zc), -hx/(M*zc)
        xi = complex(com[0]+vx/om, com[1]+vy/om)
        F = self.F
        sg = 1 if st == 0 else -1  # left stance: +1
        ps = self.psi
        if self.mode == "stand":
            u = complex(cos(ps), sin(ps))
            mid = complex((ft[0][0]+ft[1][0])/2, (ft[0][1]+ft[1][1])/2)
            sp = complex(s[0], s[1])+u*self.CX
            tgt = mid+u*self.CX
            t1 = 0.35
            if self.ts > t1:
                k = clip((self.ts-t1)/0.25, 0, 1)
                go = sp-1j*sg*u*self.WID/(E+1)
                tgt = tgt+(go-tgt)*k
            p = xi+(xi-tgt)*1.5
            d = (p-mid)/u
            p = mid+u*complex(clip(d.real, -0.035, 0.08), clip(d.imag, -0.14, 0.14))
            c = clip(self.ts/0.5, 0, 1); c = c*c*(3-2*c)
            zr = self.z0+(self.ZREF-self.z0)*c
            F[0] = F[1] = 1; F[9] = -1; F[27:30] = [0.092, -0.046, 0.048]
            err = xi-tgt
            if self.ts > t1+0.25 and abs(((xi-tgt)/u).imag) < 0.02 or self.ts > 1.2:
                self.mode = "walk"; self.lift(ft)
        if self.mode == "walk":
            st = self.st; sw = 1-st; s = self.sf if self.heel else ft[st]; sg = 1 if st == 0 else -1
            zr = self.ZREF+self.zup-self.low
            fy = atan2(s[9], s[6]); uf = complex(cos(fy), sin(fy))
            um = ps+self.r*(T/2-self.ts)  # direction of this step
            u = complex(cos(um), sin(um))
            rot = complex(cos(self.r*T), sin(self.r*T))
            bl = self.WID/(E+1)
            b0 = u*(self.vd*T/(E-rot)-1j*sg*bl)
            cxl = [self.CX+(0.035*self.weak if self.kn[k] < 0.72 else 0.0) for k in (0, 1)]
            p0 = complex(s[0], s[1])+uf*cxl[st]
            tc = min(self.ts, T)
            self.ph = min(self.ph+DT/self.Tn, 1.0)
            xr = p0+b0*exp(om*tc)
            err = xi-xr
            p = self.cop(xi, xr, p0, uf)
            # predict to touchdown
            rem = (1-self.ph)*self.Tn
            x = xi; N = 6
            if rem > 0:
                h = rem/N; eh = exp(om*h)
                for i in range(N):
                    xrr = p0+b0*exp(om*(tc+i*h)); pp = self.cop(x, xrr, p0, uf)
                    x = pp+(x-pp)*eh
            u2 = u*rot
            b1 = u2*(self.vd*T/(E-rot)+1j*sg*bl)
            tgt = x-b1
            ypsi = um+self.r*T; uy = complex(cos(ypsi), sin(ypsi))
            tgt -= uy*(cxl[sw]+self.bx)
            if self.ts <= 0.05 < self.ts+DT and self.steps > 1:
                self.bx = clip(self.bx-(0.3 if (err/u).real < 0 else 0.5)*(err/u).real, -0.05, 0.13)
            tgt = self.tg = tgt if self.tg is None else self.tg+(tgt-self.tg)*0.12
            # keep feet apart and reachable
            d = (tgt-complex(s[0], s[1]))/u
            lat = -sg*d.imag
            lat = clip(lat, 0.145-0.12*clip((d.real-0.28)/0.15, 0, 1), 0.58)
            lat0 = -sg*((complex(*self.sp)-complex(s[0], s[1]))/u).imag
            self.gap = clip(0.20+0.15*min(abs(wrap(self.psi-yaw)), 0.3)-0.5*(lat+lat0), 0, 0.14)
            self.dmax = d.real
            self.Tn = clip(T*(1-0.8*max(0.0, d.real-0.58)-0.6*max(0.0, lat-0.32)), 0.80*T, T)*(1-(0.13*self.weak if self.kn[st] < 0.72 else 0))
            self.low += (clip(0.6*(d.real-0.52), 0, 0.06)-self.low)*DT/0.04
            hipx = ((complex(pos[0]+vel[0]*rem, pos[1]+vel[1]*rem)-complex(s[0], s[1]))/u).real
            zh = min(pos[2], zr)-0.135
            rmax = hipx+sqrt(max(0.824**2-zh*zh, 0.04))
            d = complex(clip(d.real, -0.6, clip(rmax, 0.45, 0.80)), -sg*lat)
            tgt = complex(s[0], s[1])+d*u
            self.swing(ft[sw], tgt, ypsi, self.Tn, sg, uy)
            F[st] = 1; F[sw] = 0; F[9] = sw; F[27:30] = [0.096, -0.049, 0.052]
            self.tgt = tgt
            if (con[sw] and (self.ph > 0.93 or self.ph > 0.6 and hypot(self.fe[0], self.fe[1]) < 0.22)) or self.ts > T+0.15:
                self.touch = self.ts
                self.st = sw; self.steps += 1; self.lift(ft)
        if self.weak > 0.4 and not self.icy:
            self.wk = True; self.mu = 0.6  # a weak knee also makes the feet twist; that is not ice
        if self.mode == "walk" and self.ts > 0.05 and con[self.st] and not self.heel and not self.wk:
            f = ft[self.st]
            ex = min(hypot(f[3], f[4])+0.05*abs(f[17]), 1.3)-0.3
            if ex > 0.15:
                self.mu = max(self.mu-2.0*(ex-0.15)*DT, 0.23)
                if self.mu < 0.38:
                    self.icy = True
            else:
                self.mu = min(self.mu+(0.01 if self.icy else 0.3)*DT, 0.6)
        em = clip((abs(err)-0.10)/0.06, 0, 1) if self.mode == "walk" and self.ts > 0.02 else 0.0
        self.em = max(em, self.em-DT/0.15)
        self.slow = max(self.em, self.slow-DT/1.2)
        # trunk
        cy, sy = cos(yaw), sin(yaw); cr, sr = cos(rpy[0]), sin(rpy[0]); cp, sp_ = cos(rpy[1]), sin(rpy[1])
        a1 = w[1]*sr+w[2]*cr; wyy = w[1]*cr-w[2]*sr
        wxx = cp*w[0]+sp_*a1; wzz = -sp_*w[0]+cp*a1
        ar = -160*rpy[0]-24*wxx; ap = 160*(self.LEAN-rpy[1])-24*wyy
        F[2] = cy*ar-sy*ap; F[3] = sy*ar+cy*ap; F[4] = 100*wrap(self.psi-yaw)+18*(self.r-wzz)
        do = com[2]-pos[2]
        if self.zo is None:
            self.zo = do
        self.zo += (do-self.zo)*DT/0.3
        F[5] = clip(22*(clip(6.8*(zr+self.zo-com[2]), -0.5, 0.35)-cv[2]), -6, 8)
        for l in (0, 1):
            qk, dk = q[3+6*l], dq[3+6*l]
            ar_ = dk*dk/(2*max(qk-0.05, 0.03)) if dk < 0 else 0.0
            F[31+2*l] = ar_ if ar_ > 50 else (400*(0.08-qk)-40*dk if qk < 0.08 else -1e4)
            dk = dq[4+6*l]
            F[34+l] = -50*dk-625*(q[4+6*l]+0.765) if (l != self.st or self.heel) and self.mode == "walk" else -1e4
            F[36+l] = 1.0 if self.heel and l == self.st else 0.0
        F[38] = self.PMAX
        F[6] = p.real; F[7] = p.imag; F[8] = self.mu
        F[16] = self.kg[0]; F[17] = self.kg[1]
        F[18:23] = [20-8*self.em, 100, 1.0+1.5*self.em, 30, 1.0]
        F[23] = F[24] = 0; F[32] = 5.0 if self.ph < 0.55 else 15.0; F[25] = 300; F[26] = 20; F[30] = 3
        it = self.lib.wbc_solve(F, self.X)
        X = self.X
        self.lib.wbc_M(self.MH); self.Mz = [v/M for v in self.MH[36:54]]; self.hz = self.MH[326]/M-9.81
        if it < 0:
            return None
        self.adapt(cv[2], X, q, M)
        cmd = [clip(X[j]/LIM[j]*(self.kg[0] if j == 3 else self.kg[1] if j == 9 else 1), -1, 1) for j in range(12)]
        if self.tick % 10 == 0:
            d = err/complex(cos(ps), sin(ps))
            j = max(range(12), key=lambda k: abs(cmd[k])); f = ft[self.st]; pr = (p-complex(f[0], f[1]))/complex(cos(ps), sin(ps))
            self.log.append([round(v, 3) for v in (self.st if self.mode == "walk" else -1, self.ts, d.real, d.imag, pr.real, pr.imag, self.r, self.psi-yaw,
                             it, X[30]+X[31], j, cmd[j], rpy[0], rpy[1], pos[2], cv[2], self.fe[0], self.fe[1], float(self.heel), asin(clip(-f[12], -1, 1)), q[3+6*self.st], cv[0]*cos(ps)+cv[1]*sin(ps))])
            self.log = self.log[-5:]
            self.note = [self.log, [round(v, 3) for v in (*self.off, *self.kg, self.mt, self.bx, self.ae, *getattr(self, "jd", (0, 0)), self.prog, self.vd)], [round(self.mu, 3), int(self.icy)]]
            if RAW and self.rawn < 30:
                self.note.append(RAW[0]); self.rawn += 1
        return cmd[::-1]

    dbg = ()
    mu = 0.6
    icy = False
    wk = False
    swp = 0.0
    PEND = -0.08
    HS = 1.0
    heel = False
    HEEL = -0.68
    HX = 0.14
    PMAX = 0.22
    rawn = 0

    def steer(self, e, dist):
        rm = 0.3 if self.icy else 0.7
        weak = clip((0.72-min(self.kn))/0.12, 0, 1)
        self.weak += (weak-self.weak)*DT/0.3; weak = self.weak; self.zup = 0.01*weak
        v = (self.VMAX+(self.VWEAK-self.VMAX)*weak)*clip(1.15-0.6*abs(e), 0.45, 1.0)*(1-0.15*self.slow)
        v = min(v, 5.5*self.mu)
        v -= 0.12*clip((self.mt-46)/4, 0, 1)
        need = (81.0-self.prog)/max(40.0-self.now*DT, 0.5)
        v = min(v, max(1.2, 1.1*need+0.15))
        if abs(e) > 0.6:
            a = 2*dist*sin(min(abs(e), pi/2))-1.5
            if a > 0:  # widest circle that still passes within 0.75 m of the goal
                R = max(dist*dist-0.56, 0.1)/a; k = 1-0.5*self.slow
                v = min(v, max(0.4, min(rm*k*R, sqrt(1.1*k*R))))
        rm = min(rm, 1.1/max(v, 0.5))
        k = clip(self.steps/6, 0, 1)
        rd = clip(2.5*e, -rm, rm)*k*(1-0.5*self.slow)
        ra = 0.8 if self.icy else 2
        self.r += clip(rd-self.r, -ra*DT, ra*DT)
        self.vd += clip(v-self.vd, -0.8*DT, self.ACC*DT)

    def adapt(self, vz, X, q, M):
        if self.mode != "walk":
            self.vh = []; return
        h = self.vh; h.append((vz, (sum(self.Mz[k]*X[12+k] for k in range(18))+self.hz)))
        if len(h) > 14:
            h.pop(0)
        if self.ts < 0.05 or len(h) < 14:
            return
        i = self.st; tau = -X[3+6*i]
        if self.heel or q[4+6*i] < -0.72 or tau < 47 or q[3+6*i] < 0.4:
            return
        m0 = (h[0][0]+h[1][0]+h[2][0])/3; m1 = (h[-1][0]+h[-2][0]+h[-3][0])/3
        e = (m1-m0)/(11*DT)-sum(x[1] for x in h[1:-2])/11
        self.ae = e
        g = e*M*0.1728*sin(q[3+6*i])/sqrt(0.36+0.3456*cos(q[3+6*i]))/max(tau, 80)
        s = clip(self.kn[i]+0.03*clip(g, -0.7, 0.7)*self.kn[i], 0.36, 1.1)
        self.kn[i] = s
        k = max(self.kn)
        if k < 0.98 and min(self.kn) > 0.6*k:
            m1 = min(self.mt+0.02*(0.98-k)*M, 54.5); f = 1+1.3*(m1-self.mt)/M; self.mt = m1
            self.kn = [min(v*f, 1.1) for v in self.kn]; self.kg = [1/v for v in self.kn]; s = self.kn[i]
        elif k > 1.03 and self.mt > 41.6:
            self.mt = max(self.mt-0.02*(k-1.03)*M, 41.6)
        self.kg[i] = 1/s

    def cop(self, xi, xr, p0, uf):
        d = (p0-uf*0+(xi-xr)*2.0-p0)/uf
        return p0+uf*complex(clip(d.real, -0.068, 0.04 if self.weak > 0.5 and self.kn[self.st] < 0.72 else 0.069), clip(d.imag, -0.04, 0.04))

    def lift(self, ft):
        f = ft[1-self.st]
        self.ts = 0.0; self.heel = False
        self.sp = [f[0], f[1]]; self.sz0 = f[2]; self.tg = None; self.ph = 0.0; self.Tn = self.T0; self.yf0 = atan2(f[9], f[6]); self.vh = []

    def swing(self, f, tgt, ypsi, T, sg, uy):
        rem = 1-self.ph; g = (tgt.real, tgt.imag); a = [0, 0, 0]
        T = T*self.HS; sh = min(1.0, self.ph/self.HS); th = pi*sh; s = self.ph
        B = -sg*1j*uy*(0.025+0.08*max(0.0, sg*self.r)+self.gap); B = (B.real, B.imag)
        b0 = 16*s*s*(1-s)**2; b1 = 32*s*(1-s)*(1-2*s)/T; b2 = 32*(1-6*s+6*s*s)/T**2
        s0 = 0.5-0.5*cos(th); s1 = 0.5*pi/T*sin(th); s2 = 0.5*(pi/T)**2*cos(th) if sh < 1 else 0.0
        for i in range(2):
            d = g[i]-self.sp[i]
            a[i] = d*s2+B[i]*b2+500*(self.sp[i]+d*s0+B[i]*b0-f[i])+40*(d*s1+B[i]*b1-f[3+i])
        h = 0.075; T = T/self.HS
        if s < 1:
            self.over = 0.0
            z = h*16*s*s*(1-s)**2-0.012*s**8; zv = (h*32*s*(1-s)*(1-2*s)-0.096*s**7)/T; za = h*32*(1-6*s+6*s*s)/T**2
            z += self.sz0*(1-s)**3
        else:
            self.over = getattr(self, 'over', 0)+DT
            z = -0.012-self.DROP*self.over; zv = -self.DROP; za = 0
        a[2] = clip(za+600*(z-f[2])+45*(zv-f[5]), -150, 150)
        F = self.F; F[10:13] = a
        yf = atan2(f[9], f[6])
        e = complex(f[0]-tgt.real, f[1]-tgt.imag)/complex(cos(ypsi), sin(ypsi)); self.fe = (e.real, e.imag, f[2]-z)
        self.swp = -asin(clip(f[12], -1, 1)); pt = 700*self.PEND*clip((s-0.4)/0.3, 0, 1); F[13] = 700*f[11]-45*f[15]-pt*f[9]; F[14] = -700*f[8]-45*f[16]+pt*f[6]; F[15] = 500*wrap(self.yf0+wrap(ypsi-self.yf0)*s0-yf)-40*(f[17]-wrap(ypsi-self.yf0)*s1)
