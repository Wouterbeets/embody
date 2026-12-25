import base64, ctypes, math, os, shutil, subprocess, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PN = "V T W H TMASS TCZ TCX PRED MU COPF COPB COPL PIV SWH LEAN ACC WYAW PACE PREDV COPK FZTW RMAX VMARG CTW WSW WTR KTR DTR WZ TLF PASS DF FCAP".split()
PARAMS = {"WSW": 4.0, "WYAW": 1.0, "DF": 15.0, "FCAP": 5.0, "PASS": 0.28, "W": 0.20, "CTW": 0.08, "MU": 0.6, "RMAX": 0.6, "V": 2.35}
RAW = 0
ORD = [11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0]      # internal (L,R; yaw roll pitch knee ap ar) <- outer
JN = ["hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll"]
D = math.pi / 180


class Controller:
    def __init__(self):
        d = tempfile.mkdtemp(prefix="wbc")
        so = os.path.join(d, "w.so")
        subprocess.check_call(["cc", "-O3", "-march=native", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "wbc.c"), "-lm"])
        self.L = ctypes.CDLL(so)
        shutil.rmtree(d, ignore_errors=True)
        self.L.setp.argtypes = [ctypes.c_int, ctypes.c_double]
        for k, v in PARAMS.items():
            self.L.setp(PN.index(k), v)
        self.i = (ctypes.c_double * 40)()
        self.o = (ctypes.c_double * 12)()
        self.dbg = (ctypes.c_double * 40).in_dll(self.L, "dbg")
        self.L.reset(1)
        self.n = 0
        self.down = False
        self.buf = []
        self.note = ""
        self.raw = []

    def parse(self, s):
        if "q" in s and "roll" in s:
            q, dq, c = s["q"], s["dq"], s["contact"]
            return ([s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"]]
                    + [q[i] for i in ORD] + [dq[i] for i in ORD] + [float(c[0]), float(c[1])] + list(s["goal"])[:2], str(s.get("status", "ok")))
        st = str(s.get("state", s.get("status", "ok"))).lower()
        if "base" in s:
            b, j = s["base"], s["joints"]
            q, dq = j["pos"], j["vel"]
            return (list(b["pos"]) + list(b["vel"]) + list(b["rpy"]) + list(b["gyro"]) + [q[i] for i in ORD] + [dq[i] for i in ORD]
                    + [float(s["feet"]["L"]), float(s["feet"]["R"])] + list(s["nav"]["goal"])[:2], st)
        m, o, j = s["imu"], s["odom"], s["joints"]
        nm = [a + b for a in ("l_", "r_") for b in JN]
        return ([o["x_m"], o["y_m"], o["z_m"]] + list(o["v_mps"]) + [m["roll_deg"] * D, m["pitch_deg"] * D, m["yaw_deg"] * D] + [g * D for g in m["gyro_dps"]]
                + [j[k]["pos_deg"] * D for k in nm] + [j[k]["vel_dps"] * D for k in nm]
                + [float(s["feet"]["left"]), float(s["feet"]["right"])] + list(s["nav"]["waypoint"])[:2], st)

    def act(self, state):
        self.n += 1
        try:
            v, st = self.parse(state)
        except Exception as e:
            self.note = "PARSE %r %s" % (e, str(state)[:1500])
            return None
        if st != "ok":
            self.down = True
            self.note = "down"
            return [0.0] * 12
        if self.down:
            self.down = False
            self.L.reset(0)
        self.i[:] = v
        self.L.step(self.i, self.o)
        if self.n % 10 == 0:
            self.buf.append(" ".join("%.5g" % x for x in self.dbg[:40]))
            self.buf = self.buf[-5:]
            self.note = "|".join(self.buf)
        if RAW and self.n % 4 == 0:
            w = [0.0, 0.0] + list(v[2:38]) + list(self.o)
            self.raw.append(np.array([max(-32, min(32, x)) * 1000 for x in w]).astype(np.int16).tobytes())
            self.raw = self.raw[-13:]
            self.note = "#" + base64.b64encode(b"".join(self.raw)).decode()
        r = [0.0] * 12
        for k, i in enumerate(ORD):
            r[i] = self.o[k]
        return r
