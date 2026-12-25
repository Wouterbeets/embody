import ctypes, hashlib, math, os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
RAD = math.pi / 180


def build():
    src = open(os.path.join(HERE, "wbc.c"), "rb").read() + open(os.path.join(HERE, "params.h"), "rb").read()
    so = os.path.join(HERE, "wbc_%s.so" % hashlib.md5(src).hexdigest()[:10])
    if not os.path.exists(so):
        tmp = so + ".%d.tmp" % os.getpid()
        subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", "-o", tmp,
                        os.path.join(HERE, "wbc.c"), "-lm"], check=True)
        os.replace(tmp, so)
    return ctypes.CDLL(so)


NAMES = [s + j for s in ("r_", "l_") for j in ("ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw")]


def flat(s):
    if "q" in s and "goal" in s:
        c = s["contact"]
        return [s["t"], s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"],
                *s["q"], *s["dq"], float(c[0]), float(c[1]), s["goal"][0], s["goal"][1], float(str(s.get("status", "ok")).lower() == "ok")]
    if "base" in s:
        b, j, f = s["base"], s["joints"], s["feet"]
        return [s["seq"], *b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], float(f["L"]), float(f["R"]),
                *s["nav"]["goal"][:2], float(str(s.get("state", "ok")).lower() == "ok")]
    i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
    return [s["seq"], o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * RAD, i["pitch_deg"] * RAD, i["yaw_deg"] * RAD,
            *[w * RAD for w in i["gyro_dps"]], *[j[n]["pos_deg"] * RAD for n in NAMES], *[j[n]["vel_dps"] * RAD for n in NAMES],
            float(f["left"]), float(f["right"]), *s["nav"]["waypoint"][:2], float(str(s.get("state", "ok")).lower() == "ok")]


DENSE = True
D_IX = [2, 3, 4, 5, 6, 7, 9, 10, 11, 46, 34, 36, 37, 38, 29, 13, 15, 16, 47, 48, 49, 50, 51]


def con_sw(v, a):
    return int(v[37] if a[1] == 0 else v[38])


class Controller:
    def __init__(self):
        self.lib = build()
        self.lib.reset()
        self.i = (ctypes.c_double * 42)()
        self.o = (ctypes.c_double * 12)()
        self.n = (ctypes.c_double * 64)()
        self.note = []
        self.err = None
        self.k = 0
        self.d = []

    def act(self, state):
        try:
            v = flat(state)
            self.i[:] = v
        except Exception as e:
            if self.err is None:
                self.err = self.note = repr(e) + repr(state)[:3000]
            return list(self.o)
        n = self.lib.step(self.i, self.o, self.n)
        self.k += 1
        if DENSE:
            if self.k % 10 == 0:
                a = self.n
                self.d = (self.d + [[int(v[0]), int(a[0]), con_sw(v, a)] + [round(a[i], 3) for i in D_IX] + [int(a[20])]])[-5:]
            self.note = [round(x, 4) for x in self.n[:n]] + [self.d]
        else:
            self.note = [round(x, 3) for x in self.n[:n]]
        return list(self.o)
