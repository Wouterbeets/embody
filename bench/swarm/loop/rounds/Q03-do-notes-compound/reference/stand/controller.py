"""A reference that never walks: hold the starting pose in every telemetry format. It shows what standing still is worth."""
import math

NAMES = [f"{s}_{j}" for s in "lr" for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
Q = [0., 0., -.14, .28, -.14, 0.] * 2
KP = [1.8, 3., 3.5, 3.8, 2.8, 2.2] * 2
KD = [.12, .22, .28, .30, .22, .16] * 2


def read(s):
    if "status" in s:
        return s["status"], s["roll"], s["pitch"], s["wx"], s["wy"], s["q"], s["dq"]
    if "base" in s:
        b, j = s["base"], s["joints"]
        return s["state"], b["rpy"][0], b["rpy"][1], b["gyro"][0], b["gyro"][1], j["pos"], j["vel"]
    r, i, j = math.radians, s["imu"], [s["joints"][n] for n in NAMES]
    return (s["state"].lower(), r(i["roll_deg"]), r(i["pitch_deg"]), r(i["gyro_dps"][0]), r(i["gyro_dps"][1]),
            [r(v["pos_deg"]) for v in j], [r(v["vel_dps"]) for v in j])


class Controller:
    note = "stand"

    def act(self, s):
        status, roll, pitch, wx, wy, q, dq = read(s)
        if status != "ok":
            return [0.] * 12
        u = [KP[i] * (Q[i] - q[i]) - KD[i] * dq[i] for i in range(12)]
        for leg in (0, 6):
            u[leg + 1] += 2.2 * roll + .22 * wx
            u[leg + 2] += 1.6 * pitch + .20 * wy
            u[leg + 4] += 2.8 * pitch + .30 * wy
            u[leg + 5] += 2.2 * roll + .22 * wx
        return [max(-1., min(1., v)) for v in u]
