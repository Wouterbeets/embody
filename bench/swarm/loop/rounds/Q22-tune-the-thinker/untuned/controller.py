"""The walker that plans: Q03's body, whose numbers were then evolved on whole trials with slow motors and late senses.

At every tick it moves the state it was handed forward to the moment its next torque lands, picks a foothold from the capture point, and
solves for joint torques with a model of its own mass. All of that is think.h, which the search ran unchanged inside a compiled copy of
the world; gait.h holds the numbers it found. Here is only the reading of the three known telemetry formats.
"""
import ctypes
import subprocess
from math import pi
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLAGS = "-O3 -march=native -ffp-contract=off -fno-math-errno -fcx-limited-range -shared -fPIC".split()
JOINTS = [s + n for s in ("l_", "r_") for n in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]
RAD = pi / 180


def numbers(m):
    """Any known format to one row of numbers, and whether the robot is on its feet."""
    if "base" in m:
        b, j, f = m["base"], m["joints"], m["feet"]
        return [*b["pos"], *b["vel"], *b["rpy"], *b["gyro"], *j["pos"], *j["vel"], *m["nav"]["goal"], f["L"], f["R"]], m["state"]
    if "imu" in m:
        i, o, j, f = m["imu"], m["odom"], m["joints"], m["feet"]
        return [o["x_m"], o["y_m"], o["z_m"], *o["v_mps"], i["roll_deg"] * RAD, i["pitch_deg"] * RAD, i["yaw_deg"] * RAD, *(g * RAD for g in i["gyro_dps"]),
                *(j[n]["pos_deg"] * RAD for n in JOINTS), *(j[n]["vel_dps"] * RAD for n in JOINTS), *m["nav"]["waypoint"], f["left"], f["right"]], m["state"]
    return [*(m[k] for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz")), *m["q"], *m["dq"], *m["goal"], *m["contact"]], m["status"]


class Controller:
    def __init__(self):
        lib = HERE / "think.so"
        if not lib.exists():
            subprocess.run(["cc", *FLAGS, "-o", str(lib), str(HERE / "think.c"), "-lm"], check=True)
        self.lib, self.note = ctypes.CDLL(str(lib)), None
        self.seen, self.u = (ctypes.c_double * 40)(), (ctypes.c_double * 12)()
        self.lib.start()

    def act(self, message):
        row, state = numbers(message)
        if state.lower() != "ok":
            self.note = "off"
            self.lib.rest()
            return [0.] * 12
        self.note = "walk"
        self.seen[:] = [float(v) for v in row]
        self.lib.act(self.seen, self.u)
        return list(self.u)
