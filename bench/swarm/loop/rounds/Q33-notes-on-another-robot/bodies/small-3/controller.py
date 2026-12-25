"""Joint-space walking controller with a phase clock and simple balance feedback.

Joint order per leg (right = 0..5, left = 6..11):
ankle roll, ankle pitch, knee, hip pitch, hip roll, hip yaw.
"""
import math

import numpy as np

DT = 0.002
TMAX = np.array([60, 95, 240, 240, 190, 120] * 2, dtype=float)
KP = 1.2 * TMAX
KD = 0.03 * TMAX
# per-leg indices into the 6-joint block
AR, AP, KN, HP, HR, HY = range(6)

STAND = np.array([0, -0.12, 0.24, -0.12, 0, 0] * 2, dtype=float)

PERIOD = 0.56      # full gait cycle (two steps), s
HIP_C = -0.12     # hip pitch centre during walking
HIP_AMP = 0.0
LIFT = 0.3         # extra knee bend during swing (rad)
KNEE_W = 0.24       # knee bend in stance
K_PITCH = 1.5
KD_PITCH = 0.15
K_ROLL = 1.0       # ankle roll response to trunk roll
KD_ROLL = 0.08
K_HIP_P = 1.0
HIP_BIAS = 0.15
KD_HIP = 0.3
OK_WAIT = 1.2      # seconds of standing before walking starts
RAMP = 1.5         # seconds to reach full stride
V_DES = 0.0        # forward speed wanted, m/s
K_V = 0.15         # stride change per m/s of speed error (rad)
A_MIN, A_MAX = 0.0, 0.4


