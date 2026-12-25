import math
import numpy as np

# ---- robot constants (from INTERFACE.md) ----
L1, L2 = 0.48, 0.36          # thigh, shin
HY, HZ = 0.105, -0.05        # hip offset from pelvis (y to each side, z below)
ANK_H = 0.06                 # ankle height above the sole
TAU = np.array([60, 95, 240, 240, 190, 120] * 2, float)
# joint order per leg: ankle roll, ankle pitch, knee, hip pitch, hip roll, hip yaw
KP = np.array([50, 150, 360, 360, 260, 100] * 2, float)
KD = np.array([4, 6, 25, 25, 14, 6] * 2, float)
QLO = np.array([-0.26, -0.785, -0.087, -1.31, -0.49, -0.44] * 2)
QHI = np.array([0.26, 0.785, 2.0, 0.96, 0.49, 0.44] * 2)
NAMES = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]

# ---- gait parameters ----
T_STEP = 0.30       # step duration, s
H_STAND = 0.93      # pelvis height while standing, m
H_WALK = 0.84       # pelvis height while walking, m
H_RAMP = (1.0, 3.5) # seconds over which height goes from stand to walk
V_DES = 0.7         # forward speed setting, m/s
KV = 0.40           # Raibert gain on speed error
BUMP = 0.05         # swing foot lift, m
STANCE_Y = 0.10     # foot lateral offset from pelvis centre
START_T = 1.0       # double support before first step, s
KA = 0.5            # ankle balance gain on pitch (target offset per rad)
KH = 2.0            # hip balance gain on pitch (target offset per rad)
KHD = 0.08          # hip balance gain on pitch rate (target offset per rad/s)
KR = 1.5            # hip roll balance gain on roll (target offset per rad)
KRD = 0.05          # hip roll balance gain on roll rate
SR = 1.0            # sign of the roll feedback on hip roll (checked from logs)
ROLL_LEAN = 0.12    # largest roll reference, rad
K_Y = 0.0           # roll reference per metre of lateral offset from the stance feet
LAT_SIGN = 1.0      # sign of that reference (to be checked)
ANK_R = 0.0         # gain of the ankle roll term (flat foot)
KT = 0.8            # hip roll offset per metre of lateral pelvis offset
KTD = 0.5           # hip roll offset per metre per second of lateral pelvis speed
SHIFT = 0.03        # lateral weight shift before a step, m
LAT_T = 1.0         # sign of that offset (to be checked)
K_X = 0.0           # pitch reference per metre of fore-aft offset from the stance feet
LEAN_RATE = 0.4     # how fast the lean reference moves, rad/s
SA = 1.0            # sign of pitch fed to ankle balance
SH = -1.0           # sign of pitch fed to hip balance


def _get(s, key):
    if key in s:
        return s[key]
    cur = s
    for part in key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _vec(v, n=3):
    return np.array([float(c) for c in list(v)[:n]], float)


def parse(s):
    """Return a dict in internal units from any of the three message layouts."""
    st = {}
    if "t" in s and "q" in s:  # original layout
        st["pos"] = np.array([s["x"], s["y"], s["z"]], float)
        st["vel"] = np.array([s["vx"], s["vy"], s["vz"]], float)
        st["rpy"] = np.array([s["roll"], s["pitch"], s["yaw"]], float)
        st["gyro"] = np.array([s["wx"], s["wy"], s["wz"]], float)
        st["q"] = np.asarray(s["q"], float)
        st["dq"] = np.asarray(s["dq"], float)
        c = s.get("contact", [0, 0])
        st["cL"], st["cR"] = float(c[0]), float(c[1])
        st["goal"] = np.asarray(s.get("goal", [0, 0]), float)[:2]
        st["down"] = s.get("status", "ok") != "ok"
    elif _get(s, "base.pos") is not None:  # layout 2.0
        st["pos"] = _vec(_get(s, "base.pos"))
        st["vel"] = _vec(_get(s, "base.vel"))
        st["rpy"] = _vec(_get(s, "base.rpy"))
        st["gyro"] = _vec(_get(s, "base.gyro"))
        st["q"] = np.asarray(_get(s, "joints.pos"), float)
        st["dq"] = np.asarray(_get(s, "joints.vel"), float)
        st["cL"], st["cR"] = float(_get(s, "feet.L")), float(_get(s, "feet.R"))
        st["goal"] = np.asarray(_get(s, "nav.goal"), float)[:2]
        st["down"] = str(s.get("state", "ok")).lower() != "ok"
    else:  # layout 3.1
        st["pos"] = np.array([_get(s, "odom.x_m"), _get(s, "odom.y_m"), _get(s, "odom.z_m")], float)
        st["vel"] = _vec(_get(s, "odom.v_mps"))
        st["rpy"] = np.array([_get(s, "imu.roll_deg"), _get(s, "imu.pitch_deg"), _get(s, "imu.yaw_deg")], float) * math.pi / 180
        st["gyro"] = _vec(_get(s, "imu.gyro_dps")) * math.pi / 180
        q = np.zeros(12)
        dq = np.zeros(12)
        for side, off in (("r", 0), ("l", 6)):
            for i, n in enumerate(NAMES):
                q[off + i] = float(_get(s, f"joints.{side}_{n}.pos_deg")) * math.pi / 180
                dq[off + i] = float(_get(s, f"joints.{side}_{n}.vel_dps")) * math.pi / 180
        st["q"], st["dq"] = q, dq
        st["cL"] = 1.0 if _get(s, "feet.left") else 0.0
        st["cR"] = 1.0 if _get(s, "feet.right") else 0.0
        st["goal"] = _vec(_get(s, "nav.waypoint"), 2)
        st["down"] = str(s.get("state", "OK")).lower() != "ok"
    return st


