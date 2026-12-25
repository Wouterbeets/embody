#!/usr/bin/env python3
"""The robo12 walker with another robot in it: walk.py ROBOT BODY FAMILY SEED [LOG]

Route, troubles, noise, cage and score are the kit's version 3, full marks at 2 m/s. Lagging motors and senses and slippery ice are version 4's.
`robots.json` holds what differs from the kit's robot. This file needs `bench/robo`, `kit/robo12` and `kit/robo12late` as they are and stops if the robot in there
no longer matches.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("late", HERE.parents[2] / "kit/robo12late/play.py")
late = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(late)
import world  # noqa: E402  (on the path since the line above)

ROBOTS = json.loads((HERE / "robots.json").read_text())
KIT_XML, SOLE = world.HUMANOID_XML, .06          # m from ankle to sole
JOINTS = [j.split("_", 1)[1] for j in world.JOINT_NAMES[:6]]


def swap(xml, pattern, new, times):
    xml, n = re.subn(pattern, new, xml)
    assert n == times, f"the kit's robot has changed: {pattern} is there {n} times"
    return xml


def model(r):
    """The kit's robot, rewritten to the numbers of `r`."""
    xml = swap(KIT_XML, r'mass="([\d.]+)"', lambda m: f'mass="{float(m[1]) * r["weight"]:.4f}"', 13)
    xml = swap(xml, r'pos="0 (-?)0\.105 -0\.05"', rf'pos="0 \g<1>{r["hip_y"]} -0.05"', 2)
    for part, below in (("thigh", "shin"), ("shin", "foot")):
        xml = swap(xml, rf'(_{part}_geom"[^>]*fromto="0 0 0 0 0 -)0\.40"', rf'\g<1>{r[part]}"', 2)
        xml = swap(xml, rf'(_{below}_body" pos="0 0 -)0\.40"', rf'\g<1>{r[part]}"', 2)
    toe, heel, half = r["toe"], r["heel"], r["foot_width"] / 2
    xml = swap(xml, r'pos="0\.035 0 -0\.035" size="0\.115 0\.055 0\.025"', f'pos="{(toe - heel) / 2:.4f} 0 -0.035" size="{(toe + heel) / 2:.4f} {half} 0.025"', 2)
    for joint, nm in zip(JOINTS, r["torque"]):
        xml = swap(xml, rf'(_{joint}_m"[^>]*gear=")\d+"', rf'\g<1>{nm}"', 2)
    lim = r["ankle_roll_range"]
    return swap(xml, r'(_ankle_roll" [^>]*range=")-25 25"', rf'\g<1>-{lim} {lim}"', 2)


def order(r):
    """Where each entry of the robot's own lists of joints sits in the kit's list."""
    return [world.JOINT_NAMES.index(n) for n in r["order"]]


def start_height(r):
    bent = world.math.cos(.12)                  # both halves of the leg lean 0.12 rad; the last centimetre is the kit's drop at the start
    return round(.05 + (r["thigh"] + r["shin"]) * bent + SOLE + .0108, 3)


def another(r):
    height, at = start_height(r), order(r)

    class Another(late.Late):
        def _stand(self, x, y, yaw):
            super()._stand(x, y, yaw)
            self.data.qpos[2] = height
            world.mujoco.mj_forward(self.model, self.data)

        def command(self, u, now):
            if isinstance(u, (list, tuple)) and len(u) == 12:
                kit = [0.] * 12
                for i, v in zip(at, u):
                    kit[i] = v
                u = kit
            super().command(u, now)

        def obs(self):
            s = super().obs()                   # may be handed out again while the senses lag, so it is copied, not changed
            if "q" in s:
                return dict(s, q=[s["q"][i] for i in at], dq=[s["dq"][i] for i in at])
            if "base" in s:
                return dict(s, joints={k: [v[i] for i in at] for k, v in s["joints"].items()})
            return dict(s, joints={n: s["joints"][n] for n in r["order"]})

    return Another


def run(robot, body, family, seed, log=None):
    r = ROBOTS[robot]
    world.HUMANOID_XML, late.Late = model(r), another(r)
    return late.run(body, family, seed, log, pace=2.)


if __name__ == "__main__":
    a = sys.argv
    try:
        print(json.dumps(run(a[1], a[2], a[3], int(a[4]), a[5] if len(a) > 5 else None)))
    except late.play.BodyError as err:
        print(json.dumps({"body_error": str(err)}))
