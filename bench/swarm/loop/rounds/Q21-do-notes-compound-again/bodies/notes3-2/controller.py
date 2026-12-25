import os, math, ctypes, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))

PARAMS = dict(V=2.0, T=.32, W=.20, H=.80, ZH=.075, ACC=1.2, TOE=.10, HEEL=.04, KC=2, MU=.76, MZ=0, WSW=1, WYAW=2, OFFMAX=.12,
              VW=1.65, SHV=1.7, RMAX=.7, ALAT=1.0, KZ=6.8, BOW=.20, PACE=81, LEARN=.3, WCOP=30, KP=500, KD=40, ZEND=-.005, LMAX=.80, KEEP=.2, WFP=.5, PB=.1, WLAT=4, LATS=.3, YK=100, AZL=-3, PRE=.05, PIN=0, EYT=.2, YST=1, DSL=.9, BND=.12, YA=.3)


def build():
    src = os.path.join(HERE, "wbc.c")
    d = tempfile.mkdtemp(prefix="so_", dir=HERE)
    so = os.path.join(d, "wbc.so")
    subprocess.check_call(["cc", "-O3", "-march=native", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", "-o", so, src, "-lm"])
    lib = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError:
        pass
    return lib


NAMES = [s + n for s in ("l_", "r_") for n in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
RAD = math.pi / 180


def look(d, k):
    """d['a.b'] or d['a']['b']"""
    if k in d:
        return d[k]
    for p in k.split("."):
        d = d[p]
    return d


class Controller:
    def __init__(self):
        self.lib = build()
        p = np.array(list(PARAMS.values()), float)
        self.lib.setp(p.ctypes.data_as(ctypes.c_void_p), len(p))
        self.lib.init()
        self.s = np.zeros(42)
        self.cmd = np.zeros(12)
        self.nt = np.zeros(48)
        self.ps, self.pc, self.pn = (a.ctypes.data_as(ctypes.c_void_p) for a in (self.s, self.cmd, self.nt))
        self.bias = [0., 0.]
        self.integ = [0., 0.]
        self.win = []
        self.cnt = 0
        self.note = []
        self.lay = 0
        self.lastt = None
        self.hist = []

    def parse(self, st):
        s = self.s
        if "roll" in st and "q" in st:
            s[0] = st["t"]
            s[1:4] = st["x"], st["y"], st["z"]
            s[4:7] = st["vx"], st["vy"], st["vz"]
            s[7:10] = st["roll"], st["pitch"], st["yaw"]
            s[10:13] = st["wx"], st["wy"], st["wz"]
            s[13:25] = st["q"]
            s[25:37] = st["dq"]
            s[37:39] = st["contact"]
            s[39:41] = st["goal"]
            ok = st.get("status", "ok")
        elif "base" in st or "base.pos" in st:
            self.lay = 2
            s[0] = st["seq"]
            s[1:4] = look(st, "base.pos")
            s[4:7] = look(st, "base.vel")
            s[7:10] = look(st, "base.rpy")
            s[10:13] = look(st, "base.gyro")
            s[13:25] = look(st, "joints.pos")
            s[25:37] = look(st, "joints.vel")
            s[37:39] = float(look(st, "feet.L")), float(look(st, "feet.R"))
            s[39:41] = look(st, "nav.goal")
            ok = st.get("state", "ok")
        else:
            self.lay = 3
            s[0] = st["seq"]
            s[1:4] = [look(st, "odom." + k) for k in ("x_m", "y_m", "z_m")]
            s[4:7] = look(st, "odom.v_mps")
            s[7:10] = [look(st, "imu." + k) * RAD for k in ("roll_deg", "pitch_deg", "yaw_deg")]
            s[10:13] = [v * RAD for v in look(st, "imu.gyro_dps")]
            j = st.get("joints")
            for i, n in enumerate(NAMES):
                if j is not None:
                    s[13 + i] = look(j, n + ".pos_deg") * RAD
                    s[25 + i] = look(j, n + ".vel_dps") * RAD
                else:
                    s[13 + i] = look(st, "joints." + n + ".pos_deg") * RAD
                    s[25 + i] = look(st, "joints." + n + ".vel_dps") * RAD
            s[37:39] = float(look(st, "feet.left")), float(look(st, "feet.right"))
            s[39:41] = look(st, "nav.waypoint")
            ok = st.get("state", "ok")
        s[41] = 1. if str(ok).lower() == "ok" else 0.

    def imu(self):
        s = self.s
        if s[41] < .5:
            self.win = []
            self.cnt = 0
            return
        r, p = s[7] - self.bias[0], s[8] - self.bias[1]
        wx, wy, wz = s[10], s[11], s[12]
        a = wy * math.sin(r) + wz * math.cos(r)
        dt = .002
        self.integ[0] += dt * (wx + a * math.tan(p))
        self.integ[1] += dt * (wy * math.cos(r) - wz * math.sin(r))
        w = self.win
        w.append((r - self.integ[0], p - self.integ[1]))
        if len(w) > 24:
            w.pop(0)
        if len(w) == 24:
            d = [(sum(v[i] for v in w[16:]) - sum(v[i] for v in w[:8])) / 8 for i in (0, 1)]
            self.cnt = self.cnt + 1 if max(abs(d[0]), abs(d[1])) > .02 else 0
            if self.cnt >= 9:
                self.bias = [self.bias[i] + d[i] for i in (0, 1)]
                self.win = []
                self.cnt = 0
        s[7] -= self.bias[0]
        s[8] -= self.bias[1]

    def act(self, state):
        try:
            self.parse(state)
        except Exception as e:
            self.note = ["parse", repr(e), str(state)[:300]]
            return None
        self.imu()
        self.lib.step(self.ps, self.pc, self.pn)
        if int(self.s[0]) % 10 == 0:
            n = self.nt
            self.hist.append([round(float(v), 3) for v in n[:46]])
            self.hist = self.hist[-5:]
            self.note = [round(b, 3) for b in self.bias] + [self.lay] + self.hist
        return self.cmd.tolist()
