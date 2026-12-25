"""Joint-PD walker: phase gait with Raibert-style foot placement and pitch/roll feedback."""
import math

TAU = [60.0, 95.0, 240.0, 240.0, 190.0, 120.0] * 2   # torque at command 1, per joint (right 0-5, left 6-11)
STAND = [0.0, -0.12, 0.24, -0.12, 0.0, 0.0]          # standing targets: ankle roll, ankle pitch, knee, hip pitch, hip roll, yaw
KP = [80.0, 300.0, 600.0, 600.0, 400.0, 200.0]       # Nm/rad
KD = [5.0, 15.0, 25.0, 25.0, 20.0, 10.0]             # Nm s/rad
DT = 1.0 / 500.0

PERIOD = 0.8        # stride period (s), one leg swings for half of it
AMP_HIP = 0.2       # hip pitch half-range of a step (rad)
KNEE_LIFT = 0.35    # extra knee bend while swinging (rad)
ROLL_SHIFT = 0.1    # hip roll shift towards the stance leg (rad)
V_DES = 0.2         # wanted forward speed (m/s)
K_V = 0.3           # foot placement gain on speed error (rad per m/s)
K_PITCH_STEP = 0.8  # foot placement gain on trunk pitch (rad per rad)
K_PITCH = 0.8       # ankle feedback on trunk pitch
K_PITCH_RATE = 0.0  # ankle feedback on trunk pitch rate (rad/s)
K_HIP = 0.0       # hip pitch feedback on trunk pitch (rad per rad)
K_ROLL = 0.6        # hip roll feedback on trunk roll
RAMP_START = 1.0    # stand still for this long, then ramp the gait in
RAMP_TIME = 1.5


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _normalize(s):
    """Return (q, dq, roll, pitch, pitch_rate, vx, down) from any known telemetry layout."""
    if "base" in s and "joints" in s:                       # layout 2.0
        q = list(s["joints"]["pos"])
        dq = list(s["joints"]["vel"])
        rpy = s["base"]["rpy"]
        vx = _f(s["base"]["vel"][0])
        wy = _f(s["base"]["gyro"][1])
        down = str(s.get("state", "ok")).lower() == "down"
    elif "imu" in s:                                        # layout 3.1
        q, dq = [0.0] * 12, [0.0] * 12
        names = ["ankle_roll", "ankle_pitch", "knee", "hip_pitch", "hip_roll", "hip_yaw"]
        for i, n in enumerate(names):
            j = s["joints"]["r_" + n]
            q[i] = math.radians(_f(j["pos_deg"]))
            dq[i] = math.radians(_f(j["vel_dps"]))
            j = s["joints"]["l_" + n]
            q[6 + i] = math.radians(_f(j["pos_deg"]))
            dq[6 + i] = math.radians(_f(j["vel_dps"]))
        imu = s["imu"]
        rpy = [math.radians(_f(imu["roll_deg"])), math.radians(_f(imu["pitch_deg"])), math.radians(_f(imu["yaw_deg"]))]
        vx = _f(s["odom"]["v_mps"][0])
        wy = math.radians(_f(s["imu"]["gyro_dps"][1]))
        down = str(s.get("state", "OK")).upper() == "DOWN"
    else:                                                   # original layout
        q = list(s["q"])
        dq = list(s["dq"])
        rpy = [s["roll"], s["pitch"], s["yaw"]]
        vx = _f(s.get("vx"))
        wy = _f(s.get("wy"))
        down = s.get("status") == "down"
    return q, dq, _f(rpy[0]), _f(rpy[1]), wy, vx, down


class Controller:
    def __init__(self):
        self.k = 0

    def _targets(self, t, roll, pitch, wy, vx):
        ramp = min(1.0, max(0.0, (t - RAMP_START) / RAMP_TIME))
        # foot placement: how far forward the swing foot lands (hip pitch radians from centre)
        fwd = ramp * (AMP_HIP + K_V * (vx - V_DES) + K_PITCH_STEP * pitch)
        fwd = min(0.4, max(-0.1, fwd))
        back = AMP_HIP * ramp
        mid = (back - fwd) / 2.0
        half = (back + fwd) / 2.0
        # weight shift: lean towards the stance leg (right leg stance in the first half-period)
        pr = (t / PERIOD) % 1.0
        lean = ROLL_SHIFT * ramp * (1.0 if pr >= 0.5 else -1.0)
        out = [0.0] * 12
        for side in (0, 1):
            p = (t / PERIOD + 0.5 * side) % 1.0            # right leg phase 0, left leg phase 0.5
            swing = p < 0.5
            s = (p / 0.5) if swing else ((p - 0.5) / 0.5)
            if swing:                                        # back -> front
                h = STAND[3] + mid + half * math.cos(math.pi * s)
                k = STAND[2] + KNEE_LIFT * ramp * math.sin(math.pi * s)
            else:                                            # front -> back, pushing
                h = STAND[3] + mid - half * math.cos(math.pi * s)
                k = STAND[2]
            h = h + K_HIP * pitch
            a = -(h + k) + K_PITCH * pitch + K_PITCH_RATE * wy                   # keep the sole flat, plus balance
            roll_t = -K_ROLL * roll - lean * (1.0 if side == 0 else -1.0)
            base = 6 * side
            out[base + 0] = STAND[0]
            out[base + 1] = a
            out[base + 2] = k
            out[base + 3] = h
            out[base + 4] = roll_t
            out[base + 5] = STAND[5]
        return out

    def act(self, state):
        self.k += 1
        t = self.k * DT
        q, dq, roll, pitch, wy, vx, down = _normalize(state)
        if down:
            self.k = 0                                       # restart the gait from standing after a fall
            t = 0.0
        tgt = self._targets(t, roll, pitch, wy, vx)
        cmd = []
        for i in range(12):
            j = i % 6
            tau = KP[j] * (tgt[i] - q[i]) - KD[j] * dq[i]
            cmd.append(max(-1.0, min(1.0, tau / TAU[i])))
        return cmd
