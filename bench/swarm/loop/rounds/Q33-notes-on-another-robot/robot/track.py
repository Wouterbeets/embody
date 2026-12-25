#!/usr/bin/env python3
"""What the scripts and the minds are told about a robot, all taken from robots.json: track.py ROBOT prints its interface.md."""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = json.loads((HERE.parents[2] / "kit/robo12/track-v3.json").read_text())
ROBOTS = json.loads((HERE / "robots.json").read_text())
AXIS = {"hip_yaw": ("z", "-25 to 25"), "hip_roll": ("x", "-28 to 28"), "hip_pitch": ("y", "-75 to 55"), "knee": ("y", "-5 to 115"), "ankle_pitch": ("y", "-45 to 45"), "ankle_roll": ("x", None)}
REST = {"hip_pitch": -.12, "knee": .24, "ankle_pitch": -.12}


def spec(robot):
    """The track, for loop.trial. Never frozen or used for exams."""
    walk = "{kit}/../rounds/" + HERE.parent.name + "/robot/walk.py"
    return dict(KIT, run=["{python}", walk, robot, "{body}", "{family}", "{seed}", "{log}"], trials_per_family=12)


def rest(robot):
    """Joint angles at the start, in the robot's own order, and the height of the pelvis."""
    r = ROBOTS[robot]
    return [REST.get(n.split("_", 1)[1], 0.) for n in r["order"]], round(.05 + (r["thigh"] + r["shin"]) * math.cos(.12) + .0708, 3)


def interface(robot):
    r, torque = ROBOTS[robot], dict(zip(AXIS, ROBOTS[robot]["torque"]))
    rows = ["| index | joint | axis | range, degrees | torque at command 1, Nm |", "|---:|---|---|---|---:|"]
    for i, name in enumerate(r["order"]):
        side, j = name.split("_", 1)
        axis, span = AXIS[j]
        rows.append(f"| {i} | {dict(l='left', r='right')[side]} {j.replace('_', ' ')} | {axis} | {span or '-{0} to {0}'.format(r['ankle_roll_range'])} | {torque[j]} |")
    w = r["weight"]
    fill = {"JOINTS": "\n".join(rows), "HIP": r["hip_y"], "THIGH": r["thigh"], "SHIN": r["shin"], "TOE": r["toe"], "HEEL": r["heel"], "WIDTH": r["foot_width"], "START": rest(robot)[1],
            "TRUNK_KG": round(30.8 * w, 1), "THIGH_KG": round(4.5 * w, 1), "SHIN_KG": round(3 * w, 1), "FOOT_KG": round(1.2 * w, 1)}
    text = (HERE / "INTERFACE.md").read_text()
    for k, v in fill.items():
        assert "{" + k + "}" in text, k
        text = text.replace("{" + k + "}", str(v))
    return text


if __name__ == "__main__":
    print(interface(sys.argv[1]), end="")
