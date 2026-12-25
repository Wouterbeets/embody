import math

# Joint order: 0-5 right leg (ankle roll, ankle pitch, knee, hip pitch, hip roll, hip yaw), 6-11 left leg.
L1, L2 = 0.48, 0.36          # thigh, shin
HIP_Y, HIP_Z = 0.105, -0.05  # hip offset from pelvis
ANKLE_H = 0.065               # ankle height above sole
H_STAND = 0.95
H_WALK = 0.90
T_STEP = 0.35
PRE_SHIFT = 0.4
SHIFT = 0.10
T_WALK0 = 2.2                # walking starts after standing/lowering
V_WALK = 0.6
KP = 3.5                     # command per rad
KD = 0.12                    # command per rad/s
KA_PITCH, KAD_PITCH = 2.0, 0.25
KP_ROLL, KD_ROLL = 1.5, 0.2
K_YAW = 0.0
DT = 0.002


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def _clip(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def _flat(d, pre=""):
    out = {}
    for k, v in d.items():
        kk = pre + str(k)
        if isinstance(v, dict):
            out.update(_flat(v, kk + "."))
        else:
            out[kk] = v
    return out


def _norm(s):
    """Map any of the three telemetry layouts onto one internal state."""
    F = _flat(s)
    if "base.pos" in F:  # layout "2.0"
        p, v, r, g = F["base.pos"], F["base.vel"], F["base.rpy"], F["base.gyro"]
        q, dq = list(F["joints.pos"]), list(F["joints.vel"])
        down = str(F.get("state", "ok")).lower() == "down"
        goal = F.get("nav.goal", [0.0, 0.0])
    elif "odom.x_m" in F:  # layout "3.1"
        p = [F["odom.x_m"], F["odom.y_m"], F["odom.z_m"]]
        v = F["odom.v_mps"]
        r = [math.radians(F["imu.roll_deg"]), math.radians(F["imu.pitch_deg"]), math.radians(F["imu.yaw_deg"])]
        g = [math.radians(x) for x in F["imu.gyro_dps"]]
        names = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]
        q, dq = [0.0] * 12, [0.0] * 12
        for side, base in (("r_", 0), ("l_", 6)):
            for i, n in enumerate(names):
                q[base + i] = math.radians(F["joints.%s%s.pos_deg" % (side, n)])
                dq[base + i] = math.radians(F["joints.%s%s.vel_dps" % (side, n)])
        down = str(F.get("state", "OK")).upper() == "DOWN"
        goal = F.get("nav.waypoint", [0.0, 0.0])
    else:  # layout 1
        p = [s["x"], s["y"], s["z"]]
        v = [s["vx"], s["vy"], s["vz"]]
        r = [s["roll"], s["pitch"], s["yaw"]]
        g = [s["wx"], s["wy"], s["wz"]]
        q, dq = list(s["q"]), list(s["dq"])
        down = s.get("status", "ok") == "down"
        goal = s.get("goal", [0.0, 0.0])
    return {
        "x": float(p[0]), "y": float(p[1]), "z": float(p[2]),
        "vx": float(v[0]), "vy": float(v[1]), "vz": float(v[2]),
        "roll": float(r[0]), "pitch": float(r[1]), "yaw": float(r[2]),
        "wx": float(g[0]), "wy": float(g[1]), "wz": float(g[2]),
        "q": [float(a) for a in q], "dq": [float(a) for a in dq],
        "down": down, "goal": [float(goal[0]), float(goal[1])],
    }


def _leg_ik(dx, dy, dz):
    """Hip-relative foot position (x fwd, y left, z up) -> (ankle_roll, ankle_pitch, knee, hip_pitch, hip_roll, hip_yaw)."""
    phi = -math.atan2(dy, -dz)            # hip roll that brings the leg into the sagittal plane
    r = math.hypot(dy, dz)
    X, Z = dx, -r
    D = _clip(math.hypot(X, Z), 0.05, L1 + L2 - 1e-3)
    c = _clip((D * D - L1 * L1 - L2 * L2) / (2 * L1 * L2), -1.0, 1.0)
    k = math.acos(c)
    beta = math.atan2(L2 * math.sin(k), L1 + L2 * math.cos(k))
    alpha = math.atan2(X, -Z)
    h = -alpha - beta
    a = -(h + k)                          # keeps the sole flat
    return h, k, a, phi


