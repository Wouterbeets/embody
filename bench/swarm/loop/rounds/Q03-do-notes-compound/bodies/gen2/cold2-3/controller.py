import ctypes, os, subprocess, tempfile, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = "T H VMAX W LIFT MU MT CZ CX IXX IYY IZZ KCOP LEAN ACC WCOM WZ WR WY WSW WSO WST KPR KDR KPZ KDZ KPS KDS YR DX REG CPX0 CPX1 CPY HIPZ TOE HOLD DS KSW KIV TB ALAT LATMIN LATMAX AL KN0 KN1 GAP REACH RLEG FAST KKN WKN GON".split()
PAR = dict(T=.34, H=.80, VMAX=1.9, W=.18, LIFT=.07, MU=.75, MT=30, CZ=.248, CX=0., IXX=1.35, IYY=.62, IZZ=.47,
           KCOP=2., LEAN=.03, ACC=1.2, WCOM=10, WZ=60, WR=5, WY=3, WSW=5, WSO=.3, WST=200,
           KPR=200, KDR=25, KPZ=120, KDZ=20, KPS=700, KDS=45, YR=1.0, DX=.03, REG=2e-3,
           CPX0=-.075, CPX1=.14, CPY=.045, HIPZ=-.06, TOE=.75, HOLD=.5, DS=.0, KSW=.065, KIV=.02, TB=.25, ALAT=1.0, LATMIN=.14, LATMAX=.6, AL=5., KN0=.35, KN1=.3, GAP=.18, REACH=.35, RLEG=.772, FAST=3., KKN=500., WKN=.5, GON=1.)
LIM = np.array([90, 140, 180, 180, 110, 80] * 2, float)


def build():
    d = tempfile.mkdtemp(prefix="wbc")
    so = os.path.join(d, "wbc.so")
    subprocess.run(["cc", "-O2", "-ffast-math", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "wbc.c"), "-lm"], check=True)
    return ctypes.CDLL(so)


D12 = ctypes.c_double * 12
D2 = ctypes.c_double * 2


def convert(m):
    """state layout of firmware 2.0"""
    b, j = m["base"], m["joints"]
    f = m["feet"]
    r = dict(t=m["seq"], status=m["state"], q=j["pos"], dq=j["vel"], contact=[f["L"], f["R"]], goal=m["nav"]["goal"])
    for ks, v in ((("x", "y", "z"), b["pos"]), (("vx", "vy", "vz"), b["vel"]), (("roll", "pitch", "yaw"), b["rpy"]), (("wx", "wy", "wz"), b["gyro"])):
        r.update(zip(ks, v))
    return r


class Controller:
    note = ""

    def __init__(self):
        self.lib = build()
        self.lib.setp.argtypes = [ctypes.c_int, ctypes.c_double]
        self.p = dict(PAR)
        for k, v in PAR.items():
            self.set(k, v)
        self.tau = D12()
        self.dbg = (ctypes.c_double * 64)()
        self.hist = []

    def set(self, k, v):
        self.p[k] = v
        self.lib.setp(NAMES.index(k), float(v))

    def act(self, s):
        try:
            return self.act1(s)
        except Exception as e:
            self.note = "EXC " + repr(e) + " " + repr(s)
            return None

    def act1(self, s):
        if "status" not in s or "q" not in s:
            s = convert(s)
        if s["status"] != "ok":
            self.lib.reset()
            return [0.0] * 12
        S = D12(*[float(s[k]) for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz")])
        q = [float(v) for v in s["q"]]
        dq = [float(v) for v in s["dq"]]
        self.lib.act(S, D12(*q), D12(*dq), D2(*[float(v) for v in s["contact"]]), D2(*[float(v) for v in s["goal"]]), self.tau, self.dbg)
        u = [min(1., max(-1., self.tau[i] / LIM[i])) for i in range(12)]
        if s["t"] % 5 == 0:
            self.hist.append([round(float(v), 4) for v in list(S) + q + dq + u + list(s["contact"]) + self.dbg[:42]])
            self.note = repr(self.hist[-10:])
            del self.hist[:-10]
        return u
