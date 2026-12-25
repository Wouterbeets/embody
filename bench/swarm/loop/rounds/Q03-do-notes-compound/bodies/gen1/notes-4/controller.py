import ctypes, math, os, subprocess, tempfile, shutil
JN = ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")
DEBUG = False
HERE = os.path.dirname(os.path.abspath(__file__))
D = ctypes.c_double
PNAMES = "V T Z W LIFT KPO KDO KPZ KDZ KPS KDS ACC TURN COMZ MB COPG KI MU CX YM TA".split()
PARAMS = dict(V=1.6, T=0.33, Z=0.825, W=0.17, LIFT=0.09, KPO=250, KDO=28, KPZ=200, KDZ=25, KPS=500, KDS=40,
              ACC=0.8, TURN=0.9, COMZ=0.18, MB=31, COPG=1.0, KI=0.2, MU=0.8, CX=0.0, YM=0.12, TA=0)


def build():
    # a private copy per trial, because the C code keeps static state and trials run in parallel
    d = tempfile.mkdtemp(prefix="b_", dir=HERE)
    so = os.path.join(d, "walk.so")
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", so, os.path.join(HERE, "walk.c"), "-lm"], check=True)
    lib = ctypes.CDLL(so)
    shutil.rmtree(d, ignore_errors=True)
    return lib


class Controller:
    def __init__(self):
        self.lib = build()
        self.inp = (D * 41)()
        self.out = (D * 12)()
        self.dbg = (D * 48)()
        self.setp(PARAMS)
        self.down = False
        self.note = ""
        self.lib.reset()
        self.t0 = 0
        self.hist = []

    def setp(self, p):
        a = (D * len(PNAMES))(*[float(p[n]) for n in PNAMES])
        self.lib.setp(a, len(PNAMES))

    @staticmethod
    def read(s):
        """Any known telemetry format -> (41 numbers, is_ok)."""
        if "base" in s:  # firmware 2: nested
            b = s["base"]; j = s["joints"]
            v = [s["seq"] * .002, *b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"],
                 s["feet"]["L"], s["feet"]["R"], *s["nav"]["goal"]]
            st = s["state"]
        elif "imu" in s:  # firmware 3: degrees and one object per joint
            i = s["imu"]; o = s["odom"]; j = s["joints"]; r = math.pi / 180
            js = [j[a + n] for a in ("l_", "r_") for n in JN]
            v = [s["seq"] * .002, o["x_m"], o["y_m"], o["z_m"], *o["v_mps"],
                 i["roll_deg"] * r, i["pitch_deg"] * r, i["yaw_deg"] * r, *[g * r for g in i["gyro_dps"]],
                 *[a["pos_deg"] * r for a in js], *[a["vel_dps"] * r for a in js],
                 s["feet"]["left"], s["feet"]["right"], *s["nav"]["waypoint"]]
            st = s["state"]
        else:
            v = [s["t"] * .002, s["x"], s["y"], s["z"], s["vx"], s["vy"], s["vz"], s["roll"], s["pitch"], s["yaw"],
                 s["wx"], s["wy"], s["wz"], *s["q"], *s["dq"], *s["contact"], *s["goal"]]
            st = s["status"]
        return [float(x) for x in v], str(st).lower() == "ok"

    def act(self, s):
        try:
            v, ok = self.read(s)
            self.inp[:] = v
        except Exception as e:
            self.note = repr(e) + repr(s)
            return None
        if not ok:
            self.down = True
            return [0.0] * 12
        if self.down:
            self.down = False
            self.lib.reset()
        self.lib.step(self.inp, self.out, self.dbg)
        if DEBUG:
            k = int(v[0] * 500 + .5)
            if k % 50 == 10: self.hist = []
            if k % 10 == 0: self.hist.append([round(x, 2) for x in self.dbg[25:43]])
            if k % 50 == 0: self.note = [round(x, 3) for x in self.dbg[:25]] + self.hist
        return list(self.out)
