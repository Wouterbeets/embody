import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
D = math.pi / 180
NAMES = "T H W CLR KPO KDO KPZ KDZ KPS KDS KPF KDF MB CZ IXX IYY IZZ CX KCOP COPX MU MZ TDZ SEND KV FPITCH ZLEAD MINL".split()
PAR = dict(T=.31, H=.80, W=.15, CLR=1.0, KPO=150, KDO=22, KPZ=120, KDZ=20, KPS=600, KDS=45, KPF=500, KDF=40,
           MB=31, CZ=.18, IXX=1.1, IYY=1.0, IZZ=.35, CX=0., KCOP=.25, COPX=.03, MU=.7, MZ=.12, TDZ=.25, SEND=1.0,
           KV=.004, FPITCH=0.0, ZLEAD=1.2, MINL=.13)
VMAX = 1.95
def build():
    src = os.path.join(HERE, "w.c")
    for d in (HERE, tempfile.gettempdir()):
        try:
            fd, so = tempfile.mkstemp(suffix=".so", dir=d); os.close(fd)
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"], check=True)
            lib = ctypes.CDLL(so); os.unlink(so); return lib
        except Exception as e:
            err = e
    raise err
def wrap(a): return (a + math.pi) % (2 * math.pi) - math.pi
JN = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
def g(d, path):
    for k in path.split("."):
        if k in d if isinstance(d, dict) else False: d = d[k]
        else: return None
    return d
def read(s):
    """-> pos, vel, rpy, gyro, q, dq, contact, goal, ok"""
    if "base" in s:
        b = s["base"]; f = s["feet"]
        return (b["pos"], b["vel"], b["rpy"], b["gyro"], s["joints"]["pos"], s["joints"]["vel"], (f["L"], f["R"]), s["nav"]["goal"], str(s["state"]).lower() == "ok")
    if "imu" in s:
        i = s["imu"]; o = s["odom"]; j = s["joints"]; f = s["feet"]
        return ((o["x_m"], o["y_m"], o["z_m"]), o["v_mps"], [i[k] * D for k in ("roll_deg", "pitch_deg", "yaw_deg")], [w * D for w in i["gyro_dps"]],
                [j[n]["pos_deg"] * D for n in JN], [j[n]["vel_dps"] * D for n in JN], (f["left"], f["right"]), s["nav"]["waypoint"], str(s["state"]).lower() == "ok")
    return ((s["x"], s["y"], s["z"]), (s["vx"], s["vy"], s["vz"]), (s["roll"], s["pitch"], s["yaw"]), (s["wx"], s["wy"], s["wz"]), s["q"], s["dq"], s["contact"], s["goal"], str(s["status"]).lower() == "ok")
