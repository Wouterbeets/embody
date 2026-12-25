import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
_lib = None
NAMES = "V T W ZP PIV KCP CPF CPB CPS HSW WYAW ACC RMAX MU WSW PASS PITCH WCOP LAT PACE CAUT KZ WSL".split()
PARAMS = dict(WSW=1.5, WSL=2.5, WYAW=2.5, MU=0.8, CPB=0.05, CPF=0.08, WCOP=80, PIV=0.035, V=2.4, ZP=0.812, CPS=0.042)


def lib():
    global _lib
    if _lib is None:
        src = os.path.join(HERE, "wbc.c")
        for base in (HERE, None):
            try:
                d = tempfile.mkdtemp(prefix="b_", dir=base)
                so = os.path.join(d, "wbc.so")
                subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"], check=True)
                _lib = ctypes.CDLL(so)
                break
            except OSError:
                continue
        _lib.ctl_new.restype = ctypes.c_void_p
        _lib.ctl_ev.restype = ctypes.c_char_p
        try:
            os.remove(so)
            os.rmdir(d)
        except OSError:
            pass
    return _lib


JN = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
RAD = math.pi / 180


def read(s):
    """any known layout -> (41 numbers, down)"""
    if "status" in s:
        c, g = s["contact"], s["goal"]
        return [s["t"], s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"],
                *s["q"], *s["dq"], c[0], c[1], g[0], g[1]], s["status"] != "ok"
    down = str(s.get("state", "ok")).lower() != "ok"
    j = s["joints"]
    if "base" in s:
        b, f, g = s["base"], s["feet"], s["nav"]["goal"]
        return [s["seq"], *b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], float(f["L"]), float(f["R"]), g[0], g[1]], down
    i, o, f, g = s["imu"], s["odom"], s["feet"], s["nav"]["waypoint"]
    return [s["seq"], o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * RAD, i["pitch_deg"] * RAD, i["yaw_deg"] * RAD,
            *[w * RAD for w in i["gyro_dps"]], *[j[n]["pos_deg"] * RAD for n in JN], *[j[n]["vel_dps"] * RAD for n in JN],
            float(f["left"]), float(f["right"]), g[0], g[1]], down


class Controller:
    def __init__(self):
        self.L = lib()
        p = np.zeros(self.L.ctl_np())
        self.L.ctl_def(p.ctypes.data_as(ctypes.c_void_p))
        for k, x in PARAMS.items():
            p[NAMES.index(k)] = x
        self.c = ctypes.c_void_p(self.L.ctl_new(p.ctypes.data_as(ctypes.c_void_p)))
        self.out = np.zeros(12)
        self.dbg = np.zeros(54)
        self.down = False
        self.k = 0
        self.note = ""
        self.err = ""
        self.ev = ""

    def act(self, state):
        try:
            v, down = read(state)
        except Exception as e:
            self.err = "READ " + repr(e)[:80] + str(state)[:300]
            self.note = self.err
            return self.out.tolist()
        self.k += 1
        if down:
            self.down = True
            return [0.0] * 12
        if self.down:
            self.down = False
            self.L.ctl_restart(self.c)
        a = np.array(v, dtype=float)
        self.L.ctl_step(self.c, a.ctypes.data_as(ctypes.c_void_p), self.out.ctypes.data_as(ctypes.c_void_p))
        if int(v[0]) % 10 == 0:
            self.L.ctl_dbg(self.c, self.dbg.ctypes.data_as(ctypes.c_void_p))
            e = self.L.ctl_ev(self.c).decode()
            self.hist = (getattr(self, "hist", []) + [[round(float(x), 3) for x in self.dbg]])[-5:]
            self.ev = (self.ev + e)[-300:]
            self.note = str({"d": self.hist, "ev": self.ev})
        if int(v[0]) % 50 == 1:
            self.ev = ""
        return self.out.tolist()
