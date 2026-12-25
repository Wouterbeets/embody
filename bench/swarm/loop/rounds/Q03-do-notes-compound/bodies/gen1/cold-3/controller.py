import ctypes, math, os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proto
from math import sin, cos, exp, sqrt, atan2, hypot
HERE = os.path.dirname(os.path.abspath(__file__))
G = 9.81
LIM = [90, 140, 180, 180, 110, 80] * 2

def _build():
    d = tempfile.mkdtemp(prefix="wbc")
    so = os.path.join(d, "wbc.so")
    subprocess.check_call(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "wbc.c"), "-lm"])
    return ctypes.CDLL(so)

def clip(x, a, b): return a if x < a else b if x > b else x
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi

class P:  # tunables
    vmax = 1.7; txm = 0.70; T = 0.31; z = 0.79; W = 0.25; H = 0.085; mu = 1.1

class Controller:
    def __init__(self):
        self.lib = _build()
        A = ctypes.c_double
        self.s = (A * 36)(); self.par = (A * 6)(31, 0.0, 0.18, 1.2, 1.1, 0.4)
        self.k = (A * 46)(); self.cop = (A * 3)(); self.tk = (A * 64)(); self.tau = (A * 12)(); self.qdd = (A * 18)(); self.fr = (A * 6)()
        self.att = None; self.inn = [0.0, 0.0]; self.nj = 0; self.settle = [0, 0]; self.n = -1; self.slow = -1.0; self.err = 0; self.odd = False; self.rd = proto.Reader(); self.msg = ''; self.msgn = 0
        self.last = dict(p=[0, 0, .91], v=[0.] * 3, r=[0.] * 3, w=[0.] * 3, q=[0, 0, -.12, .24, -.12, 0] * 2, dq=[0.] * 12, g=[4., 0.], c=[1, 1], ok=True)
        self.lim = (A * 12)(*LIM)
        self.note = []; self.buf = []
        self.bias = [0.0, 0.0]
        self.iz = 0.0
        self.lastt = None
        self.reset()

    def reset(self):
        self.st = None      # stance foot index
        self.v = [0.0, 0.0]; self.steps = 0
        self.hd = None

    def begin(self, stance, t):
        k = self.k; sw = 1 - stance
        self.st = stance; self.t0 = t; o = 18 * sw
        self.ref = [k[o], k[o + 1]]; self.rv = [k[o + 3], k[o + 4]]; self.z0 = k[o + 2]
        self.steps += 1; self.T = P.T

    def sense(self, S):
        """Any message layout -> the documented state"""
        if len(S) == 18 and "status" in S and "dq" in S and "goal" in S and "wx" in S and not self.odd:
            self.last = proto.std(S)
            return S
        self.odd = True
        for k in range(2):
            try:
                if self.rd.map is None: raise KeyError
                o = self.rd.read(S, self.last); break
            except Exception:
                self.rd.learn(S, self.last); self.msg = self.rd.log + " RAW " + repr(S); self.msgn = 60
        self.last = o; (x, y, z), (vx, vy, vz), (r, p, w), (wx, wy, wz) = o["p"], o["v"], o["r"], o["w"]
        return dict(x=x, y=y, z=z, vx=vx, vy=vy, vz=vz, roll=r, pitch=p, yaw=w, wx=wx, wy=wy, wz=wz, q=o["q"], dq=o["dq"], contact=o["c"], goal=o["g"], status="ok" if o["ok"] else "down")

    def act(self, S):
        self.n += 1
        try:
            S = self.sense(S)
            S = dict(S, t=self.n)
            u = self.step(S)
        except Exception as e:
            self.err += 1
            if self.err > 200: self.reset()
            self.note = "ERR " + repr(e)[:200]
            return None if self.err % 50 else [0.0] * 12
        self.err = 0
        if self.msgn > 0: self.msgn -= 1; self.note = self.msg[:4000]
        return u

    def jump(self, S):
        """A sudden step in the reported roll or pitch that the gyro does not show is a sensor offset."""
        if S["status"] != "ok" or self.att is None:
            self.att = [S["roll"] - self.bias[0], S["pitch"] - self.bias[1]] if S["status"] == "ok" else None
            self.inn = [0.0, 0.0]; self.nj = 0
            return
        ro, pi = self.att; wx, wy, wz = S["wx"], S["wy"], S["wz"]
        rate = (wx + math.tan(clip(pi, -1, 1)) * (sin(ro) * wy + cos(ro) * wz), cos(ro) * wy - sin(ro) * wz)
        self.nj += 1
        for i, raw in enumerate((S["roll"], S["pitch"])):
            pr = self.att[i] + rate[i] * 0.002
            d = raw - self.bias[i] - pr
            self.inn[i] += 0.12 * (d - self.inn[i])
            if abs(self.inn[i]) > 0.045 and self.nj > 100 and abs(self.inn[i]) < 0.6:
                self.settle[i] = 60          # follow the offset for 0.12 s, it may still be growing
            if self.settle[i] > 0:
                self.settle[i] -= 1
                self.bias[i] += 0.1 * d
                d *= 0.9
            self.att[i] = pr + 0.01 * d

    def step(self, S):
        self.jump(S)
        if S["status"] != "ok":
            self.reset(); self.lastt = S["t"]
            return [0.0] * 12
        t = S["t"] / 500.0
        s = self.s; k = self.k
        s[0] = S["x"]; s[1] = S["y"]; s[2] = S["z"]; s[3] = S["vx"]; s[4] = S["vy"]; s[5] = S["vz"]
        s[6] = S["roll"] - self.bias[0]; s[7] = S["pitch"] - self.bias[1]; s[8] = S["yaw"]
        s[9] = S["wx"]; s[10] = S["wy"]; s[11] = S["wz"]
        q = S["q"]; dq = S["dq"]
        for i in range(12): s[12 + i] = q[i]; s[24 + i] = dq[i]
        self.lib.kin(s, self.par, k)
        dt = 0.002
        yaw = s[8]
        con = S["contact"]
        if self.st is None:
            self.hd = yaw; self.t0 = t; self.steps = 0; self.sp = 0.0; self.isp = 0.2
            self.begin(0, t)
        T = self.T
        # --- velocity command
        gx = S["goal"][0] - s[0]; gy = S["goal"][1] - s[1]; gd = hypot(gx, gy) + 1e-6
        ga = atan2(gy, gx)
        e = wrap(ga - self.hd)
        self.hr = clip(3.0 * e, -1.0, 1.0)
        self.hd = wrap(self.hd + clip(3.0 * e, -1.0, 1.0) * dt)
        sp = P.vmax * clip(1.25 - 0.8 * abs(e), 0.3, 1.0)
        if self.steps <= 2: sp = min(sp, 0.5)
        if t < self.slow: sp = min(sp, 1.45)
        self.sp += clip(sp - self.sp, -2.5 * dt, 1.5 * dt)
        ch, sh = cos(self.hd), sin(self.hd)
        # --- phase
        ph = t - self.t0; sw = 1 - self.st
        if (con[sw] and ph > 0.6 * T) or ph > T + 0.12:
            self.begin(sw, t); ph = 0.0; sw = 1 - self.st; T = self.T
        st = self.st; a = 18 * st; o = 18 * sw
        sg = 1.0 if sw == 0 else -1.0
        Te = T - 0.02; rem = max(Te - ph, 0.0)
        c = k[36:42]
        w = sqrt(G / (c[2]))
        mh = k[42] * c[2]
        vex = c[3] + k[44] / mh - (c[0] - k[a]) / c[2] * c[5]; vey = c[4] - k[43] / mh - (c[1] - k[a + 1]) / c[2] * c[5]
        xi = [c[0] + vex / w, c[1] + vey / w]
        # desired dcm offset from stance foot centre at the end of the step (in heading frame)
        E = exp(w * Te); er = exp(w * rem)
        vfm = s[3] * ch + s[4] * sh
        if self.steps > 3: self.isp = clip(self.isp + 0.6 * (self.sp - vfm) * dt, -0.3, 0.3)
        vf = self.sp + self.isp * min(1.0, self.sp); vl = 0.0
        bx = vf * Te / (E - 1); by = vl * Te / (E - 1) - sg * P.W / (1 + E)   # dcm rel. to NEW foot at its start
        dx = xi[0] - k[a]; dy = xi[1] - k[a + 1]
        xf = dx * ch + dy * sh; xl = -dx * sh + dy * ch
        # reference now: starts at b(prev) grows to b*E
        refx = vf * Te / (E - 1) * E / er
        refl = (vl * Te / (E - 1) + sg * P.W / (1 + E)) * E / er
        cfx = clip(2.0 * (xf - refx), -0.095, 0.095); cfl = clip(2.5 * (xl - refl), -0.045, 0.045)
        # predict dcm at touchdown with this cop
        exf = cfx + (xf - cfx) * er; exl = cfl + (xl - cfl) * er
        tx = exf - bx; tl = exl - by
        if tx > P.txm and xf > cfx + 0.05 and ph < 0.7 * T:
            nr = math.log(max(1.0, (P.txm + bx - cfx) / (xf - cfx))) / w
            self.T = clip(ph + nr + 0.02, 0.25, P.T)
        # sideways pushes: step sooner rather than wider
        t0 = sg * tl
        if self.steps > 4 and (t0 < 0.08 or t0 > 0.45): self.slow = t + 1.0
        if ph < 0.7 * T and self.steps > 2:
            if t0 < 0.06: self.T = min(self.T, max(0.29, ph + 0.05))
            elif t0 > 0.58:
                xe = sg * (xl - cfl); need = 0.58 + sg * by - sg * cfl
                if xe > 0.03: self.T = min(self.T, clip(ph + 0.02 + math.log(max(1.0, need / xe)) / w, 0.25, P.T))
        tx = clip(tx, -0.6, 0.80); 
        cl = sg * (-(c[0] - k[a]) * sh + (c[1] - k[a + 1]) * ch + (-c[3] * sh + c[4] * ch) * rem)   # where the body will be
        tl = sg * clip(t0, 0.175, clip(cl + 0.42, 0.46, 0.85))
        if ph < 0.5 * T: tl = sg * max(sg * tl, 0.235)   # pass the standing foot at a distance
        tgt = [k[a] + tx * ch - tl * sh, k[a + 1] + tx * sh + tl * ch]
        # --- swing reference
        r = max(Te - ph, 0.05)
        acc = [0, 0]; am = 60 if T > 0.27 else 90
        for i in range(2):
            ac = 6 * (tgt[i] - self.ref[i]) / r**2 - 4 * self.rv[i] / r
            if ph > Te - 0.01: ac = -20 * self.rv[i]
            ac = clip(ac, -am, am)
            acc[i] = ac; self.rv[i] += ac * dt; self.ref[i] += self.rv[i] * dt
        u = min(ph / T, 1.0)
        sm = u * u * (3 - 2 * u); dsm = 6 * u * (1 - u) / T; ddsm = (6 - 12 * u) / T**2
        zr = self.z0 * (1 - sm) + P.H * 16 * u * u * (1 - u)**2 - 0.01 * sm
        zv = -(self.z0 + 0.01) * dsm + P.H * 32 * u * (1 - u) * (1 - 2 * u) / T
        za = -(self.z0 + 0.01) * ddsm + P.H * 32 * (1 - 6 * u + 6 * u * u) / T**2
        if ph > T: zr = -0.01 - 0.4 * (ph - T); zv = -0.4; za = 0
        tk = self.tk
        for i in range(64): tk[i] = 0.0
        # base orientation: errors in world axes
        cy, sy = cos(yaw), sin(yaw)
        er_ = -s[6]; ep = 0.03 + 0.02 * vf - s[7]; ey = wrap(self.hd - yaw)
        ox = 200 * (er_ * cy - ep * sy); oy = 200 * (er_ * sy + ep * cy); oz = 100 * ey
        cp = cos(s[7])
        R0 = self._wworld()
        tk[0] = ox - 25 * R0[0]; tk[1] = oy - 25 * R0[1]; tk[2] = oz - 18 * R0[2]
        tk[3] = tk[4] = 10.0; tk[5] = 3.0
        ez = P.z - s[2]
        self.iz = clip(self.iz + 20 * ez * dt, -1, 3)
        tk[6] = clip(120 * ez - 20 * s[5] + self.iz, -4, 8); tk[7] = 30.0
        px = k[a] + cfx * ch - cfl * sh; py = k[a + 1] + cfx * sh + cfl * ch
        tk[8] = w * w * (c[0] - px); tk[9] = w * w * (c[1] - py); tk[10] = tk[11] = 0.03; self.cop[0] = px; self.cop[1] = py; self.cop[2] = 0.02
        # feet
        for ft in range(2):
            b = 12 + 12 * ft; m = 18 * ft
            if ft == st:
                for i in range(3): tk[b + i] = -30 * k[m + 3 + i]; tk[b + 3 + i] = -30 * k[m + 6 + i]; tk[b + 6 + i] = 60.0; tk[b + 9 + i] = 6.0
                tr, tp = self._tilt(a)
                dr = tr - clip(tr, -.06, .06); dp = tp - clip(tp, -.06, .06)
                if 0.3 * T < ph < 0.8 * T and abs(tr) < .15 and abs(tp) < .15:
                    self.bias[0] += tr * dt / 0.4; self.bias[1] += tp * dt / 0.4
                tk[b + 3] -= 200 * (dr * cy - dp * sy); tk[b + 4] -= 200 * (dr * sy + dp * cy)
            else:
                tk[b] = acc[0] + clip(600 * (self.ref[0] - k[m]) + 45 * (self.rv[0] - k[m + 3]), -60, 60)
                tk[b + 1] = acc[1] + clip(600 * (self.ref[1] - k[m + 1]) + 45 * (self.rv[1] - k[m + 4]), -60, 60)
                tk[b + 2] = za + clip(600 * (zr - k[m + 2]) + 45 * (zv - k[m + 5]), -60, 60)
                R = k[m + 9:m + 18]
                # rotation error: desired Rz(hd)
                fy = self.hd + self.hr * (rem + 0.5 * T); xd = (cos(fy), sin(fy), 0.); yd = (-sin(fy), cos(fy), 0.); zd = (0., 0., 1.)
                er3 = [0., 0., 0.]
                for j, d in enumerate((xd, yd, zd)):
                    v = (R[j], R[3 + j], R[6 + j])
                    er3[0] += .5 * (v[1] * d[2] - v[2] * d[1]); er3[1] += .5 * (v[2] * d[0] - v[0] * d[2]); er3[2] += .5 * (v[0] * d[1] - v[1] * d[0])
                for i in range(3):
                    tk[b + 3 + i] = 500 * er3[i] - 40 * k[m + 6 + i]; tk[b + 6 + i] = (0.6, 0.6, 1.5)[i]; tk[b + 9 + i] = 0.03
        tk[36 + st] = 1.0
        tk[38] = P.mu; tk[39] = 0.9
        for i in range(12): tk[40 + i] = -5 * dq[i]; tk[52 + i] = 2e-4
        for ft in range(2):
            i = 6 * ft + 3; qk = q[i]
            if ft == st:
                if qk < 0.15: tk[40 + i] = 300 * (0.15 - qk) - 20 * dq[i]; tk[52 + i] = 2.0 * min(1.0, (0.15 - qk) / 0.1)
            elif qk < 0.4:
                tk[40 + i] = 400 * (0.5 - qk) - 20 * dq[i]; tk[52 + i] = 3.0 * min(1.0, (0.4 - qk) / 0.2)
        self.lib.solve(s, tk, self.lim, self.cop, self.tau, self.qdd, self.fr)
        out = [clip(self.tau[i] / LIM[i], -1, 1) for i in range(12)]
        if S["t"] % 5 == 0:
            self.buf = self.buf[-1:]
            sl, sp_ = self._tilt(o)
            self.buf.append([S["t"], st] + [round(float(x), 3) for x in (ph, vf, xf, refx, xl, refl, tx, tl, k[a + 2], self.iz, self.fr[3 * st + 2], *self._tilt(a),
                self.ref[0] - k[o], self.ref[1] - k[o + 1], zr - k[o + 2], k[o + 2], sl, sp_, s[6], s[7], ey, s[2], c[3] * ch + c[4] * sh, -c[3] * sh + c[4] * ch, *self.bias, *con,
                *q, *out, *s[3:6], *R0, *dq, *self.qdd)])
            self.note = self.buf
        return out

    def _tilt(self, a):
        R = self.k[a + 9:a + 18]  # foot z axis in world, expressed in heading frame -> roll, pitch of the foot
        zx, zy = R[2], R[5]; c, s = cos(self.s[8]), sin(self.s[8])
        return (-(-zx * s + zy * c), zx * c + zy * s)

    def _wworld(self):
        s = self.s
        cr, sr = cos(s[6]), sin(s[6]); cp, sp = cos(s[7]), sin(s[7]); cy, sy = cos(s[8]), sin(s[8])
        x, y, z = s[9], s[10], s[11]
        y1, z1 = cr * y - sr * z, sr * y + cr * z
        x2, z2 = cp * x + sp * z1, -sp * x + cp * z1
        return (cy * x2 - sy * y1, sy * x2 + cy * y1, z2)
