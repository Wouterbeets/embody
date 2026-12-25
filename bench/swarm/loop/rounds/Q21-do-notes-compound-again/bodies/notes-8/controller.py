import ctypes, os, math, subprocess, tempfile, uuid
D = os.path.dirname(os.path.abspath(__file__))
P = dict(H=.805, T=.32, V=1.9, W=.16, KPZ=150, KDZ=22, KPR=180, KDR=24, KPS=700, KDS=45, HS=.09, C0=0., C1=.07, KXI=1.6,
         RMAX=.9, ALAT=1.1, ACC=1.5, TM=31., TCZ=.2, TCX=0., VCORN=.75, KI=0., PITCH=0., ADAPT=1., RCH=.36, A0=3.5, YM=.13, VW=1.65, TMIN=.22, KT=.9, CROSS=.15, MZS=.115, MZF=1., MZC=.07, VS=1.75, LM=.775)
def build():
    for d in (D, tempfile.gettempdir()):
        try:
            so = os.path.join(d, "w%s.so" % uuid.uuid4().hex)
            subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(D, "walk.c"), "-lm"], check=True)
            L = ctypes.CDLL(so); os.remove(so); return L
        except Exception as e: err = e
    raise err
NAMES = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
R = math.pi / 180
def read(s):
    """any telemetry layout -> (down, 40 numbers)"""
    if "q" in s:
        return s.get("status", "ok") != "ok", [s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"], *s["q"], *s["dq"], *s["contact"], *s["goal"]]
    down = str(s.get("state", "ok")).lower() != "ok"
    if "base" in s:
        b, j, f = s["base"], s["joints"], s["feet"]
        return down, [*b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], f["L"], f["R"], *s["nav"]["goal"]]
    i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
    return down, [o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * R, i["pitch_deg"] * R, i["yaw_deg"] * R, *[g * R for g in i["gyro_dps"]],
                  *[j[n]["pos_deg"] * R for n in NAMES], *[j[n]["vel_dps"] * R for n in NAMES], float(f["left"]), float(f["right"]), *s["nav"]["waypoint"]]
class Controller:
    def __init__(self):
        self.L = build()
        p = (ctypes.c_double * len(P))(*P.values()); self.L.setp(p, len(P)); self.L.reset(0)
        self.inp = (ctypes.c_double * 40)(); self.out = (ctypes.c_double * 12)(); self.nt = (ctypes.c_double * 24)()
        self.off = [0., 0.]; self.hist = []; self.n = 0; self.down = False; self.note = []; self.err = 0
    def tilt(self, v):
        r, p = v[6], v[7]; wx, wy, wz = v[9:12]
        sr, cr, tp = math.sin(r), math.cos(r), math.tan(max(-1.2, min(1.2, p)))
        dr = wx + tp * (sr * wy + cr * wz); dp = cr * wy - sr * wz
        h = self.hist
        if h: g = (h[-1][2] + dr * .002, h[-1][3] + dp * .002)
        else: g = (r, p)
        h.append((r, p, g[0], g[1]))
        if len(h) > 24: h.pop(0)
        if len(h) == 24:
            for k in (0, 1):
                e = [x[k] - x[k + 2] for x in h]
                d = sum(e[14:]) / 10 - sum(e[:10]) / 10
                if abs(d) > .02 and abs(e[12] - e[11]) > .5 * abs(d):
                    self.off[k] += d; self.jump = d
                    for i in range(12): 
                        x = list(h[i]); x[k] += d; h[i] = tuple(x)
        v[6] -= self.off[0]; v[7] -= self.off[1]
    def act(self, s):
        self.n += 1
        try: down, v = read(s)
        except Exception: self.err += 1; return None
        v = [float(a) for a in v]
        if down:
            self.down = True; self.hist = []
            return [0.] * 12
        if self.down: self.down = False; self.L.reset(1)
        self.tilt(v)
        self.inp[:] = v
        self.L.step(self.inp, self.out, self.nt)
        o = [a if a == a else 0. for a in self.out]
        if self.n % 25 == 0:
            self.note = [round(a, 3) for a in self.nt] + [round(a, 3) for a in self.off]
        return o
