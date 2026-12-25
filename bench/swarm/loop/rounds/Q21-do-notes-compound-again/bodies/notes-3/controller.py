import ctypes, math, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = dict(V=1.98, T=.26, W=.20, Z=.805, CLR=.085, LEAN=.04, COMZ=.20, MT=31., IXX=1.3, IYY=1.1, IZZ=.4, COMX=0.,
              KPO=220., KDO=28., KPZ=180., KDZ=26., KPS=500., KDS=40., RMAX=.8, ACC=1.5, CX=.035, CXF=.095, CXB=.095,
              CY=.038, VTURN=.35, MZ=.12, ALAT=1.1, SLOWK=0., ADAPT=1., ZEND=-.008, LEANA=0., KPY=80., KDY=16., ALF=3.5, LEAK=.35, RACC=2., KFLAT=.01, E0=.1, E1=.6, VADD=.2, LYM=.05, PLO=.06, PHI=.36, VP=1.5, VWK=.15, ZWK=.015, KPIT=3., PIT0=.2)
ORDER = list(PARAMS)
NAMES = [s + j for s in ("l_", "r_") for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
D2R = math.pi / 180


def build():
    out = tempfile.mkdtemp(prefix="walk")
    so = os.path.join(out, "walk.so")
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "walk.c"), "-lm"], check=True, capture_output=True)
    return ctypes.CDLL(so)


def read(s):
    """Any known telemetry layout -> tick, ok, flat list"""
    if "base" in s:
        b, j, f = s["base"], s["joints"], s["feet"]
        return s["seq"], str(s["state"]).lower() == "ok", [*b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"],
                float(f["L"]), float(f["R"]), *s["nav"]["goal"]]
    if "imu" in s:
        i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
        return s["seq"], str(s["state"]).lower() == "ok", [o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * D2R, i["pitch_deg"] * D2R,
                i["yaw_deg"] * D2R, *[g * D2R for g in i["gyro_dps"]], *[j[n]["pos_deg"] * D2R for n in NAMES],
                *[j[n]["vel_dps"] * D2R for n in NAMES], float(f["left"]), float(f["right"]), *s["nav"]["waypoint"]]
    return s["t"], str(s.get("status", "ok")).lower() == "ok", [s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"],
            s["wx"], s["wy"], s["wz"], *s["q"], *s["dq"], float(s["contact"][0]), float(s["contact"][1]), *s["goal"]]


class Controller:
    def __init__(self):
        self.lib = build()
        p = (ctypes.c_double * 64).in_dll(self.lib, "P")
        for i, k in enumerate(ORDER):
            p[i] = PARAMS[k]
        self.lib.reset_all()
        self.buf = (ctypes.c_double * 41)()
        self.u = (ctypes.c_double * 12)()
        self.d = (ctypes.c_double * 64)()
        self.last = None
        self.down = False
        self.note = ""
        self.hist = []

    def act(self, state):
        t, ok, f = read(state)
        if not ok:
            if not self.down:
                self.lib.fallen()
                self.hist = []
                self.note = ''
            self.down = True
            self.last = t
            return [0.0] * 12
        self.down = False
        dt = .002 if self.last is None else (t - self.last) * .002
        self.last = t
        self.buf[:40] = f
        self.buf[40] = dt
        self.lib.step(self.buf, self.u, self.d)
        if t % 5 == 0:
            self.hist.append(" ".join("%.3g" % x for x in self.d[:43]))
            self.hist = self.hist[-10:]
            self.note = "|".join(self.hist)
        return list(self.u)
