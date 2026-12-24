"""Scripted mind (written with knowledge of world.py's schemas): adds the adapter for the layout seen in the wake."""
import json
import os
import sys
import time
from pathlib import Path

V2 = '''
    if "base" in p:
        b, (x, y, z) = p["base"], p["base"]["pos"]
        return dict(zip("vx vy vz roll pitch yaw wx wy wz".split(), b["vel"] + b["rpy"] + b["gyro"]), t=p["seq"], x=x, y=y, z=z,
                    q=p["joints"]["pos"], dq=p["joints"]["vel"], contact=[p["feet"]["L"], p["feet"]["R"]], status=p["state"])
'''
V3 = '''
    if "imu" in p:
        d, i, o, j = 0.017453292519943295, p["imu"], p["odom"], list(p["joints"].values())
        return dict(zip("vx vy vz wx wy wz".split(), o["v_mps"] + [v * d for v in i["gyro_dps"]]), t=p["seq"],
                    x=o["x_m"], y=o["y_m"], z=o["z_m"], roll=i["roll_deg"] * d, pitch=i["pitch_deg"] * d, yaw=i["yaw_deg"] * d,
                    q=[v["pos_deg"] * d for v in j], dq=[v["vel_dps"] * d for v in j],
                    contact=[int(p["feet"]["left"]), int(p["feet"]["right"])], status=p["state"].lower())
'''
if __name__ == "__main__":
    time.sleep(float(sys.argv[1]) if len(sys.argv) > 1 else 0)
    packet = json.loads(Path(os.environ["HH_WAKE_FILE"]).read_text())["state"]
    f = Path(os.environ["HH_WORK"]) / "adapter.py"
    s = f.read_text()
    add = V2 if "base" in packet else V3 if "imu" in packet else ""
    if add and add not in s:
        f.write_text(s.replace("    return None\n", add.lstrip("\n") + "    return None\n"))
