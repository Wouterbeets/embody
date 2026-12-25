"""Whole-body least-squares walker; the work is in wbc.c, this file reads the telemetry."""
import base64, ctypes, hashlib, math, os, subprocess, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = {}
NAMES = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]
JN = ["r_" + n for n in NAMES] + ["l_" + n for n in NAMES]
D = math.pi / 180


def build():
    src = os.path.join(HERE, "wbc.c")
    tag = hashlib.md5(open(src, "rb").read()).hexdigest()[:10]
    fd, so = tempfile.mkstemp(suffix=".so", prefix="wbc_" + tag, dir=HERE)
    os.close(fd)
    subprocess.check_call(["cc", "-O2", "-shared", "-fPIC", "-o", so, src, "-lm"])
    lib = ctypes.CDLL(so)
    os.unlink(so)
    return lib


def find(d, *names):
    for n in names:
        cur = d
        for k in n.split("."):
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                cur = None
                break
        if cur is not None:
            return cur
    return None


class Controller:
    def __init__(self):
        self.lib = build()
        self.lib.set_param.argtypes = [ctypes.c_char_p, ctypes.c_double]
        for k, v in PARAMS.items():
            assert self.lib.set_param(k.encode(), float(v)), k
        self.lib.init()
        self.buf = np.zeros(41)
        self.cmd = np.zeros(12)
        self.nt = np.zeros(80)
        dp = ctypes.POINTER(ctypes.c_double)
        self.pi = self.buf.ctypes.data_as(dp)
        self.po = self.cmd.ctypes.data_as(dp)
        self.pn = self.nt.ctypes.data_as(dp)
        self.last = [0.0] * 12
        self.note = []
        self.bias = [0.0, 0.0]
        self.win = []
        self.cnt = 0
        self.o = None
        self.age = 0
        self.integ = [0.0, 0.0]
        self.k = 0
        self.hist = []
        self.msg = ""
        self.tick0 = None

    def read(self, s):
        """any known layout -> (tick, 40 numbers, down)"""
        if "q" in s and "x" in s:
            v = [s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"], s["wx"], s["wy"], s["wz"]]
            v += list(s["q"]); v += list(s["dq"])
            v += [float(s["contact"][0]), float(s["contact"][1]), s["goal"][0], s["goal"][1]]
            return s["t"], v, str(s.get("status", "ok")).lower() == "down"
        down = str(find(s, "state", "status") or "ok").lower() == "down"
        t = find(s, "seq", "t", "tick")
        if "base" in s:
            b = s["base"]
            v = list(b["pos"]) + list(b["vel"]) + list(b["rpy"]) + list(b["gyro"]) + list(s["joints"]["pos"]) + list(s["joints"]["vel"])
            f = s["feet"]
            v += [float(f["L"]), float(f["R"])] + list(s["nav"]["goal"])
            return t, v, down
        i, o, j, f = s["imu"], s["odom"], s["joints"], s["feet"]
        v = [o["x_m"], o["y_m"], o["z_m"]] + list(o["v_mps"]) + [i["roll_deg"] * D, i["pitch_deg"] * D, i["yaw_deg"] * D]
        v += [g * D for g in i["gyro_dps"]]
        v += [j[n]["pos_deg"] * D for n in JN] + [j[n]["vel_dps"] * D for n in JN]
        v += [float(f["left"]), float(f["right"])] + list(s["nav"]["waypoint"])
        return t, v, down

    def tilt(self, v, down):
        """gyro-carried tilt: slow correction from the reported tilt; a jump the gyros did not feel becomes bias"""
        raw = (v[6] - self.bias[0], v[7] - self.bias[1])
        if down or abs(raw[0]) > 1.2 or abs(raw[1]) > 1.2:
            self.o = None
            v[6], v[7] = raw
            return
        if self.o is None:
            self.integ = [raw[0], raw[1]]
            self.o = [0.0, 0.0]
            self.win = []
            self.cnt = 0
            self.age = 0
            self.old = []
        self.age += 1
        r, p = self.integ[0] + self.o[0], self.integ[1] + self.o[1]
        cr, sr, tp = math.cos(r), math.sin(r), math.tan(max(-1.2, min(1.2, p)))
        gx, gy, gz = v[9:12]
        self.integ[0] += 0.002 * (gx + tp * (sr * gy + cr * gz))
        self.integ[1] += 0.002 * (cr * gy - sr * gz)
        w = self.win
        w.append((raw[0] - self.integ[0], raw[1] - self.integ[1]))
        if len(w) > 8:
            w.pop(0)
        m = [sum(a[i] for a in w[-4:]) / len(w[-4:]) - self.o[i] for i in (0, 1)]
        if self.age > 60 and max(abs(m[0]), abs(m[1])) > 0.017:
            self.cnt += 1
            if self.cnt >= 11:
                self.o = list(self.old[0])  # the correction as it was before the jump leaked in
                for i in (0, 1):
                    self.bias[i] += sum(a[i] for a in w) / len(w) - self.o[i]
                self.win = []
                self.cnt = 0
        else:
            self.cnt = 0
            g = 0.3 if self.age < 40 else 0.06
            for i in (0, 1):
                self.o[i] += g * (w[-1][i] - self.o[i])
            self.old = (self.old + [tuple(self.o)])[-10:]
        v[6], v[7] = self.integ[0] + self.o[0], self.integ[1] + self.o[1]

    def act(self, s):
        try:
            t, v, down = self.read(s)
        except Exception as e:
            self.note = ["ERR %r %s" % (e, str(s)[:900])]
            return self.last
        self.tilt(v, down)
        self.buf[0] = t * 0.002
        self.buf[1:] = v
        rc = self.lib.step(self.pi, self.po, self.pn, int(down))
        if rc == 0:
            c = self.cmd.tolist()
            if all(x == x for x in c):
                self.last = c
        self.k += 1
        if self.k % 5 == 0:
            self.hist.append(np.r_[self.nt[:26], self.nt[40:75]].astype(np.float16).tobytes())
            self.hist = self.hist[-10:]
            self.note = base64.b64encode(b"".join(self.hist)).decode() + "|%.3f,%.3f" % tuple(self.bias)
        return self.last
