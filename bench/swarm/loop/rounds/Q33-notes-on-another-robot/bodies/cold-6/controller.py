import ctypes, os, subprocess, tempfile, math
H = os.path.dirname(os.path.abspath(__file__))
PAR = dict(V=1.08, T=0.48, H=0.85, CLR=0.09, W=0.22, KPSW=700, KDSW=45, CZ=0.2, KPP=600, KDP=80, KPZ=120, KDZ=18,
           KY=150, DY=20, MU=0.55, CX0=0.02, KXI=1.0, TPRED=0.008, RAMP=0.92, BLEND=0.08, DZ=0.25, KPO=700, KDO=40, LEAN=0.0,
           YR=0.9, BIAS=0.5, VACC=0.45, KFP=200, KSL=200, TZ=0.065, TAV=0.5, KI=0.3, DVM=0.35, RMP=0.12, FMIN=0.14, FYL=0.25, YDB=0.15, DVL=0.15, CPL=0.35, ALIP=1.0, OM=0.95)
NAMES = "V T H CLR W KPSW KDSW CZ KPP KDP KPZ KDZ KY DY MU CX0 KXI TPRED RAMP BLEND DZ KPO KDO LEAN YR BIAS VACC KFP KSL TZ TAV KI DVM RMP FMIN FYL YDB DVL CPL ALIP OM".split()


def _lib():
    d = tempfile.mkdtemp()
    so = os.path.join(d, "w.so")
    subprocess.check_call(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(H, "w.c"), "-lm"])
    l = ctypes.CDLL(so)
    l.mk.restype = ctypes.c_void_p
    l.dbgp.restype = ctypes.POINTER(ctypes.c_double)
    l.dbgp.argtypes = [ctypes.c_void_p]
    l.setp.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
    l.act.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    return l


def _flat(d, pre, out):
    for k, v in d.items():
        p = pre + "." + str(k).lower()
        if isinstance(v, dict):
            _flat(v, p, out)
        else:
            out[p] = v
    return out


def adapt(s):
    """Rebuild the documented state from a differently laid out one."""
    f = _flat(s, "", {})

    def get(*names, n=None):
        for nm in names:
            for k, v in f.items():
                if k.endswith(nm) and (n is None or (hasattr(v, "__len__") and not isinstance(v, str) and len(v) == n)):
                    return v
        return None
    o = {}
    o["t"] = get(".t", ".seq", ".tick", ".time")
    p = get("base.pos", "base.position", ".pos", ".position", ".xyz", n=3) or [s.get(k) for k in ("x", "y", "z")]
    v = get("base.vel", "base.velocity", ".vel", ".velocity", n=3) or [s.get(k) for k in ("vx", "vy", "vz")]
    r = get(".rpy", ".euler", ".orientation", n=3) or [s.get(k) for k in ("roll", "pitch", "yaw")]
    w = get(".gyro", ".omega", ".angvel", ".w", n=3) or [s.get(k) for k in ("wx", "wy", "wz")]
    for ks, vv in (("x y z", p), ("vx vy vz", v), ("roll pitch yaw", r), ("wx wy wz", w)):
        o.update(zip(ks.split(), vv))
    o["q"] = get("joints.pos", ".q", ".pos", ".angles", n=12)
    o["dq"] = get("joints.vel", ".dq", ".qd", ".vel", ".speeds", n=12)
    c = get(".contact", ".contacts", ".feet", n=2)
    if c is None:
        c = [get(".l", ".left"), get(".r", ".right")]
    o["contact"] = c
    g = get(".goal", ".waypoint", ".target", n=2)
    o["goal"] = g
    st = get(".status", ".state")
    o["status"] = "down" if st == "down" else "ok"
    return o


class Controller:
    def __init__(self):
        self.l = _lib()
        self.s = self.l.mk()
        self.inp = (ctypes.c_double * 48)()
        self.out = (ctypes.c_double * 12)()
        p = [float(PAR[k]) for k in NAMES]
        self.l.setp(self.s, (ctypes.c_double * len(p))(*p), len(p))
        self.d = self.l.dbgp(self.s)
        self.note = []
        self.sub = []

    def act(self, s):
        try:
            return self.act0(s)
        except Exception as e:
            self.note = repr(e) + repr(s)[:3000]
            return [0.0] * 12

    def act0(self, s):
        i = self.inp
        if "contact" not in s or "q" not in s or "x" not in s:
            s = adapt(s)
        c = s["contact"]
        g = s["goal"]
        i[0:42] = [s["t"] / 500.0, s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"],
                   s["wx"], s["wy"], s["wz"], *[float(x) for x in s["q"]], *[float(x) for x in s["dq"]],
                   float(c[0]), float(c[1]), float(g[0]), float(g[1]), 1.0 if s["status"] == "ok" else 0.0]
        self.l.act(self.s, i, self.out)
        if s["t"] % 10 == 0:
            self.sub = self.sub[-4:] + [[s["t"]] + [round(x, 3) for x in (self.d[0], self.d[1], *self.d[25:48])]]
            self.note = [round(x, 3) for x in self.d[0:25]] + self.sub
        r = list(self.out)
        return [x if x == x else 0.0 for x in r]
