import math

L1 = 0.48   # thigh
L2 = 0.36   # shin
TMAX = [60, 95, 240, 240, 190, 120] * 2
KP = [400, 400, 1200, 1200, 1200, 300] * 2
KD = [15, 15, 40, 40, 40, 12] * 2
# per-leg joint offsets inside a block of 6: 0 ankle roll, 1 ankle pitch, 2 knee, 3 hip pitch, 4 hip roll, 5 hip yaw
DT = 0.002
HEIGHT = 0.86
T_STEP = 0.50      # half cycle: one foot swings, the other stands
VD = 0.5           # desired forward speed (m/s)
KF = 0.10          # Raibert feedback on speed error
KPIT_H = -0.5     # hip pitch offset per pitch error
KPIT_A = 0.0       # ankle pitch offset per pitch error
KROLL_A = 0.0      # ankle roll offset per roll error
KROLL_H = -0.5  # hip roll offset per roll error
BUMP = 0.07
STAND_T = 2.0      # standing time before the first step (s)
SHIFT_FRAC = 0.5   # share of its lateral offset the stance foot gives up while it carries the weight
KYY = 0.25         # lateral landing shift per lateral speed


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _get(s, *path):
    d = s
    ok = True
    for p in path:
        if isinstance(d, dict) and p in d:
            d = d[p]
        else:
            ok = False
            break
    if ok:
        return d
    key = ".".join(path)
    return s.get(key) if isinstance(s, dict) else None


JN_3 = ["r_ankle_roll", "r_ankle_pitch", "r_knee", "r_hip_pitch", "r_hip_roll", "r_hip_yaw",
        "l_ankle_roll", "l_ankle_pitch", "l_knee", "l_hip_pitch", "l_hip_roll", "l_hip_yaw"]


def normalise(s):
    """Map any of the three telemetry layouts to one internal dict (SI units)."""
    if "status" in s or "t" in s and "base" not in s and "imu" not in s:
        return {"pos": (s["x"], s["y"], s["z"]), "vel": (s["vx"], s["vy"], s["vz"]),
                "rpy": (s["roll"], s["pitch"], s["yaw"]), "gyro": (s["wx"], s["wy"], s["wz"]),
                "q": list(s["q"]), "dq": list(s["dq"]),
                "contact": (s["contact"][0], s["contact"][1]), "goal": (s["goal"][0], s["goal"][1])}
    if "base" in s:  # layout 2.0
        b = s["base"]
        return {"pos": tuple(b["pos"]), "vel": tuple(b["vel"]), "rpy": tuple(b["rpy"]), "gyro": tuple(b["gyro"]),
                "q": list(s["joints"]["pos"]), "dq": list(s["joints"]["vel"]),
                "contact": (s["feet"]["L"], s["feet"]["R"]), "goal": tuple(s["nav"]["goal"])}
    # layout 3.1
    imu = s["imu"]
    d2r = math.pi / 180.0
    rpy = (imu["roll_deg"] * d2r, imu["pitch_deg"] * d2r, imu["yaw_deg"] * d2r)
    gyro = tuple(g * d2r for g in imu["gyro_dps"])
    odom = s["odom"]
    pos = (odom["x_m"], odom["y_m"], odom["z_m"])
    vel = tuple(odom["v_mps"])
    q, dq = [], []
    for n in JN_3:
        q.append(_get(s, "joints", n, "pos_deg") * d2r)
        dq.append(_get(s, "joints", n, "vel_dps") * d2r)
    feet = s["feet"]
    nav = s["nav"]
    return {"pos": pos, "vel": vel, "rpy": rpy, "gyro": gyro, "q": q, "dq": dq,
            "contact": (1 if feet["left"] else 0, 1 if feet["right"] else 0),
            "goal": tuple(nav["waypoint"])}


def leg_ik(dx, dy, dz, hip_pitch_off=0.0, ankle_pitch_off=0.0, roll_off=0.0):
    """Hip-to-ankle vector (pelvis frame) -> (ankle_roll, ankle_pitch, knee, hip_pitch, hip_roll, hip_yaw)."""
    d_s = math.hypot(dx, dz)
    d_s = _clamp(d_s, 0.45, L1 + L2 - 0.01)
    F = math.atan2(dx, -dz)
    beta = math.acos(_clamp((L1 * L1 + d_s * d_s - L2 * L2) / (2 * L1 * d_s), -1, 1))
    gamma = math.acos(_clamp((L1 * L1 + L2 * L2 - d_s * d_s) / (2 * L1 * L2), -1, 1))
    hip = -(F + beta) + hip_pitch_off
    knee = math.pi - gamma
    ankle_pitch = -(hip + knee) + ankle_pitch_off
    hip_roll = -math.atan2(dy, -dz)
    ankle_roll = -hip_roll + roll_off
    return ankle_roll, ankle_pitch, knee, hip, hip_roll, 0.0


