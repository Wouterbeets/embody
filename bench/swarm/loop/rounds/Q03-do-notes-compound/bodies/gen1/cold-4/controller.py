import base64, ctypes, os, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = "V T W CL KPA KDA KPZ KDZ KC PITCH MT CZ CX IX IY IZ MU KPS KDS ZMAX ACC YR KI BIAS SDT ZOFF LMAX KIZ VLAT VTURN KPY KDY MZ AMAX LATMIN TOE PASS APEX LEAK TX BX KG WV ALIP".split()
import json
PAR = dict(V=1.65, T=.38, W=.16, CL=.08, KPA=150, KDA=22, KPZ=120, KDZ=20, KC=.5, PITCH=.03, MT=31, CZ=.22, CX=0, IX=1.2, IY=1.1, IZ=.4,
           MU=.7, KPS=900, KDS=50, ZMAX=.875, ACC=1.0, YR=.85, KI=100, BIAS=1.5, SDT=0, ZOFF=.01, LMAX=.794, KIZ=8, VLAT=.3, VTURN=1.0, KPY=100, KDY=20, MZ=.07, AMAX=45, LATMIN=.13, TOE=.15, PASS=.17, APEX=.32, LEAK=.05, TX=.03, BX=.70, KG=.45, WV=.95, ALIP=1)

HI = [0, 1, 38, 33, 30, 31, 41, 42, 40, 25, 26, 51, 52, 53, 54, 28, 29, 5, 6]
RAW = 0
def build():
    fd, so = tempfile.mkstemp(suffix=".so"); os.close(fd)
    subprocess.check_call(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "ctl.c"), "-lm"])
    lib = ctypes.CDLL(so)
    os.unlink(so)
    return lib

class Controller:
    def __init__(self):
        self.lib = build()
        
        D = ctypes.c_double
        p = (D * 64).in_dll(self.lib, "P")
        for i, n in enumerate(NAMES):
            p[i] = PAR[n]
        self.dbg = (D * 64).in_dll(self.lib, "DBG")
        self.lib.ctl_reset()
        self.st = np.zeros(41); self.out = np.zeros(12)
        P = ctypes.POINTER(D)
        self.ps = self.st.ctypes.data_as(P); self.po = self.out.ctypes.data_as(P)
        self.note = []; self.h = []; self.raw = []

    def act(self, s):
        try:
            return self.act_(s)
        except Exception as e:
            self.note = [type(e).__name__ + str(e), repr(s)[:3000]]
            return [0.0] * 12

    def act_(self, s):
        a = self.st
        if "x" in s:
            a[:12] = [s[k] for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz")]
            a[12:24] = s["q"]; a[24:36] = s["dq"]; a[36:38] = s["contact"]
            a[38:40] = s["goal"][:2]; st = s["status"]; t = s["t"]
        else:
            b, j, f = s["base"], s["joints"], s["feet"]
            a[0:3] = b["pos"]; a[3:6] = b["vel"]; a[6:9] = b["rpy"]; a[9:12] = b["gyro"]
            a[12:24] = j["pos"]; a[24:36] = j["vel"]; a[36:38] = [f["L"], f["R"]] if isinstance(f, dict) else f
            a[38:40] = s["nav"]["goal"][:2]; st = s["state"]; t = s["seq"]
        a[40] = st == "down"
        self.lib.ctl_act(self.ps, self.po)
        if RAW:
            if t % 2 == 0:
                self.raw.append(np.concatenate([a[:38], self.out, [self.dbg[0]]]).astype("<f4"))
            if t % 50 == 48:
                self.note = base64.b64encode((np.array(self.raw[-25:]) * 1000).clip(-32000, 32000).astype("<i2").tobytes()).decode()
                self.raw = []
        elif t % 10 == 0:
            d = self.dbg[:56]
            self.h = (self.h + [[round(d[i], 3) for i in HI]])[-5:]
            self.note = [round(v, 3) for v in d[:33]] + [x for r in self.h for x in r]
        return [float(v) if v == v else 0.0 for v in self.out]
