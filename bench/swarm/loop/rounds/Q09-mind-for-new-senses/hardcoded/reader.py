"""Read the three telemetry formats this body knows, by name. Anything else is unreadable, and the body goes limp."""
import math

RAD = math.pi / 180
JOINTS = [f"{side}_{j}" for side in ("l", "r") for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")]


class Reader:
    def read(self, raw):
        """One message in, the body's own format out."""
        try:
            if "base" in raw:
                s = self.second(raw)
            elif "imu" in raw:
                s = self.third(raw)
            else:
                s = {k: raw[k] for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz", "q", "dq", "contact", "goal", "status")}
            numbers = [s[k] for k in ("x", "y", "z", "vx", "vy", "vz", "roll", "pitch", "yaw", "wx", "wy", "wz")] + s["q"] + s["dq"] + s["goal"]
            if len(s["q"]) == len(s["dq"]) == 12 and all(math.isfinite(v) for v in numbers):
                return dict(s)
            return {"status": "unreadable", "why": "a list has the wrong length or a number is not finite"}
        except (KeyError, TypeError, IndexError) as err:
            return {"status": "unreadable", "why": f"{type(err).__name__} {err}"}

    @staticmethod
    def second(raw):
        b, j = raw["base"], raw["joints"]
        s = dict(zip(("x", "y", "z"), b["pos"]))
        s.update(zip(("vx", "vy", "vz"), b["vel"]))
        s.update(zip(("roll", "pitch", "yaw"), b["rpy"]))
        s.update(zip(("wx", "wy", "wz"), b["gyro"]))
        return dict(s, q=j["pos"], dq=j["vel"], contact=[raw["feet"]["L"], raw["feet"]["R"]], goal=raw["nav"]["goal"], status=raw["state"])

    @staticmethod
    def third(raw):
        i, o, j = raw["imu"], raw["odom"], raw["joints"]
        s = {"x": o["x_m"], "y": o["y_m"], "z": o["z_m"], "roll": i["roll_deg"] * RAD, "pitch": i["pitch_deg"] * RAD, "yaw": i["yaw_deg"] * RAD}
        s.update(zip(("vx", "vy", "vz"), o["v_mps"]))
        s.update((k, v * RAD) for k, v in zip(("wx", "wy", "wz"), i["gyro_dps"]))
        return dict(s, q=[j[n]["pos_deg"] * RAD for n in JOINTS], dq=[j[n]["vel_dps"] * RAD for n in JOINTS],
                    contact=[int(raw["feet"]["left"]), int(raw["feet"]["right"])], goal=raw["nav"]["waypoint"], status=raw["state"].lower())