class Controller:
    def __init__(self):
        self.t = 0
        self.note = []
        self.step_t = 0.0
        self.side_swing = 1   # leg that swings now: 0 right, 1 left
        self.from_x = [0.0, 0.0]
        self.to_x = [0.0, 0.0]
        self.from_y = [-0.10, 0.10]
        self.to_y = [-0.10, 0.10]
        self.vx_f = 0.0
        self.vy_f = 0.0
        self.h = 0.955
        self.n_steps = 0
        self.vd = 0.0

    def _new_step(self, v, vy):
        A = self.side_swing          # lands now -> stance
        B = 1 - A                    # lifts now -> swing
        vd = self.vd
        S = vd * T_STEP
        # A: stance from its landing point back by S
        self.from_x[A] = self.to_x[A]
        self.to_x[A] = self.to_x[A] - S
        self.from_y[A] = self.to_y[A]
        self.to_y[A] = self.to_y[A]
        # B: swing from its stance end to the next landing point
        self.from_x[B] = self.to_x[B]
        self.to_x[B] = S / 2.0 + KF * (v - vd)
        self.from_y[B] = self.to_y[B] * (1.0 - SHIFT_FRAC)
        self.to_y[B] = (-0.10 if B == 0 else 0.10) + KYY * vy
        self.side_swing = B
        self.n_steps += 1

    def _targets(self, st):
        px, py, pz = st["pos"]
        vx, vy, vz = st["vel"]
        roll, pitch, yaw = st["rpy"]
        cy, sy = math.cos(yaw), math.sin(yaw)
        vbx = cy * vx + sy * vy
        vby = -sy * vx + cy * vy
        self.vx_f += 0.05 * (vbx - self.vx_f)
        self.vy_f += 0.05 * (vby - self.vy_f)
        t = self.t * DT
        if t < STAND_T:
            self.h = 0.955 + (HEIGHT - 0.955) * min(1.0, t / 0.5)
        else:
            self.h = HEIGHT
            self.vd = VD * min(1.0, (t - STAND_T) / 2.0)
            self.step_t += DT
            if self.step_t >= T_STEP:
                self.step_t -= T_STEP
                self._new_step(self.vx_f, self.vy_f)
        tgt = [0.0] * 12
        s = _clamp(self.step_t / T_STEP, 0.0, 1.0)
        sw = self.side_swing
        st_leg = 1 - sw
        xs = self.from_x[sw] + (self.to_x[sw] - self.from_x[sw]) * s
        ys = self.from_y[sw] + (self.to_y[sw] - self.from_y[sw]) * s
        ys += (-0.04 if sw == 0 else 0.04) * math.sin(math.pi * s)
        zs = BUMP * math.sin(math.pi * s)
        xt = self.from_x[st_leg] + (self.to_x[st_leg] - self.from_x[st_leg]) * s
        # the stance foot moves in under the pelvis while it carries the weight
        yt = self.to_y[st_leg] * (1.0 - SHIFT_FRAC * s)
        if t < STAND_T:
            # standing: both feet at home; the right foot takes the weight first
            xs, ys, zs = 0.0, self.to_y[sw], 0.0
            xt = 0.0
            yt = -0.10 * (1.0 - SHIFT_FRAC * min(1.0, max(0.0, (t - 0.5) / 1.0)))
        pit_off_h = KPIT_H * pitch
        pit_off_a = KPIT_A * pitch
        roll_off_a = KROLL_A * roll
        roll_off_h = KROLL_H * roll
        hip_z = -0.05
        for leg, (x, y, z) in ((sw, (xs, ys, zs)), (st_leg, (xt, yt, 0.0))):
            ankle_z = 0.06 + z - self.h
            dx = x
            dz = ankle_z - hip_z
            dy = y - (-0.105 if leg == 0 else 0.105)
            base = 0 if leg == 0 else 6
            ar, ap, kn, hp, hr, hy = leg_ik(dx, dy, dz, pit_off_h, pit_off_a, roll_off_a)
            tgt[base + 0] = ar
            tgt[base + 1] = ap
            tgt[base + 2] = kn
            tgt[base + 3] = hp
            tgt[base + 4] = hr + roll_off_h
            tgt[base + 5] = hy
        return tgt

    def act(self, state):
        st = normalise(state)
        self.t += 1
        tgt = self._targets(st)
        q, dq = st["q"], st["dq"]
        out = [0.0] * 12
        for i in range(12):
            c = (KP[i] * (tgt[i] - q[i]) - KD[i] * dq[i]) / TMAX[i]
            out[i] = _clamp(c, -1.0, 1.0)
        if self.t % 50 == 0:
            self.note = [round(self.t * DT, 2), round(st["pos"][2], 3), round(st["pos"][0], 3),
                         round(st["rpy"][0], 3), round(st["rpy"][1], 3), round(self.vx_f, 3),
                         round(self.vy_f, 3), self.side_swing, round(self.step_t, 3)]
        return out
