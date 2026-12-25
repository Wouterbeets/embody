"""Stand + simple walk. Joint torque PD, pitch/roll feedback, integral on height and pitch,
phase-based gait (hip cosine swing, knee lift, flat-foot ankle)."""
import math

TMAX = [60, 95, 240, 240, 190, 120] * 2
QSTAND = [0.0, -0.12, 0.24, -0.12, 0.0, 0.0] * 2
KP = [150, 250, 600, 500, 400, 150] * 2
KD = [4, 5, 8, 8, 6, 4] * 2
Z_REF = 0.955
KZP, KZI = 3.0, 0.5
KPI = 0.1
KA, KH = 1.0, 0.8
KR = 0.5
DT = 0.002
# gait
T_STEP = 1.0          # full cycle (two steps)
H0, K0 = -0.12, 0.30  # hip, knee centre
A_HIP = 0.08          # hip swing amplitude (rad)
KL = 0.25             # extra knee bend at mid-swing (rad)
R_AMP = 0.0           # hip roll weight shift (rad)
SR_W = -1.0           # sign of weight shift
T_STAND = 1.0         # stand still before walking
T_RAMP = 1.0          # ramp amplitude in


class Controller:
    def __init__(self):
        self.note = []
        self.n = 0
        self.zi = 0.0
        self.pi = 0.0

    def _parse(self, s):
        if "base" in s:  # layout 2.0
            rpy, gyro, pos = s["base"]["rpy"], s["base"]["gyro"], s["base"]["pos"]
            q, dq = list(s["joints"]["pos"]), list(s["joints"]["vel"])
            roll, pitch = rpy[0], rpy[1]
            wx, wy = gyro[0], gyro[1]
            z = pos[2]
        elif "imu" in s:  # layout 3.1
            roll = math.radians(s["imu"]["roll_deg"])
            pitch = math.radians(s["imu"]["pitch_deg"])
            wx = math.radians(s["imu"]["gyro_dps"][0])
            wy = math.radians(s["imu"]["gyro_dps"][1])
            z = s["odom"]["z_m"]
            names = ["r_ankle_roll", "r_ankle_pitch", "r_knee", "r_hip_pitch", "r_hip_roll", "r_hip_yaw",
                     "l_ankle_roll", "l_ankle_pitch", "l_knee", "l_hip_pitch", "l_hip_roll", "l_hip_yaw"]
            q, dq = [], []
            for nm in names:
                j = s["joints"].get(nm, {"pos_deg": 0.0, "vel_dps": 0.0})
                q.append(math.radians(j["pos_deg"]))
                dq.append(math.radians(j["vel_dps"]))
        else:  # original layout
            roll, pitch = s["roll"], s["pitch"]
            wx, wy = s["wx"], s["wy"]
            z = s["z"]
            q, dq = list(s["q"]), list(s["dq"])
        return roll, pitch, wx, wy, z, q, dq

    def _leg(self, phase, is_right):
        """Hip, knee targets for one leg. phase in [0,1). Right swings in [0,0.5), left in [0.5,1)."""
        # local phase for this leg: swing when local in [0,0.5)
        lp = phase if is_right else (phase - 0.5) % 1.0
        if lp < 0.5:  # swing: back -> front
            s = lp / 0.5
            hip = H0 + A_HIP * math.cos(math.pi * s)
            knee = K0 + KL * math.sin(math.pi * s)
            swing = True
        else:  # stance: front -> back
            s = (lp - 0.5) / 0.5
            hip = H0 - A_HIP * math.cos(math.pi * s)
            knee = K0
            swing = False
        return hip, knee, swing

    def act(self, state):
        self.n += 1
        roll, pitch, wx, wy, z, q, dq = self._parse(state)
        ez = z - Z_REF
        self.zi = max(-0.1, min(0.1, self.zi + KZI * ez * DT))
        self.pi = max(-0.05, min(0.05, self.pi + KPI * pitch * DT))
        knee_shift = KZP * ez + self.zi
        bal_p = KA * pitch + 0.06 * wy + self.pi
        bal_h = KH * (pitch + 0.06 * wy) + self.pi
        bal_r = KR * roll + 0.03 * wx
        t = self.n * DT
        amp = min(1.0, max(0.0, (t - T_STAND) / T_RAMP))
        phase = ((t - T_STAND) / T_STEP) % 1.0 if t > T_STAND else 0.0
        tgt = list(QSTAND)
        for leg, is_right in ((0, True), (6, False)):
            hip, knee, swing = self._leg(phase, is_right)
            hip = H0 + amp * (hip - H0)
            knee = K0 + amp * (knee - K0)
            # weight shift: toward the stance leg
            stance_sign = -1.0 if swing else 1.0
            if is_right:
                stance_sign = -stance_sign  # right stance -> shift right
            roll_ref = SR_W * R_AMP * amp * stance_sign * (1.0 if is_right else 1.0)
            tgt[leg + 2] = knee + knee_shift
            tgt[leg + 3] = hip + bal_h
            tgt[leg + 1] = -(hip + knee) + bal_p   # flat foot
            tgt[leg + 4] = -bal_r + roll_ref
        out = []
        for j in range(12):
            tau = KP[j] * (tgt[j] - q[j]) - KD[j] * dq[j]
            out.append(max(-1.0, min(1.0, tau / TMAX[j])))
        if self.n % 500 == 1:
            self.note = [round(pitch, 3), round(roll, 3), round(z, 3), round(phase, 3), round(amp, 2)]
        return out