def _flat(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = prefix + str(k)
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


class Controller:
    def __init__(self):
        self.n = 0
        self.q = np.array(STAND)
        self.dq = np.zeros(12)
        self.ok_ticks = 0
        self.phase = 0.0
        self.walk_started = False
        self.ramp = 0.0
        self.last_cmd = np.zeros(12)
        self.note = []
        self.roll = 0.0
        self.pitch = 0.0
        self.wroll = 0.0
        self.wpitch = 0.0
        self.height = 0.9
        self.vx = 0.0
        self.A = HIP_AMP
        self.was_down = False

    # ---------- state parsing ----------
    def _parse(self, s):
        if "q" in s and "dq" in s:
            q = np.array(s["q"], dtype=float)
            dq = np.array(s["dq"], dtype=float)
            roll, pitch = float(s["roll"]), float(s["pitch"])
            wx, wy = float(s["wx"]), float(s["wy"])
            z = float(s["z"])
            ok = s.get("status", "ok") == "ok"
            return dict(q=q, dq=dq, roll=roll, pitch=pitch, wx=wx, wy=wy, z=z, ok=ok, vx=float(s["vx"]))
        f = _flat(s)
        if "base.rpy" in f:
            rpy = f["base.rpy"]
            gyro = f["base.gyro"]
            pos = f["base.pos"]
            q = np.array(f["joints.pos"], dtype=float)
            dq = np.array(f["joints.vel"], dtype=float)
            return dict(q=q, dq=dq, roll=float(rpy[0]), pitch=float(rpy[1]),
                        wx=float(gyro[0]), wy=float(gyro[1]), z=float(pos[2]), vx=float(f["base.vel"][0]),
                        ok=str(f.get("state", "ok")).lower() == "ok")
        # layout 3.1
        d = math.pi / 180.0
        q = np.zeros(12)
        dq = np.zeros(12)
        names = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]
        for leg, pre in ((0, "r_"), (1, "l_")):
            for j, nm in enumerate(names):
                key = [k for k in f if k.startswith("joints.") and k.endswith(".pos_deg")
                       and k[len("joints."):-len(".pos_deg")].endswith(pre + nm)]
                if not key:
                    key = [k for k in f if k.startswith("joints.") and k.endswith(".pos_deg")
                           and k[len("joints."):-len(".pos_deg")].endswith(nm)
                           and (pre[0] in k)]
                kp = key[0]
                kv = kp[:-len(".pos_deg")] + ".vel_dps"
                q[leg * 6 + j] = f[kp] * d
                dq[leg * 6 + j] = f[kv] * d
        return dict(q=q, dq=dq, roll=f["imu.roll_deg"] * d, pitch=f["imu.pitch_deg"] * d,
                    wx=f["imu.gyro_dps"][0] * d, wy=f["imu.gyro_dps"][1] * d, vx=float(f["odom.v_mps"][0]),
                    z=f["odom.z_m"], ok=str(f["state"]).lower() == "ok")

    # ---------- control ----------
    def act(self, state):
        self.n += 1
        try:
            s = self._parse(state)
        except Exception as err:  # unknown layout: hold the last command
            if self.n < 5 or self.n % 500 == 0:
                self.note.append("parse error: %r" % (err,))
            return list(self.last_cmd)
        self.q = s["q"]
        self.dq = s["dq"]
        self.roll, self.pitch = s["roll"], s["pitch"]
        self.vx = s["vx"]
        self.wroll, self.wpitch = s["wx"], s["wy"]

        if not s["ok"]:
            self.was_down = True
            self.walk_started = False
            self.ok_ticks = 0
            self.phase = 0.0
            self.ramp = 0.0
            tgt = STAND.copy()
            return self._out(tgt)

        if self.was_down:
            self.was_down = False
            self.ok_ticks = 0
        self.ok_ticks += 1
        ok_time = self.ok_ticks * DT
        if ok_time < OK_WAIT:
            return self._out(self._stand_target())

        # walking
        new_phase = self.phase + DT / PERIOD
        if new_phase >= 1.0:
            # once per cycle: choose the stride from the speed error
            self.A = min(A_MAX, max(A_MIN, HIP_AMP + K_V * (V_DES - self.vx)))
        self.phase = new_phase % 1.0
        self.ramp = min(1.0, self.ramp + DT / RAMP)
        if self.n % 50 == 0:
            self.note.append([round(self.n * DT, 2), round(self.pitch, 3), round(self.roll, 3),
                              round(s["z"], 3)])
        return self._out(self._walk_target())

    def _stand_target(self):
        tgt = STAND.copy()
        # balance on the trunk
        for leg in (0, 6):
            tgt[leg + AP] += K_PITCH * self.pitch + KD_PITCH * self.wpitch
            tgt[leg + HP] += K_HIP_P * self.pitch + KD_HIP * self.wpitch + HIP_BIAS
            tgt[leg + AR] += K_ROLL * self.roll
        return tgt

    def _walk_target(self):
        tgt = np.zeros(12)
        amp = self.A * self.ramp
        for leg, off in ((0, 0.0), (6, 0.5)):
            u = (self.phase + off) % 1.0
            hip = HIP_C + amp * math.cos(2 * math.pi * u)
            if u < 0.5:
                knee = KNEE_W + LIFT * math.sin(2 * math.pi * u)
                hip_roll = 0.03 * (1 if leg == 0 else -1)
            else:
                knee = KNEE_W
                hip_roll = 0.0
            tgt[leg + HP] = hip
            tgt[leg + KN] = knee
            tgt[leg + HR] = hip_roll
            tgt[leg + AP] = -(hip + knee) + K_PITCH * self.pitch + KD_PITCH * self.wpitch
            tgt[leg + HP] += K_HIP_P * self.pitch + KD_HIP * self.wpitch + HIP_BIAS
            tgt[leg + AR] = -hip_roll + K_ROLL * self.roll + KD_ROLL * self.wroll
        return tgt

    def _out(self, tgt):
        tau = KP * (tgt - self.q) - KD * self.dq
        cmd = np.clip(tau / TMAX, -1.0, 1.0)
        self.last_cmd = cmd
        return [float(c) for c in cmd]
