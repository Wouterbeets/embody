import ctypes, os, subprocess, tempfile, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
D2R = math.pi / 180
NAMES = ["r_ankle_roll", "r_ankle_pitch", "r_knee", "r_hip_pitch", "r_hip_roll", "r_hip_yaw",
         "l_ankle_roll", "l_ankle_pitch", "l_knee", "l_hip_pitch", "l_hip_roll", "l_hip_yaw"]


def build():
    d = tempfile.mkdtemp(prefix="wbc_", dir=HERE)
    so = os.path.join(d, "wbc.so")
    subprocess.check_call(["cc", "-O3", "-march=native", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "wbc.c"), "-lm"])
    lib = ctypes.CDLL(so)
    try:
        os.remove(so); os.rmdir(d)
    except OSError:
        pass
    return lib


class Controller:
    def __init__(self):
        self.lib = build()
        self.lib.reset()
        self.inp = (ctypes.c_double * 42)()
        self.out = (ctypes.c_double * 12)()
        self.dbg = (ctypes.c_double * 40).in_dll(self.lib, "dbg")
        self.n = 0
        self.last = [0.0] * 12
        self.note = ""
        self.buf = []
        self.raw = None
        self.err = ""

    def read(self, s):
        if "q" in s and "x" in s:
            ok = str(s.get("status", s.get("state", "ok"))).lower() != "down"
            return [s["t"] / 500.0, s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"],
                    s["wx"], s["wy"], s["wz"], *s["q"], *s["dq"], float(s["contact"][0]), float(s["contact"][1]), *s["goal"], float(ok)]
        ok = float(str(s.get("state", s.get("status", "ok"))).lower() != "down")
        t = s.get("seq", s.get("t", self.n)) / 500.0
        if "base" in s:
            b = s["base"]
            return [t, *b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *s["joints"]["pos"], *s["joints"]["vel"],
                    float(s["feet"]["L"]), float(s["feet"]["R"]), *s["nav"]["goal"], ok]
        i, o, j = s["imu"], s["odom"], s["joints"]
        return [t, o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * D2R, i["pitch_deg"] * D2R, i["yaw_deg"] * D2R,
                *[g * D2R for g in i["gyro_dps"]], *[j[n]["pos_deg"] * D2R for n in NAMES], *[j[n]["vel_dps"] * D2R for n in NAMES],
                float(s["feet"]["left"]), float(s["feet"]["right"]), *s["nav"]["waypoint"], ok]

    def act(self, state):
        self.n += 1
        try:
            v = self.read(state)
            self.inp[:] = v
        except Exception as e:
            self.err = "READ " + repr(e)[:80] + repr(state)[:1500]
            self.note = self.err
            return self.last
        rc = self.lib.step(self.inp, self.out)
        if rc >= 0:
            self.last = list(self.out)
        if self.n % 10 == 0:
            self.buf.append(",".join("%.4g" % a for a in self.dbg[:35]))
        if self.n % 50 == 1:
            self.note = ";".join(self.buf[-5:]); self.buf = []
        return self.last
