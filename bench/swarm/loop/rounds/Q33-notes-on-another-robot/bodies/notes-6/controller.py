import json, ctypes, os, subprocess, math, tempfile
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = json.load(open(os.path.join(HERE, 'params.json')))
DENSE = os.path.exists(os.path.join(HERE, "dense"))
D = ctypes.c_double


def build():
    fd, so = tempfile.mkstemp(suffix=".so", prefix="wbc_", dir=HERE)
    os.close(fd)
    subprocess.check_call(["cc", "-O3", "-march=native", "-fno-math-errno", "-shared", "-fPIC", "-o", so,
                           os.path.join(HERE, "wbc.c"), "-lm"])
    lib = ctypes.CDLL(so)
    os.unlink(so)
    return lib


NAMES = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]
R = math.pi / 180


class Controller:
    def __init__(self):
        self.lib = build()
        for k, v in PARAMS.items():
            D.in_dll(self.lib, k).value = v
        self.inp = (D * 41)()
        self.out = (D * 12)()
        self.dbg = (D * 40).in_dll(self.lib, "dbg")
        self.lib.reset()
        self.note = ""
        self.n = 0
        self.hist = []
        self.err = ""
        self.lay = None

    def decode(self, s):
        if "q" in s and "roll" in s:
            c = s["contact"]
            g = s["goal"]
            return [s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"],
                    *s["q"], *s["dq"], c[0], c[1], g[0], g[1], 1.0 if str(s.get("status", "ok")).lower() == "ok" else 0.0]
        if "base" in s:
            b, j, f = s["base"], s["joints"], s["feet"]
            return [*b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], f["L"], f["R"], *s["nav"]["goal"][:2],
                    1.0 if str(s["state"]).lower() == "ok" else 0.0]
        i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
        ns = [a + b for a in ("r_", "l_") for b in NAMES]
        return [o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * R, i["pitch_deg"] * R, i["yaw_deg"] * R, *[a * R for a in i["gyro_dps"]],
                *[j[n]["pos_deg"] * R for n in ns], *[j[n]["vel_dps"] * R for n in ns], float(f["left"]), float(f["right"]), *s["nav"]["waypoint"][:2],
                1.0 if str(s["state"]).lower() == "ok" else 0.0]

    def act(self, s):
        self.n += 1
        try:
            v = self.decode(s)
            self.inp[:] = [float(a) for a in v]
        except Exception as e:
            self.err = repr(e) + repr(s)[:1500]
        r = self.lib.step(self.inp, self.out)
        if self.n % 10 == 0:
            d = self.dbg
            self.hist.append(" ".join("%.3g" % d[i] for i in range(38)))
            self.hist = self.hist[-5:]
            self.note = self.err if self.err else "|".join(self.hist)
        if DENSE and self.n < 10000:
            v = list(self.inp)[:38] + list(self.out)
            v[36] += 2 * v[37]
            del v[37]
            sc = [500] * 0
            m = ([1e-3] * 3 + [1e-3] * 3 + [1e-4] * 3 + [5e-4] * 3 + [1e-4] * 12 + [1.5e-3] * 12 + [1] + [1e-4] * 12)
            self.raw = getattr(self, "raw", [])
            self.raw.append("".join(chr(0x100 + min(54000, max(0, int(round(a / k)) + 27000))) for a, k in zip(v, m)))
            self.raw = self.raw[-40:]
            self.note = "#" + "".join(self.raw)
        return list(self.out)
