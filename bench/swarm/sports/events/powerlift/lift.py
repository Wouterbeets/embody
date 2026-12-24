"""Powerlift bodies: the official model, and a fast copy for training with fewer fingers and a bar of any weight.

The official bar weighs 104 kg, twice the robot. MuJoCo counts both the drawn and the colliding plates.
"""
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

SRC = Path(os.environ.get("HB_SRC", Path.home() / "humanoid-bench"))
OFFICIAL = SRC / "humanoid_bench" / "assets" / "envs" / "h1hand_pos_powerlift.xml"
FINGER = ("ffknuckle", "mfknuckle", "rfknuckle", "lfmetacarpal", "thbase")
DIGIT = ("FF", "MF", "RF", "LF", "TH")
FULL = 103.97


def official():
    return mujoco.MjModel.from_xml_path(str(OFFICIAL))


def fast(masses=(FULL,), timestep=0.004):
    """One model per bar mass: no fingers, and only the collisions that matter for lifting."""
    m = official()
    flat = OFFICIAL.with_name(f"_flat_{os.getpid()}.xml")          # mesh paths are relative to this folder
    try:
        mujoco.mj_saveLastXML(str(flat), m)
        root = ET.parse(flat).getroot()
        digit = lambda n: n[:3] in ("lh_", "rh_") and any(f in n for f in DIGIT)
        for parent in list(root.iter()):
            for child in list(parent):
                name = child.get("name") or ""
                if child.tag == "body" and any(name.endswith(f) for f in FINGER) or \
                   child.tag == "general" and digit(name) or \
                   child.tag == "exclude" and "thproximal" in child.get("body1") or \
                   child.tag in ("tendon", "keyframe"):
                    parent.remove(child)
        ET.ElementTree(root).write(flat)
        out = [mujoco.MjModel.from_xml_path(str(flat)) for _ in masses]
    finally:
        flat.unlink(missing_ok=True)
    for f, kg in zip(out, masses):
        f.opt.timestep = timestep
        for g in np.flatnonzero(f.geom_contype):
            name = f.body(f.geom_bodyid[g]).name
            arm = any(p in name for p in ("shoulder_yaw", "elbow", "palm"))
            trunk = any(p in name for p in ("torso", "pelvis", "hip_pitch", "knee"))
            # bits: 1 floor, 2 bar, 4 arm
            f.geom_contype[g], f.geom_conaffinity[g] = \
                (1, 0) if name == "world" else (2, 1) if name == "dumbbell" else (4, 3) if arm else (0, 7) if trunk else (0, 3)
        b = f.body("dumbbell").id
        f.body_inertia[b] *= kg / f.body_mass[b]
        f.body_mass[b] = kg
        mujoco.mj_setConst(f, mujoco.MjData(f))
    return out