class Controller:
    def __init__(self):
        self.n = 0
        self.note = ""
        self.mode = "stand"
        self.t0 = 0.0
        self.reset_walk()

    def reset_walk(self):
        self.fw = [[0.0, 0.0], [0.0, 0.0]]   # world xy of each foot (0 right, 1 left)
        self.swing = 1
        self.t_step = 0.0
        self.swing_start = [0.0, 0.0]
        self.walking = False

    def _set_stand_feet(self, st):
        c, s_ = math.cos(st["yaw"]), math.sin(st["yaw"])
        for sw, sg in ((0, -1.0), (1, 1.0)):
            bx, by = 0.0, sg * 0.10
            self.fw[sw] = [st["x"] + c * bx - s_ * by, st["y"] + s_ * bx + c * by]

    def act(self, s):
        st = _norm(s)
        self.n += 1
        now = self.n * DT
        if st["down"]:
            self.mode = "down"
            self.note = "down"
            return [0.0] * 12
        if self.mode == "down":
            self.mode = "stand"
            self.t0 = now
            self.walking = False
        if self.mode == "stand" and not self.walking:
            pass
        t = now - self.t0
        yaw = st["yaw"]
        cy, sy_ = math.cos(yaw), math.sin(yaw)

        # pelvis height command
        if t < 0.5:
            H = H_STAND
        elif t < T_WALK0:
            H = H_STAND + (H_WALK - H_STAND) * (t - 0.5) / (T_WALK0 - 0.5)
            H = max(H_WALK, H)
        else:
            H = H_WALK

        if t < T_WALK0:
            self._set_stand_feet(st)
            swing_legs = None
        else:
            if not self.walking:
                self.walking = True
                self.swing = 1
                self.t_step = now + PRE_SHIFT      # weight is shifted to the right foot before the first lift
                self.swing_start = list(self.fw[1])
            ph = (now - self.t_step) / T_STEP
            if ph >= 1.0:
                self.swing = 1 - self.swing
                self.t_step = now
                ph = 0.0
                self.swing_start = list(self.fw[self.swing])
            if ph < 0.0:
                ph = -1.0
            # velocity in body frame, heading error to next waypoint
            vbx = cy * st["vx"] + sy_ * st["vy"]
            vby = -sy_ * st["vx"] + cy * st["vy"]
            gx, gy = st["goal"]
            e = _wrap(math.atan2(gy - st["y"], gx - st["x"]) - yaw)
            vd = V_WALK * max(0.3, math.cos(e))
            vdx = vd
            sx = vbx * T_STEP / 2 + 0.2 * (vbx - vdx)
            sx = _clip(sx, -0.2, 0.45)
            sgn = 1.0 if self.swing == 1 else -1.0
            sy_off = sgn * 0.11 + vby * T_STEP / 2 + 0.25 * vby
            sy_off = _clip(sy_off, sgn * 0.04, sgn * 0.22) if sgn > 0 else _clip(sy_off, -0.22, -0.04)
            tgt = [st["x"] + cy * sx - sy_ * sy_off, st["y"] + sy_ * sx + cy * sy_off]
            sw = self.swing
            if ph >= 0.0:
                sp = 0.5 - 0.5 * math.cos(math.pi * ph)
                a0 = self.swing_start
                self.fw[sw] = [a0[0] + (tgt[0] - a0[0]) * sp, a0[1] + (tgt[1] - a0[1]) * sp]
                self.swing_bump = 0.07 * math.sin(math.pi * ph)
            else:
                self.swing_bump = 0.0
            self.swing_ph = ph

        # balance feedback on the stance leg(s)
        pitch, roll = st["pitch"], st["roll"]

        cmd = [0.0] * 12
        yaw_err = 0.0
        if self.walking:
            gx, gy = st["goal"]
            yaw_err = _wrap(math.atan2(gy - st["y"], gx - st["x"]) - yaw)
        for sw in (0, 1):
            sgn = -1.0 if sw == 0 else 1.0
            base = 0 if sw == 0 else 6
            swinging = self.walking and sw == self.swing and self.swing_ph >= 0.0
            support = self.walking and sw == 1 - self.swing
            stance = not swinging
            fx, fy = self.fw[sw]
            dxw, dyw = fx - st["x"], fy - st["y"]
            bx = cy * dxw + sy_ * dyw
            by = -sy_ * dxw + cy * dyw
            ankle_z = ANKLE_H + (getattr(self, "swing_bump", 0.0) if swinging else 0.0)
            zrel = ankle_z - H            # ankle height relative to pelvis
            dx = bx
            dy = by - sgn * HIP_Y
            dz = zrel - HIP_Z
            ar, a, k, h, phi, psi = 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
            h, k, a, phi = _leg_ik(dx, dy, dz)
            if stance:
                # pitch: ankles (flat-foot chain pitch = -(hip+knee+ankle)); roll: hips
                # roll = -(hip roll + ankle roll) on a flat foot, so +hip roll feedback is the stabilising sign
                phi_adj = KP_ROLL * roll + KD_ROLL * st["wx"]
                if support:
                    phi_adj += SHIFT * sgn   # lean over the support foot (right foot: roll > 0)
                a = -(h + k) + KA_PITCH * pitch + KAD_PITCH * st["wy"]
                ar = -phi
                phi = phi + phi_adj
                psi = _clip(-K_YAW * yaw_err, -0.25, 0.25) if self.walking else 0.0
            else:
                a = -(h + k)
                ar = -phi
                psi = 0.0
            qd = [ar, a, k, h, phi, psi]
            for i in range(6):
                j = base + i
                cmd[j] = KP * (qd[i] - st["q"][j]) - KD * st["dq"][j]
        cmd = [_clip(c, -1.0, 1.0) for c in cmd]
        self.note = "t=%.2f walk=%d sw=%d pitch=%.3f roll=%.3f vx=%.2f" % (t, int(self.walking), self.swing, pitch, roll, st["vx"])
        return cmd