def rot(rpy):
    r, p, y = rpy
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


class Controller:
    def __init__(self):
        self.k = 0
        self.last = None
        self.note = ""
        self.restart_at = 0
        self.fw = {}
        self.swing = None
        self.t_step = 0.0
        self.start_fw = None
        self.target = None
        self.n_steps = 0
        self.last_note_k = -1000
        self.roll_ref = 0.0
        self.y_err = 0.0
        self.vy_err = 0.0
        self.pitch_ref = 0.0

    def _restart(self, st):
        self.restart_at = self.k
        self.swing = None
        self.n_steps = 0
        h = self._heading(st)
        f = np.array([math.cos(h), math.sin(h)])
        l = np.array([-f[1], f[0]])
        base = st["pos"][:2]
        self.fw = {"L": np.r_[base + l * STANCE_Y, ANK_H], "R": np.r_[base - l * STANCE_Y, ANK_H]}

    def _heading(self, st):
        d = st["goal"] - st["pos"][:2]
        if np.hypot(*d) < 1e-3:
            return st["rpy"][2]
        return math.atan2(d[1], d[0])

    def _leg_ik(self, rel_b, side, pitch, roll, pitch_rate, roll_rate, roll_ref, pitch_ref):
        """rel_b: ankle position relative to pelvis, body frame. side +1 left, -1 right."""
        hip = np.array([0.0, side * HY, HZ])
        D = rel_b - hip
        Dx, Dy, Dz = D
        d = math.hypot(Dx, Dz)
        d = min(max(d, 0.2), L1 + L2 - 1e-3)
        c = (d * d - L1 * L1 - L2 * L2) / (2 * L1 * L2)
        knee = math.acos(min(max(c, -1.0), 1.0))
        alpha = math.atan2(-Dx, -Dz)
        beta = math.acos(min(max((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1.0), 1.0))
        hip_p = alpha - beta
        ankle_p = pitch - hip_p - knee + KA * (pitch - pitch_ref)
        lam = math.atan2(Dy, -Dz)
        hip_r = lam + SR * (KR * (roll - roll_ref) + KRD * roll_rate)
        ankle_r = ANK_R * (roll - hip_r)
        return np.array([ankle_r, ankle_p, knee, hip_p + KH * (pitch - pitch_ref) + KHD * pitch_rate, hip_r, 0.0])

    def act(self, s):
        st = parse(s)
        self.k += 1
        if st["down"]:
            self.swing = None
            self.restart_pending = True
            return None
        if not self.fw or getattr(self, "restart_pending", False):
            self._restart(st)
            self.restart_pending = False
        k_rel = self.k - self.restart_at
        dt = 1.0 / 500
        t_now = k_rel * dt
        h = self._heading(st)
        f = np.array([math.cos(h), math.sin(h)])
        l = np.array([-f[1], f[0]])
        a = min(max((t_now - H_RAMP[0]) / (H_RAMP[1] - H_RAMP[0]), 0.0), 1.0)
        h_now = H_STAND + (H_WALK - H_STAND) * a
        R = rot(st["rpy"])
        p = st["pos"]
        v = st["vel"]
        vf = float(v[:2] @ f)

        # gait scheduler
        if t_now >= START_T:
            if self.swing is None:
                self.swing = "L" if self.n_steps % 2 == 0 else "R"
                side = 1.0 if self.swing == "L" else -1.0
                stance_pos = self.fw["R" if self.swing == "L" else "L"]
                fwd = vf * T_STEP / 2 + KV * (vf - V_DES)
                fwd = min(max(fwd, 0.05), 0.40)
                tgt_xy = p[:2] + f * fwd + l * side * STANCE_Y
                self.start_fw = self.fw[self.swing].copy()
                self.target = np.r_[tgt_xy, ANK_H]
                self.t_step = 0.0
            else:
                self.t_step += dt
            if self.t_step >= T_STEP:
                self.fw[self.swing] = self.target.copy()
                self.swing = None
                self.n_steps += 1
        else:
            self.t_step = 0.0

        # lateral: lean the body towards the stance foot(s): roll reference follows the lateral offset
        # of the pelvis from the centre of the stance feet
        if self.swing == "L":
            stance_xy = self.fw["R"][:2]
        elif self.swing == "R":
            stance_xy = self.fw["L"][:2]
        else:
            stance_xy = 0.5 * (self.fw["L"][:2] + self.fw["R"][:2])
        y_err = float((p[:2] - stance_xy) @ l)
        lean_goal = max(-ROLL_LEAN, min(ROLL_LEAN, K_Y * LAT_SIGN * y_err))
        self.roll_ref += max(-LEAN_RATE * dt, min(LEAN_RATE * dt, lean_goal - self.roll_ref))
        self.y_err = y_err
        # fore-aft: lean forward when the pelvis is behind the stance feet
        x_err = float((p[:2] - stance_xy) @ f)
        pitch_goal = max(-ROLL_LEAN, min(ROLL_LEAN, -K_X * x_err))
        self.pitch_ref += max(-LEAN_RATE * dt, min(LEAN_RATE * dt, pitch_goal - self.pitch_ref))

        # the pelvis is pulled towards the stance foot(s) through the leg targets
        ref_xy = stance_xy.copy()
        if self.swing is not None:
            # with one foot on the floor the pelvis centre sits one hip offset to the side of it,
            # so that the stance leg stands straight
            side_st = -1.0 if self.swing == "L" else 1.0
            ref_xy = stance_xy - l * side_st * HY
        if self.swing is None:
            # before a step, shift the pelvis over the foot that stays on the floor
            next_leg = "L" if self.n_steps % 2 == 0 else "R"
            shift = -SHIFT if next_leg == "L" else SHIFT
            ref_xy = ref_xy + l * shift
        self.y_err = float((p[:2] - ref_xy) @ l)
        self.vy_err = float(v[:2] @ l)

        q_t = np.zeros(12)
        for leg, off, side in (("R", 0, -1.0), ("L", 6, 1.0)):
            if self.swing == leg:
                sfrac = min(self.t_step / T_STEP, 1.0)
                w = (1 - math.cos(math.pi * sfrac)) / 2
                xy = self.start_fw[:2] + (self.target[:2] - self.start_fw[:2]) * w
                z = ANK_H + BUMP * math.sin(math.pi * sfrac)
                fw = np.r_[xy, z]
            else:
                fw = self.fw[leg]
            rel_world = np.array([fw[0] - ref_xy[0], fw[1] - ref_xy[1], fw[2] - h_now])
            # express in heading-aligned frame with pelvis roll/pitch removed
            rel_h = np.array([rel_world[:2] @ f, rel_world[:2] @ l, rel_world[2]])
            Rb = np.eye(3)  # tilt is handled by the explicit balance terms, not by the geometry
            rel_b = Rb.T @ rel_h
            q_t[off:off + 6] = self._leg_ik(rel_b, side, st["rpy"][1], st["rpy"][0], st["gyro"][1], st["gyro"][0], self.roll_ref, self.pitch_ref) + np.array([0, 0, 0, 0, LAT_T * (KT * self.y_err + KTD * self.vy_err), 0])

        q_t = np.clip(q_t, QLO, QHI)
        tau = KP * (q_t - st["q"]) - KD * st["dq"]
        u = np.clip(tau / TAU, -1.0, 1.0)

        if self.k - self.last_note_k >= 50:
            self.last_note_k = self.k
            self.note = (f"t={t_now:.2f} pitch={st['rpy'][1]:.3f} roll={st['rpy'][0]:.3f} z={p[2]:.3f} "
                         f"vf={vf:.2f} swing={self.swing} steps={self.n_steps} cL={st['cL']} cR={st['cR']}")
        self.last = u.tolist()
        return self.last