class Controller:
    def __init__(self):
        self.L = build(); self.p = dict(PAR); self.setp()
        self.out = np.zeros(12); self.dbg = np.zeros(64); self.cmd = np.zeros(10); self.con = np.zeros(2, np.int32)
        self.n = 0; self.note = []; self.off = np.zeros(2); self.fresh = True; self.down = False
        self.gain = [1., 1.]; self.hist = []; self.falls = 0; self.L.kreset(1); self.upset = 0.; self.zi = 0.; self.weak = False
    def setp(self):
        a = np.zeros(40)
        for i, k in enumerate(NAMES): a[i] = self.p[k]
        self.L.setpar(a.ctypes.data_as(ctypes.c_void_p))
    def start(self, rpy):
        self.L.reset(); self.L.kreset(1); self.upset = 0.; self.zi *= .5; self.fresh = False; self.psi = rpy[2]; self.dpsi = 0.; self.v = 0.; self.vadd = 0.; self.vact = 0.; self.age = 0.; self.fq = None
        self.est = np.array(rpy, float) ; self.est[:2] -= self.off; self.inn = []
    def act(self, s):
        dt = .002; self.n += 1
        pos, vel, rpy, gy, q, dq, con, goal, ok = read(s)
        if not ok:
            if not self.down: self.falls += 1
            self.down = True; self.fresh = True; return self.zero()
        self.down = False
        if self.fresh: self.start(rpy)
        self.age += dt
        self.attitude(rpy, gy)
        self.steer(pos, goal)
        va = vel[0] * math.cos(self.psi) + vel[1] * math.sin(self.psi)
        self.vact += 2 * .002 / .3 * (va - self.vact)
        if self.dbg[0] > .5 and self.v > .8: self.vadd = min(.45, max(-.4, self.vadd + .002 * .8 * (self.v - .15 * (self.v < VMAX - .3) - self.vact)))
        c = self.cmd; c[0] = self.psi; c[1] = self.dpsi; c[2] = self.v + self.vadd + (max(0., min(.1, .5 * (self.v - self.vact))) if self.v > 1.3 else 0.) + .6 * max(0., min(.6, self.vact - self.v - .15)); c[3] = c[4] = 1.; c[6] = 0.; c[7] = self.zi; c[8] = 0.; c[9] = .345
        self.con[0] = int(con[0]); self.con[1] = int(con[1])
        pos = np.array(pos, float); vel = np.array(vel, float); q = np.array(q, float); dq = np.array(dq, float)
        if self.fq is None: self.fq = q.copy(); self.fp = pos.copy()
        self.fq += .002 * dq; self.fq += .08 * (q - self.fq)
        self.fp += .002 * vel; self.fp += .06 * (pos - self.fp)
        a = [self.fp, vel, self.est, np.array(gy, float), self.fq, dq]
        P = lambda z: z.ctypes.data_as(ctypes.c_void_p)
        self.L.act(*[P(z) for z in a], P(self.con), P(c), P(self.out), P(self.dbg))
        self.adapt(pos)
        self.log(pos, vel, rpy, con, q, dq)
        return self.out.tolist()
    def adapt(self, pos):
        d = self.dbg
        if d[0] < .5: return
        st, tp = d[1], d[2]
        # foot flat on the floor: its tilt, as computed, is what is wrong with the tilt sensor
        if .06 < tp < .24 and abs(d[28]) < .06 and abs(d[29]) < .06 and self.age > 1.2 and self.upset <= 0 and abs(wrap(self.est[2] - self.psi)) < .15:
            e = .002 / 1.2 * np.array([d[29], d[28] + .002]); self.off += e; self.est[:2] -= e
        self.zi = min(1.5, max(-1., self.zi + .002 * 25 * (d[25] - pos[2]))) if self.upset <= 0 and self.v > .8 else self.zi
        k = d[36:38]; self.gain = [1. if x > .82 else max(.42, float(x)) for x in k]
        self.weak = min(self.gain) < 1.
        dy = wrap(self.est[2] - self.psi)
        if abs(dy) > .2: self.psi += .002 * 4 * (dy - math.copysign(.2, dy))
        if self.v > 1.2 and (abs(dy) > .2 or self.vact > 2.2): self.upset = 1.2
        self.upset -= .002
    def log(self, pos, vel, rpy, con, q, dq):
        """compact log: 2 characters per number, 10 samples per note"""
        if self.n % 5 == 0:
            d = self.dbg; r = []
            v = [*d[:3], *d[6:8], *d[10:14], *(d[14:20]), d[20] * .05, *(d[21:24] * .001), d[24], *(d[26:28] * .05), *d[28:32], *(d[33:36]), *d[36:38], *self.fp, *vel, *self.est, self.psi, self.v, self.dpsi, *self.off, *self.gain, *con, *self.out, *q, *(dq * .1)]
            for x in v:
                k = int(round((float(x) + 5) * 800)) % 8000; r.append(chr(35 + k // 90) + chr(35 + k % 90))
            self.hist.append("".join(r).replace("\\", "!"))
            if len(self.hist) > 10: self.hist.pop(0)
            self.note = "~".join(self.hist)
    def zero(self): return [0.] * 12
    def attitude(self, rpy, gy):
        r, p, _ = self.est; cr, sr = math.cos(r), math.sin(r); k = gy[1] * sr + gy[2] * cr
        self.est += .002 * np.array([gy[0] + k * math.tan(p), gy[1] * cr - gy[2] * sr, k / math.cos(p)])
        e = np.array([rpy[0] - self.off[0] - self.est[0], rpy[1] - self.off[1] - self.est[1], wrap(rpy[2] - self.est[2])])
        self.inn.append(e)
        if len(self.inn) > 12: self.inn.pop(0)
        if self.age > .1 and len(self.inn) == 12:
            m = np.mean(self.inn[-8:], 0)[:2]
            if np.max(np.abs(m)) > .025 and np.max(np.abs(np.mean(self.inn[-3:], 0)[:2] - m)) < .01:
                self.off += m; e[:2] -= m; self.inn = []
        self.est += e * np.array([.004, .004, .02])
    def steer(self, pos, goal):
        dt = .002
        dx, dy = goal[0] - pos[0], goal[1] - pos[1]; dist = math.hypot(dx, dy)
        err = wrap(math.atan2(dy, dx) - self.psi)
        walking = self.dbg[0] > .5
        vt = (1.85 if self.weak else VMAX) * (min(1., 1.25 - .6 * abs(err)) if abs(err) < 1.1 else .3)
        if self.upset > 0: vt = min(vt, 1.5)
        vt -= .5 * abs(self.dpsi)
        if not walking: vt = 0.
        self.v += max(-.7 * dt, min((1.4 if self.v < 1.4 else .8) * dt, vt - self.v))
        rm = min(1.1, 1.0 / max(self.v, .5)) * min(1., self.v / .5)
        want = max(-rm, min(rm, 2.0 * err))
        self.dpsi += max(-2 * dt, min(2 * dt, want - self.dpsi))
        self.psi += self.dpsi * dt
