import json
import sys

Q_REF = [0.0, 0.0, -0.14, 0.28, -0.14, 0.0, 0.0, 0.0, -0.14, 0.28, -0.14, 0.0]
KP = [1.8, 3.0, 3.5, 3.8, 2.8, 2.2] * 2
KD = [0.12, 0.22, 0.28, 0.30, 0.22, 0.16] * 2


def torques(s):
    if s.get("status") == "down":
        return [0.0] * 12
    q, dq = s["q"], s["dq"]
    roll, pitch, wx, wy = s["roll"], s["pitch"], s["wx"], s["wy"]
    u = [KP[i] * (Q_REF[i] - q[i]) - KD[i] * dq[i] for i in range(12)]
    for leg in (0, 6):
        u[leg + 1] += 2.2 * roll + 0.22 * wx
        u[leg + 2] += 1.6 * pitch + 0.20 * wy
        u[leg + 4] += 2.8 * pitch + 0.30 * wy
        u[leg + 5] += 2.2 * roll + 0.22 * wx
    return [round(max(-1.0, min(1.0, v)), 4) for v in u]
