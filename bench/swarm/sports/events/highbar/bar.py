"""High bar bodies: the official model, and a fast copy of it for training.

The fast copy drops the fingers and hinges each palm to the bar where the real grip settles. The official model holds the bar with finger contacts only; it swings the same way but steps ten times slower.
"""
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

SRC = Path(os.environ.get("HB_SRC", Path.home() / "humanoid-bench"))
OFFICIAL = SRC / "humanoid_bench" / "assets" / "envs" / "h1strong_pos_highbar_hard.xml"
BAR = np.array([0.31, 0.0, 2.8])
HIP = (-2.45, 0.46)             # where thigh and pelvis collide in the official model; the joint itself allows 2.53
FINGER = ("ffknuckle", "mfknuckle", "rfknuckle", "lfmetacarpal", "thbase")
DIGIT = ("FF", "MF", "RF", "LF", "TH")


def official():
    return mujoco.MjModel.from_xml_path(str(OFFICIAL))


def settled_grip(m, seconds=0.5):
    """Where the bar's axis sits in each palm's frame once the robot hangs still."""
    d = mujoco.MjData(m)
    mujoco.mj_resetDataKeyframe(m, d, 0)
    mujoco.mj_step(m, d, int(seconds / m.opt.timestep))
    out = []
    for h in ("lh_palm", "rh_palm"):
        p = d.body(h).xpos
        for side in (-0.03, 0.03):                                  # two pins make a hinge: the fist resists twisting
            on_bar = np.array([BAR[0], p[1] + side, BAR[2]])
            out.append((h, d.body(h).xmat.reshape(3, 3).T @ (on_bar - p), on_bar))
    return out


def fast(timestep=0.004):
    m = official()
    grip = settled_grip(m)
    flat = OFFICIAL.with_name(f"_flat_{os.getpid()}.xml")          # mesh paths are relative to this folder
    try:
        mujoco.mj_saveLastXML(str(flat), m)
        root = ET.parse(flat).getroot()
        digit = lambda n: n[:3] in ("lh_", "rh_") and any(f in n for f in DIGIT + FINGER)
        for parent in list(root.iter()):
            for child in list(parent):
                name = child.get("name") or ""
                if child.tag == "body" and any(name.endswith(f) for f in FINGER) or \
                   child.tag == "general" and digit(name) or \
                   child.tag == "exclude" and "thproximal" in child.get("body1") or \
                   child.tag in ("tendon", "keyframe"):
                    parent.remove(child)
        eq = ET.SubElement(root, "equality")
        for h, a, _ in grip:
            ET.SubElement(eq, "connect", body1=h, body2="athletic_high_bar", anchor=" ".join(f"{x:.5f}" for x in a))
        ET.ElementTree(root).write(flat)
        f = mujoco.MjModel.from_xml_path(str(flat))
    finally:
        flat.unlink(missing_ok=True)
    f.opt.timestep = timestep
    f.eq_data[:, 3:6] = [w - f.body("athletic_high_bar").pos for _, _, w in grip]            # compiled from the wrong pose
    for s in ("left", "right"):
        f.joint(f"{s}_hip_pitch").range[:] = HIP
    solid = f.geom_contype > 0
    f.geom_contype[:] = f.geom_conaffinity[:] = 0                  # self-collision is checked in the official model
    for g in np.flatnonzero(solid):                                # but trunk and legs do hit the bar and the hands
        name = f.body(f.geom_bodyid[g]).name
        if name == "athletic_high_bar":
            f.geom_contype[g] = 1
        elif "palm" in name or "elbow" in name:
            f.geom_contype[g] = 2
        elif name in ("pelvis", "torso_link") or any(p in name for p in ("hip", "knee", "ankle")):
            f.geom_conaffinity[g] = 3
    return f
