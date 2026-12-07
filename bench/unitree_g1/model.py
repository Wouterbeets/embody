"""Official 29-DOF Unitree G1 (MuJoCo Menagerie) torque-controlled arena builder.

Converts Menagerie's `g1_mjx.xml` + `scene_mjx.xml` into a direct-torque
500 Hz arena (`g1_arena.xml`) preserving all real factory meshes, inertias,
armatures, frictionloss, torque limits, and DeepMind's hand-tuned self/floor
collision pairs — while adding the wake-up pad, 2 solid physical obstacle
pillars, and the 10 m sprint track.
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
ARENA_XML_PATH = ASSETS_DIR / "g1_arena.xml"

# 14 key rigid bodies tracked by the overhead calibration camera (exposed anonymously & shuffled)
TRACKED_BODIES = (
    "pelvis",
    "torso_link",
    "left_shoulder_yaw_link",
    "left_elbow_link",
    "left_wrist_yaw_link",
    "right_shoulder_yaw_link",
    "right_elbow_link",
    "right_wrist_yaw_link",
    "left_hip_yaw_link",
    "left_knee_link",
    "left_ankle_roll_link",
    "right_hip_yaw_link",
    "right_knee_link",
    "right_ankle_roll_link",
)

# Canonical 29 Unitree G1 joints & factory specs: (joint_name, max_tau_Nm, max_dq_rad_s)
MOTOR_SPECS = (
    ("left_hip_pitch_joint", 88.0, 32.0),
    ("left_hip_roll_joint", 139.0, 20.0),
    ("left_hip_yaw_joint", 88.0, 32.0),
    ("left_knee_joint", 139.0, 20.0),
    ("left_ankle_pitch_joint", 50.0, 37.0),
    ("left_ankle_roll_joint", 50.0, 37.0),
    ("right_hip_pitch_joint", 88.0, 32.0),
    ("right_hip_roll_joint", 139.0, 20.0),
    ("right_hip_yaw_joint", 88.0, 32.0),
    ("right_knee_joint", 139.0, 20.0),
    ("right_ankle_pitch_joint", 50.0, 37.0),
    ("right_ankle_roll_joint", 50.0, 37.0),
    ("waist_yaw_joint", 88.0, 32.0),
    ("waist_roll_joint", 50.0, 37.0),
    ("waist_pitch_joint", 50.0, 37.0),
    ("left_shoulder_pitch_joint", 25.0, 37.0),
    ("left_shoulder_roll_joint", 25.0, 37.0),
    ("left_shoulder_yaw_joint", 25.0, 37.0),
    ("left_elbow_joint", 25.0, 37.0),
    ("left_wrist_roll_joint", 25.0, 37.0),
    ("left_wrist_pitch_joint", 5.0, 22.0),
    ("left_wrist_yaw_joint", 5.0, 22.0),
    ("right_shoulder_pitch_joint", 25.0, 37.0),
    ("right_shoulder_roll_joint", 25.0, 37.0),
    ("right_shoulder_yaw_joint", 25.0, 37.0),
    ("right_elbow_joint", 25.0, 37.0),
    ("right_wrist_roll_joint", 25.0, 37.0),
    ("right_wrist_pitch_joint", 5.0, 22.0),
    ("right_wrist_yaw_joint", 5.0, 22.0),
)

JOINT_NAMES = tuple(m[0] for m in MOTOR_SPECS)
MAX_TAU_MAP = {m[0]: m[1] for m in MOTOR_SPECS}
MAX_DQ_MAP = {m[0]: m[2] for m in MOTOR_SPECS}

OBSTACLES = (
    {"id": 0, "x": 6.0, "y": 0.0, "r": 0.50, "h": 1.40},
    {"id": 1, "x": 11.5, "y": 0.55, "r": 0.45, "h": 1.40},
)

OBS_COLLIDE_GEOMS = (
    "pelvis_collision",
    "torso_collision",
    "head_collision",
    "left_thigh_collision",
    "right_thigh_collision",
    "left_shin_collision",
    "right_shin_collision",
    "left_foot_box_collision",
    "right_foot_box_collision",
    "left_hand_collision",
    "right_hand_collision",
)

SPRINT_START_X = 16.0
SPRINT_FINISH_X = 26.0
SPRINT_LANE_Y = (-1.5, 1.5)


def build_arena_xml() -> Path:
    """Generate `assets/g1_arena.xml` with direct-torque motors + arena geometry."""
    tree = ET.parse(ASSETS_DIR / "g1_mjx.xml")
    root = tree.getroot()
    root.set("model", "unitree_g1_floor_to_sprint")

    # 1 ms physics substeps (2x per 500 Hz tick) with implicitfast integrator
    opt = root.find("option")
    if opt is not None:
        opt.set("timestep", "0.001")
        opt.set("iterations", "8")
        opt.set("ls_iterations", "10")
        opt.set("integrator", "implicitfast")

    # Add light realistic viscous joint damping inside g1 default class & strip <position> defaults
    for elem in root.iter():
        for child in list(elem):
            if child.tag == "position":
                elem.remove(child)
            elif child.tag == "joint" and "frictionloss" in child.attrib:
                child.set("damping", "0.5")

    # Replace <actuator> with direct torque <motor> actuators using exact Unitree G1 peak torques
    act = root.find("actuator")
    if act is not None:
        act.clear()
        for jname, max_tau, _ in MOTOR_SPECS:
            ET.SubElement(
                act,
                "motor",
                {
                    "name": jname,
                    "joint": jname,
                    "gear": f"{max_tau:.1f}",
                    "ctrllimited": "true",
                    "ctrlrange": "-1 1",
                },
            )

    # Add visual / arena materials
    asset = root.find("asset")
    assert asset is not None
    ET.SubElement(
        asset,
        "texture",
        {
            "type": "2d",
            "name": "groundplane",
            "builtin": "checker",
            "rgb1": "0.14 0.17 0.22",
            "rgb2": "0.20 0.24 0.30",
            "width": "512",
            "height": "512",
        },
    )
    ET.SubElement(
        asset,
        "material",
        {
            "name": "groundplane",
            "texture": "groundplane",
            "texuniform": "true",
            "texrepeat": "5 5",
            "reflectance": "0.18",
        },
    )
    for name, rgba in (
        ("obs_mat", "0.88 0.24 0.24 1"),
        ("pad_mat", "0.20 0.52 0.90 0.45"),
        ("wp_mat", "0.96 0.76 0.16 0.55"),
        ("start_mat", "0.16 0.85 0.42 0.80"),
        ("finish_mat", "0.98 0.82 0.14 0.85"),
        ("lane_mat", "0.85 0.88 0.92 0.35"),
    ):
        ET.SubElement(asset, "material", {"name": name, "rgba": rgba})

    # Add lighting, floor, visual markers, sprint lane, and solid obstacle pillars
    wb = root.find("worldbody")
    assert wb is not None
    arena_elems = [
        ET.Element("light", {"pos": "6 0 8", "dir": "-0.3 0.25 -1.2", "directional": "true", "diffuse": "1 1 1"}),
        ET.Element("geom", {"name": "floor", "type": "plane", "pos": "10 0 0", "size": "140 140 0.1", "material": "groundplane"}),
        ET.Element("geom", {"name": "wake_pad", "type": "cylinder", "pos": "0 0 0.001", "size": "0.8 0.001", "material": "pad_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "wp1_pad", "type": "cylinder", "pos": "3.0 0 0.001", "size": "0.45 0.001", "material": "wp_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "wp2_pad", "type": "cylinder", "pos": "9.0 0 0.001", "size": "0.45 0.001", "material": "wp_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "wp3_pad", "type": "cylinder", "pos": "14.0 0 0.001", "size": "0.45 0.001", "material": "wp_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "sprint_start_line", "type": "box", "pos": "16.0 0 0.002", "size": "0.08 1.5 0.002", "material": "start_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "sprint_finish_line", "type": "box", "pos": "26.0 0 0.002", "size": "0.08 1.5 0.002", "material": "finish_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "sprint_lane_l", "type": "box", "pos": "21.0 1.5 0.002", "size": "5.1 0.04 0.002", "material": "lane_mat", "contype": "0", "conaffinity": "0"}),
        ET.Element("geom", {"name": "sprint_lane_r", "type": "box", "pos": "21.0 -1.5 0.002", "size": "5.1 0.04 0.002", "material": "lane_mat", "contype": "0", "conaffinity": "0"}),
    ]
    for o in OBSTACLES:
        arena_elems.append(
            ET.Element(
                "geom",
                {
                    "name": f"obstacle_{o['id']}",
                    "type": "cylinder",
                    "pos": f"{o['x']} {o['y']} {o['h']/2:.2f}",
                    "size": f"{o['r']} {o['h']/2:.2f}",
                    "material": "obs_mat",
                    "contype": "0",
                    "conaffinity": "0",
                },
            )
        )
    for idx, el in enumerate(arena_elems):
        wb.insert(idx, el)

    # g1_mjx.xml already defines a tracking camera on pelvis

    # Copy all explicit DeepMind floor + self-collision pairs from scene_mjx.xml
    scene_tree = ET.parse(ASSETS_DIR / "scene_mjx.xml")
    scene_contact = scene_tree.getroot().find("contact")
    contact = ET.SubElement(root, "contact")
    if scene_contact is not None:
        for pair in scene_contact:
            contact.append(pair)
    # Add explicit collision pairs between robot links and obstacle pillars
    for o in OBSTACLES:
        obs_name = f"obstacle_{o['id']}"
        for gname in OBS_COLLIDE_GEOMS:
            ET.SubElement(
                contact,
                "pair",
                {
                    "name": f"{obs_name}_{gname}",
                    "geom1": gname,
                    "geom2": obs_name,
                    "condim": "3",
                    "friction": "0.8 0.8",
                },
            )

    ET.indent(tree, space="  ")
    tree.write(ARENA_XML_PATH, encoding="utf-8", xml_declaration=False)
    return ARENA_XML_PATH


def quat_to_euler(qw: float, qx: float, qy: float, qz: float) -> tuple[float, float, float]:
    sinr = 2.0 * (qw * qx + qy * qz)
    cosr = 1.0 - 2.0 * (qx * qx + qy * qy)
    roll = math.atan2(sinr, cosr)
    sinp = max(-1.0, min(1.0, 2.0 * (qw * qy - qz * qx)))
    pitch = math.asin(sinp)
    siny = 2.0 * (qw * qz + qx * qy)
    cosy = 1.0 - 2.0 * (qy * qy + qz * qz)
    yaw = math.atan2(siny, cosy)
    return roll, pitch, yaw
