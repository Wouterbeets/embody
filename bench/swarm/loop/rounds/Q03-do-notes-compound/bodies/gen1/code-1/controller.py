"""Heading-frame step-by-step walker: PD swing leg, torque stance leg, steering to the waypoint, tilt-bias estimate."""
import math

D = math.pi / 180
NAMES = [s + j for s in ("l_", "r_") for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
W0 = [132.701,0.0672,0.1073,0.8685,0.1854,1.1288,0.3357,0.4478,0.0841,0,-0.0265,5.5919,0.6602,4.2889,1.3884,0.361,9.1785,0.3448,
      15.4926,0.2,3.8163,0.05,150,2,0.572,0,0.5519,0.3725,0.2,0.8008,3.9708,1,0.0551,0,0.126,-0.0802,15.8279,0.864]
VMAX = 1.0     # W[3] when the goal is dead ahead (about 1.78 m/s)
VMIN = 0.2      # W[3] when it is far off to the side
E0, E1 = 0.3, 0.9
T0 = 900        # ticks after standing up before it turns
LVP = 0.14       # rad per m/s, side step against drift across the wanted heading
EST = True      # use the sensor bias estimate
LATE = 1.2      # rad per step time, how fast the planted knee gives when the step comes late
RATES = None    # experiments: turning rate for every 5 s
SWY = 0.0      # s, swing foot yaw lead per rad/s of turning
TURN = 0.7      # rad/s, how fast the wanted heading may move
KE = 1.5
SCHED, STRAIGHT = [], False      # experiments: [(tick, {index: value})]


def wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


ALIAS = {  # plain key -> names it may carry, after unit suffixes are taken off
    "t": ("t", "tick", "seq", "ticks"), "status": ("status", "state", "mode"), "goal": ("goal", "waypoint", "target", "wp"),
    "roll": ("roll",), "pitch": ("pitch",), "yaw": ("yaw", "heading"), "x": ("x",), "y": ("y",), "z": ("z", "height"),
    "pos": ("pos", "position", "xyz", "p"), "vel": ("vel", "v", "velocity", "lin_vel"), "rpy": ("rpy", "euler", "attitude"),
    "gyro": ("gyro", "omega", "ang_vel", "w"), "contact": ("contact", "contacts", "feet", "foot")}
UNITS = {"_deg": D, "_dps": D, "_mrad": 1e-3, "_mm": 1e-3, "_cm": 1e-2, "_mmps": 1e-3, "_m": 1.0, "_mps": 1.0, "_rad": 1.0, "_rps": 1.0, "_radps": 1.0}


def base(k):
    k = k.lower()
    for u in sorted(UNITS, key=len, reverse=True):
        if k.endswith(u) and len(k) > len(u):
            return k[:-len(u)], UNITS[u]
    return k, 1.0


def scaled(v, f):
    if isinstance(v, (list, tuple)):
        return [scaled(a, f) for a in v]
    if isinstance(v, bool):
        return int(v)
    return v * f if isinstance(v, (int, float)) and f != 1.0 else v


def translate(s):
    """Any of the telemetry layouts (plain, firmware 2.0, 3.1, and near relatives) to the plain one."""
    if "status" in s and "q" in s and "roll" in s:
        return s
    joints, flat = s["joints"], {}

    def walk(d):
        for k, v in d.items():
            if k == "joints":
                continue
            n, f = base(k)
            for key, names in ALIAS.items():
                if n in names and key not in flat and not (key == "status" and not isinstance(v, str)):
                    flat[key] = [scaled(a, 1.0) for a in v.values()] if isinstance(v, dict) and key == "contact" else scaled(v, f)
                    break
            else:
                if isinstance(v, dict):
                    walk(v)
    walk(s)
    o = {"t": flat["t"], "goal": flat["goal"], "status": "ok" if str(flat["status"]).lower() == "ok" else "down",
         "contact": [int(bool(c)) for c in flat["contact"]]}
    for keys, group in ((("x", "y", "z"), "pos"), (("vx", "vy", "vz"), "vel"), (("roll", "pitch", "yaw"), "rpy"), (("wx", "wy", "wz"), "gyro")):
        for i, k in enumerate(keys):
            o[k] = flat[group][i] if group in flat else flat[k]
    def series(names, rows):
        for k, v in rows.items():
            n, f = base(k)
            if n in names:
                return scaled(v, f)
        raise KeyError(names[0])
    pn, vn = ("pos", "q", "angle", "position"), ("vel", "dq", "velocity", "speed", "qd")
    if NAMES[0] in joints:
        o["q"] = [series(pn, joints[n]) for n in NAMES]
        o["dq"] = [series(vn, joints[n]) for n in NAMES]
    else:
        o["q"], o["dq"] = series(pn, joints), series(vn, joints)
    return o


class Controller:
    def __init__(self):
        self.note = None
        self.bp = self.br = 0.0         # tilt bias estimates
        self.big, self.jumps = 0.0, 0
        self.tare, self.dev = [], [0.0, 0.0]
        self.tgt = {"0": 118.0}
        self.turn = TURN
        self.reset()

    def reset(self):
        self.W = list(W0)
        self.tick, self.walking, self.sw, self.tp = 0, False, 1, 0
        self.vf = self.lf = self.pl = self.xtd = self.ytd = 0.0
        self.psi = None
        self.last = None
        self.acc, self.recent = [0.0, 0.0, 0], []

    def act(self, raw):
        try:
            s = translate(raw)
            s["status"], s["q"], s["contact"], s["goal"]
        except Exception as ex:
            self.note = "bad " + repr(ex)[:80]
            return [0.0] * 12
        for t, ch in SCHED:
            if s["t"] == t:
                self.tgt = dict(self.tgt, **{str(k): v for k, v in ch.items()})
        if s["status"] != "ok":
            self.reset()
            self.note = "off"
            return [0.0] * 12
        W, q, dq, c = self.W, s["q"], s["dq"], s["contact"]
        x, y, z, yaw, wx, wy, wz = s["x"], s["y"], s["z"], s["yaw"], s["wx"], s["wy"], s["wz"]
        self.jump(s)
        roll, pitch = s["roll"] - self.br, s["pitch"] - self.bp
        self.tick += 1
        if self.tick > 1500:        # leave the starting gait slowly
            for k, v in self.tgt.items():
                k = int(k)
                self.W[k] += max(-abs(W0[k]) / 500 - 2e-4, min(abs(W0[k]) / 500 + 2e-4, v - self.W[k]))
        # wanted heading
        if self.psi is None:
            self.psi = self.yl = yaw
        e = wrap(math.atan2(s["goal"][1] - y, s["goal"][0] - x) - self.psi)
        rate = 0.0
        if self.walking and "3" not in self.tgt:
            g = max(0.0, min(1.0, (abs(e) - E0) / (E1 - E0)))
            top = W0[3] if self.tick < 1500 else VMAX
            v3 = top + (VMIN - top) * g
            W[3] += max(-0.004, min(0.002, v3 - W[3]))
        if not STRAIGHT and self.walking:
            rate = max(-self.turn, min(self.turn, e * KE))
            if RATES:
                rate = RATES[min(len(RATES) - 1, s["t"] // 2500)]
            rate *= max(0.0, min(1.0, (self.tick - T0) / 300))
            self.yl = wrap(self.yl + wrap(yaw - self.yl) * 0.008)
            lag = wrap(self.psi - self.yl)
            if lag * rate > 0:                  # don't run away from a body that isn't following
                rate *= max(0.0, min(1.0, (0.6 - abs(lag)) / 0.2))
            self.psi = wrap(self.psi + rate / 500)
        ye = wrap(yaw - self.psi)
        cy, sy = math.cos(yaw), math.sin(yaw)
        self.vf += (cy * s["vx"] + sy * s["vy"] - W[34] * wy - self.vf) * W[32]
        self.lf += (-sy * s["vx"] + cy * s["vy"] + W[34] * wx - self.lf) * W[32]
        fv, lv = self.vf, self.lf
        cp, sp = math.cos(self.psi), math.sin(self.psi)
        self.pl += (-sp * s["vx"] + cp * s["vy"] + W[34] * wx - self.pl) * W[32]
        u = [0.0] * 12
        if not self.walking:
            qd = (0, 0, -0.26, 0.54, -0.25, 0) * 2
            for i in range(12):
                u[i] = 8 * (qd[i] - q[i]) - 0.1 * dq[i]
            vx, vy = cy * s["vx"] + sy * s["vy"], -sy * s["vx"] + cy * s["vy"]
            for o in (0, 6):
                u[o+2] += 1.35 * pitch
                u[o+1] += 3.2 * roll - 0.1 * wx
                u[o+4] += 13.9 * pitch + 0.54 * wy + 5 * vx
                u[o+5] += -0.56 * roll + 0.77 * wx - 0.72 * vy
            if 90 <= self.tick < 150:           # both soles flat: a direct reading
                self.acc[0] += s["pitch"] + (q[2] + q[3] + q[4] + q[8] + q[9] + q[10]) / 2
                self.acc[1] += s["roll"] + (q[1] + q[5] + q[7] + q[11]) / 2
                self.acc[2] += 1
            if self.tick >= W[22]:
                if s["t"] > 5000:
                    self.dev = [self.acc[0] / self.acc[2], self.acc[1] / self.acc[2]]
                    self.stand = list(self.dev)
                    if EST:
                        self.aim_bias(1.0)
                self.acc = [0.0, 0.0, 0]
                self.walking, self.tp, self.sw, self.xtd, self.ytd = True, 0, 1, x, y
        else:
            self.tp += 1
            sw, tp, T = self.sw, self.tp, W[0]
            so, to = 6 * sw, 6 * (1 - sw)
            side = 1 if sw == 0 else -1
            ph = min(1.0, tp / T)
            dx, dy = x - self.xtd, y - self.ytd
            d, dl = cp * dx + sp * dy, -sp * dx + cp * dy
            phid = W[1] + W[4] * d + W[2] * (fv - W[3])
            psid = side * W[8] + W[26] * dl + W[9] * lv + LVP * max(0.0, min(1.0, (self.tick - 600) / 600)) * self.pl
            kn = W[5] if ph < W[7] else W[6]
            tgt = (SWY * rate, psid - roll, -phid - pitch, kn)
            for i in range(4):
                u[so+i] = W[16] * (tgt[i] - q[so+i]) - W[17] * dq[so+i]
            u[so+4] = W[20] * (-(pitch + q[so+2] + q[so+3]) - q[so+4]) - W[21] * dq[so+4]
            u[so+5] = W[20] * (-(roll + q[so+1]) - q[so+5]) - W[21] * dq[so+5]
            u[to+2] = W[11] * (pitch - W[10]) + W[12] * wy - W[27] * u[so+2]
            u[to+1] = W[13] * roll + W[14] * wx - W[27] * u[so+1]
            u[to] = W[23] * ye + W[28] * wz
            u[to+3] = W[18] * (W[15] - q[to+3]) - W[19] * dq[to+3] + W[35] + W[36] * (z - W[37])
            u[to+4] = W[29] * (fv - W[3]) + W[30] * pitch - W[21] * dq[to+4]
            u[to+5] = W[31] * roll - W[21] * dq[to+5]
            late = tp / T - 0.95            # vaulting over the planted foot with the other still in the air: come down
            if late > 0 and LATE:
                late = min(late, 0.6)
                u[to+3] = W[18] * (W[15] + LATE * late - q[to+3]) - W[19] * dq[to+3]
                u[to+4] *= max(0.0, 1 - 3 * late)
                u[so+3] = W[16] * (0.2 - q[so+3]) - W[17] * dq[so+3]
            self.estimate(s, to, tp)
            if (tp > W[24] * T and c[sw]) or tp > 1.6 * T:
                self.xtd, self.ytd, self.sw, self.tp = x, y, 1 - sw, 0
                self.step_done(s["t"])
        self.big, big = 0.0 if s["t"] % 50 == 0 else self.big, self.big
        self.note = [round(self.psi, 3), round(self.bp, 4), round(self.br, 4), self.sw, self.tp, round(self.dev[0], 3), round(self.dev[1], 3), round(big, 3), self.jumps]
        return [max(-1.0, min(1.0, v)) for v in u]

    def jump(self, s):
        """A tilt reading that leaps while the gyro stays quiet is the sensor, not the body."""
        r, p = s["roll"], s["pitch"]
        last, self.last = self.last, (p, r)
        if last is None or self.jumps or s["t"] < 4500 or abs(r) > 0.35 or abs(p) > 0.35:
            return
        cr, sr = math.cos(r), math.sin(r)
        dp = p - last[0] - (cr * s["wy"] - sr * s["wz"]) / 500
        dr = r - last[1] - (s["wx"] + math.tan(p) * (sr * s["wy"] + cr * s["wz"])) / 500
        self.big = max(self.big, abs(dp), abs(dr))
        if EST and max(abs(dp), abs(dr)) > 0.04:
            self.bp, self.br, self.jumps = dp, dr, 1
            self.recent, self.acc = [], [0.0, 0.0, 0]

    def estimate(self, s, to, tp):
        """Sole angle of the planted foot as the joints and the tilt sensor tell it: a jump against the clean first 10 s is sensor bias."""
        q = s["q"]
        if 20 <= tp < 40 and s["contact"][to // 6]:
            self.acc[0] += s["pitch"] + q[to+2] + q[to+3] + q[to+4]
            self.acc[1] += s["roll"] + q[to+1] + q[to+5]
            self.acc[2] += 1

    def step_done(self, t):
        p, r, n = self.acc
        self.acc = [0.0, 0.0, 0]
        if n < 10:
            return
        p, r = p / n, r / n
        if t < 5000:
            if self.tick > 1500:
                self.tare.append((p, r))
            return
        self.recent = (self.recent + [(p, r)])[-6:]
        if len(self.recent) >= 4:
            m = lambda rows, i: sorted(v[i] for v in rows)[len(rows) // 2]
            tp, tr = (m(self.tare, 0), m(self.tare, 1)) if len(self.tare) >= 6 else (0.06, 0.0)
            self.dev = [m(self.recent, 0) - tp, m(self.recent, 1) - tr]
            if EST:
                self.aim_bias(0.4)

    def aim_bias(self, k):
        live = max(abs(self.dev[0]) - 0.04, abs(self.dev[1]) - 0.025) > 0 or abs(self.bp) + abs(self.br) > 0
        if live:
            self.bp += k * (max(-0.3, min(0.3, self.dev[0])) - self.bp)
            self.br += k * (max(-0.3, min(0.3, self.dev[1])) - self.br)
