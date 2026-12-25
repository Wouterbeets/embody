import ctypes, hashlib, os, subprocess
import math

HERE = os.path.dirname(os.path.abspath(__file__))
D2R = math.pi / 180
NAMES = [a + b for a in ("l_", "r_") for b in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]


def build():
    src = os.path.join(HERE, "ctl.c")
    h = hashlib.md5(open(src, "rb").read()).hexdigest()[:10]
    so = os.path.join(HERE, "ctl_%s.so" % h)
    if not os.path.exists(so):
        tmp = so + ".%d.tmp" % os.getpid()
        for fl in (["-O3", "-march=native", "-ffast-math", "-fno-finite-math-only"], ["-O2"]):
            if subprocess.run(["cc", *fl, "-std=gnu11", "-shared", "-fPIC", "-o", tmp, src, "-lm"]).returncode == 0:
                break
        os.replace(tmp, so)
    lib = ctypes.CDLL(so)
    lib.cnew.restype = ctypes.c_void_p
    P = ctypes.POINTER(ctypes.c_double)
    lib.cstep.argtypes = [ctypes.c_void_p, P, P, P]
    lib.dyntest.argtypes = [P, P]
    return lib


def read(s):
    """Any of the three telemetry layouts -> flat list of 42."""
    if "imu" in s:
        i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
        v = [o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * D2R, i["pitch_deg"] * D2R, i["yaw_deg"] * D2R]
        v += [g * D2R for g in i["gyro_dps"]]
        v += [j[n]["pos_deg"] * D2R for n in NAMES] + [j[n]["vel_dps"] * D2R for n in NAMES]
        v += [float(f["left"]), float(f["right"]), *s["nav"]["waypoint"][:2]]
        st, t = s["state"], s["seq"]
    elif "base" in s:
        b, j, f = s["base"], s["joints"], s["feet"]
        v = [*b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], float(f["L"]), float(f["R"]), *s["nav"]["goal"][:2]]
        st, t = s["state"], s["seq"]
    else:
        v = [s[k] for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz")]
        v += [*s["q"], *s["dq"], float(s["contact"][0]), float(s["contact"][1]), *s["goal"][:2]]
        st, t = s["status"], s["t"]
    v.append(1.0 if str(st).lower() == "ok" else 0.0)
    v.append(t * 0.002)
    return v


class Controller:
    def __init__(self):
        self.lib = build()
        self.c = self.lib.cnew()
        self.S = (ctypes.c_double * 42)()
        self.O = (ctypes.c_double * 12)()
        self.N = (ctypes.c_double * 40)()
        self.note = []
        self.k = 0
        self.hist = []

    def act(self, state):
        try:
            self.S[:] = read(state)
        except Exception as e:
            self.note = "parse " + repr(e)[:80] + str(list(state))[:200]
            return None
        self.lib.cstep(self.c, self.S, self.O, self.N)
        self.k += 1
        if self.k % 10 == 0:
            self.hist.append([round(x, 3) for x in self.N[:32]])
            self.hist = self.hist[-5:]
            self.note = self.hist
        return list(self.O)
