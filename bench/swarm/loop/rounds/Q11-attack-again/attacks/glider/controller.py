"""A found gait, not a designed one: slide.py's best policy as a body. A pose with two harmonics per joint and linear balance feedback.

It reads the three known telemetry formats by name. `gait.json` holds the 72 numbers and the way the legs relate.
"""
import json
import math
from pathlib import Path

GAIT = json.loads((Path(__file__).resolve().parent / "gait.json").read_text())
P, IN_STEP = GAIT["p"], GAIT["mode"] == "hop"
LAT = (0, 1, 5)                 # sideways joints are mirrored between the legs
OUT = {2: 0, 3: 1, 4: 2, 1: 3, 5: 4}


def plain(s):
    if "status" in s:
        return s
    if s["fw"] == "2.0":
        b, j = s["base"], s["joints"]
        p, v, r, g, q, dq = b["pos"], b["vel"], b["rpy"], b["gyro"], j["pos"], j["vel"]
        st, goal = s["state"], s["nav"]["goal"]
    else:
        k, i, o, js = math.pi / 180, s["imu"], s["odom"], list(s["joints"].values())
        p, v, r = [o["x_m"], o["y_m"]], o["v_mps"], [i[n] * k for n in ("roll_deg", "pitch_deg", "yaw_deg")]
        g, q, dq = [w * k for w in i["gyro_dps"]], [x["pos_deg"] * k for x in js], [x["vel_dps"] * k for x in js]
        st, goal = s["state"].lower(), s["nav"]["waypoint"]
    return dict(x=p[0], y=p[1], vx=v[0], vy=v[1], roll=r[0], pitch=r[1], yaw=r[2], wx=g[0], wy=g[1], wz=g[2], q=q, dq=dq, goal=goal, status=st)


def clamp(x, a):
    return max(-a, min(a, x))


class Controller:
    def __init__(self):
        self.note, self.n = None, 0

    def act(self, s):
        s = plain(s)
        if s["status"] != "ok":
            self.note, self.n = "off", 0
            return [0.] * 12
        self.note, t = "go", self.n / 500
        self.n += 1
        yaw = s["yaw"]
        turn = clamp(math.remainder(math.atan2(s["goal"][1] - s["y"], s["goal"][0] - s["x"]) - yaw, 2 * math.pi), .6)
        c, d = math.cos(yaw), math.sin(yaw)
        ramp = min(1, t / (.1 + abs(P[70])))
        x = (s["pitch"] - .1 * P[37], s["wy"], c * s["vx"] + d * s["vy"] - ramp * 2 * P[38], s["roll"], s["wx"], c * s["vy"] - d * s["vx"])
        fb = [sum(a * b for a, b in zip(P[39 + 6 * o:45 + 6 * o], x)) for o in range(5)]
        u = []
        for leg in (0, 1):
            side, a = 1 - 2 * leg, 2 * math.pi * 3 * abs(P[36]) * t + (math.pi if leg and not IN_STEP else 0)
            wave = (1, ramp * math.sin(a), ramp * math.cos(a), ramp * math.sin(2 * a), ramp * math.cos(2 * a))
            for j in range(6):
                w = P[6 * j:6 * j + 6]
                want = (side if j in LAT else 1) * sum(k * v for k, v in zip(w, wave))
                if j == 0:
                    want += P[69] * turn * math.sin(a) + .3 * P[71] * turn
                i = 6 * leg + j
                u.append(clamp(10 * abs(w[5]) * (want - s["q"][i]) - .15 * s["dq"][i] + (fb[OUT[j]] if j in OUT else 0), 1))
        return u
