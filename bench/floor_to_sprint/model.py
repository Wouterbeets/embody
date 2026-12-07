"""18-DOF humanoid robot and obstacle/sprint arena for blind floor-to-sprint learning."""
from __future__ import annotations

import math

BODY_NAMES = (
    "pelvis",
    "torso",
    "l_uarm",
    "l_farm",
    "r_uarm",
    "r_farm",
    "l_thigh",
    "l_shin",
    "l_foot",
    "r_thigh",
    "r_shin",
    "r_foot",
)

JOINT_NAMES = (
    "l_hip_yaw",
    "l_hip_roll",
    "l_hip_pitch",
    "l_knee",
    "l_ankle_pitch",
    "l_ankle_roll",
    "r_hip_yaw",
    "r_hip_roll",
    "r_hip_pitch",
    "r_knee",
    "r_ankle_pitch",
    "r_ankle_roll",
    "l_shoulder_pitch",
    "l_shoulder_roll",
    "l_elbow",
    "r_shoulder_pitch",
    "r_shoulder_roll",
    "r_elbow",
)

OBSTACLES = (
    {"id": 0, "x": 6.0, "y": 0.0, "r": 0.50, "h": 1.40},
    {"id": 1, "x": 11.5, "y": 0.55, "r": 0.45, "h": 1.40},
)

SPRINT_START_X = 16.0
SPRINT_FINISH_X = 26.0
SPRINT_LANE_Y = (-1.5, 1.5)

HUMANOID_ARENA_XML = """
<mujoco model="floor_to_sprint_arena">
  <compiler angle="degree" coordinate="local" inertiafromgeom="true"/>
  <option integrator="RK4" timestep="0.001"/>
  <visual>
    <headlight diffuse="0.74 0.74 0.78" ambient="0.34 0.34 0.38" specular="0.25 0.25 0.25"/>
    <rgba haze="0.08 0.11 0.16 1"/>
  </visual>
  <asset>
    <texture builtin="checker" height="512" name="texplane" rgb1="0.14 0.17 0.22" rgb2="0.20 0.24 0.30" type="2d" width="512"/>
    <material name="MatPlane" reflectance="0.16" shininess="0.35" specular="0.25" texrepeat="100 100" texture="texplane"/>
    <material name="chassis_mat" rgba="0.16 0.18 0.22 1" specular="0.4" shininess="0.6"/>
    <material name="accent_mat" rgba="0.95 0.62 0.12 1" specular="0.5" shininess="0.7"/>
    <material name="visor_mat" rgba="0.10 0.88 0.62 1" specular="0.8" shininess="0.9"/>
    <material name="limb_mat" rgba="0.32 0.36 0.42 1" specular="0.3" shininess="0.5"/>
    <material name="arm_mat" rgba="0.38 0.44 0.52 1" specular="0.35" shininess="0.5"/>
    <material name="foot_mat" rgba="0.86 0.28 0.16 1" specular="0.3" shininess="0.4"/>
    <material name="hand_mat" rgba="0.95 0.62 0.12 1" specular="0.35" shininess="0.5"/>
    <material name="obs_mat" rgba="0.88 0.24 0.24 1" specular="0.3" shininess="0.5"/>
    <material name="pad_mat" rgba="0.20 0.52 0.90 0.45"/>
    <material name="wp_mat" rgba="0.96 0.76 0.16 0.55"/>
    <material name="start_mat" rgba="0.16 0.85 0.42 0.80"/>
    <material name="finish_mat" rgba="0.98 0.82 0.14 0.85"/>
    <material name="lane_mat" rgba="0.85 0.88 0.92 0.35"/>
  </asset>
  <default>
    <joint armature="0.06" damping="1.5" limited="true"/>
    <geom conaffinity="0" condim="3" density="900" friction="1.0 0.05 0.01" margin="0.005"/>
  </default>
  <worldbody>
    <light cutoff="100" diffuse="1 1 1" dir="-0.3 0.25 -1.2" directional="true" pos="6 0 8" specular=".2 .2 .2"/>
    <geom conaffinity="1" condim="3" material="MatPlane" name="floor" pos="10 0 0" size="140 140 0.1" type="plane"/>

    <!-- Visual floor markers (non-colliding) -->
    <geom name="wake_pad" type="cylinder" pos="0 0 0.001" size="0.8 0.001" material="pad_mat" contype="0" conaffinity="0"/>
    <geom name="wp1_pad" type="cylinder" pos="3.0 0 0.001" size="0.45 0.001" material="wp_mat" contype="0" conaffinity="0"/>
    <geom name="wp2_pad" type="cylinder" pos="9.0 0 0.001" size="0.45 0.001" material="wp_mat" contype="0" conaffinity="0"/>
    <geom name="wp3_pad" type="cylinder" pos="14.0 0 0.001" size="0.45 0.001" material="wp_mat" contype="0" conaffinity="0"/>

    <!-- 10m Sprint Track (x = 16.0 .. 26.0, y in [-1.5, 1.5]) -->
    <geom name="sprint_start_line" type="box" pos="16.0 0 0.002" size="0.08 1.5 0.002" material="start_mat" contype="0" conaffinity="0"/>
    <geom name="sprint_finish_line" type="box" pos="26.0 0 0.002" size="0.08 1.5 0.002" material="finish_mat" contype="0" conaffinity="0"/>
    <geom name="sprint_lane_l" type="box" pos="21.0 1.5 0.002" size="5.1 0.04 0.002" material="lane_mat" contype="0" conaffinity="0"/>
    <geom name="sprint_lane_r" type="box" pos="21.0 -1.5 0.002" size="5.1 0.04 0.002" material="lane_mat" contype="0" conaffinity="0"/>

    <!-- Solid physical obstacle pillars (collidable from t=0) -->
    <geom name="obstacle_0" type="cylinder" pos="6.0 0.0 0.70" size="0.50 0.70" material="obs_mat" contype="1" conaffinity="1" friction="0.8 0.05 0.01"/>
    <geom name="obstacle_1" type="cylinder" pos="11.5 0.55 0.70" size="0.45 0.70" material="obs_mat" contype="1" conaffinity="1" friction="0.8 0.05 0.01"/>

    <!-- 18-DOF Humanoid Robot (standing pelvis z=0.92; starts dropped flat on floor in world.py) -->
    <body name="pelvis" pos="0 0 0.92">
      <camera name="track" mode="trackcom" pos="-2.3 -2.6 1.55" xyaxes="0.75 -0.66 0 0.20 0.23 0.95"/>
      <joint name="root" type="free" armature="0" damping="0" limited="false"/>
      <geom name="pelvis_geom" type="box" size="0.10 0.14 0.065" material="chassis_mat" mass="6.5"/>

      <!-- Upper Torso + Head (origin at chest center, +0.26 above pelvis) -->
      <body name="torso" pos="0 0 0.26">
        <geom name="chest_geom" type="box" pos="0 0 0.0" size="0.10 0.15 0.17" material="chassis_mat" mass="13.5"/>
        <geom name="core_badge" type="box" pos="0.102 0 0.02" size="0.01 0.05 0.05" material="accent_mat" mass="0.1"/>
        <geom name="head_geom" type="sphere" pos="0 0 0.27" size="0.09" material="chassis_mat" mass="3.0"/>
        <geom name="visor_geom" type="box" pos="0.082 0 0.28" size="0.022 0.06 0.025" material="visor_mat" mass="0.1"/>

        <!-- LEFT ARM (y = +0.20, shoulder z = +0.12 relative to torso) -->
        <body name="l_uarm" pos="0 0.20 0.12">
          <joint name="l_shoulder_pitch" type="hinge" axis="0 1 0" range="-170 75"/>
          <joint name="l_shoulder_roll" type="hinge" axis="1 0 0" range="-25 140"/>
          <geom name="l_uarm_geom" type="capsule" fromto="0 0 0 0 0 -0.29" size="0.036" material="arm_mat" mass="1.8"/>
          <body name="l_farm" pos="0 0 -0.29">
            <joint name="l_elbow" type="hinge" axis="0 1 0" range="-140 5"/>
            <geom name="l_farm_geom" type="capsule" fromto="0 0 0 0 0 -0.28" size="0.032" material="arm_mat" mass="1.3"/>
            <geom name="l_hand_geom" type="sphere" pos="0 0 -0.29" size="0.046" conaffinity="1" friction="1.1 0.05 0.01" material="hand_mat" mass="0.3"/>
          </body>
        </body>

        <!-- RIGHT ARM (y = -0.20, shoulder z = +0.12 relative to torso) -->
        <body name="r_uarm" pos="0 -0.20 0.12">
          <joint name="r_shoulder_pitch" type="hinge" axis="0 1 0" range="-170 75"/>
          <joint name="r_shoulder_roll" type="hinge" axis="1 0 0" range="-140 25"/>
          <geom name="r_uarm_geom" type="capsule" fromto="0 0 0 0 0 -0.29" size="0.036" material="arm_mat" mass="1.8"/>
          <body name="r_farm" pos="0 0 -0.29">
            <joint name="r_elbow" type="hinge" axis="0 1 0" range="-140 5"/>
            <geom name="r_farm_geom" type="capsule" fromto="0 0 0 0 0 -0.28" size="0.032" material="arm_mat" mass="1.3"/>
            <geom name="r_hand_geom" type="sphere" pos="0 0 -0.29" size="0.046" conaffinity="1" friction="1.1 0.05 0.01" material="hand_mat" mass="0.3"/>
          </body>
        </body>
      </body>

      <!-- LEFT LEG (y = +0.105) -->
      <body name="l_thigh" pos="0 0.105 -0.05">
        <joint name="l_hip_yaw" type="hinge" axis="0 0 1" range="-30 30"/>
        <joint name="l_hip_roll" type="hinge" axis="1 0 0" range="-35 35"/>
        <joint name="l_hip_pitch" type="hinge" axis="0 1 0" range="-125 60"/>
        <geom name="l_thigh_geom" type="capsule" fromto="0 0 0 0 0 -0.40" size="0.052" material="limb_mat" mass="4.5"/>
        <body name="l_shin" pos="0 0 -0.40">
          <joint name="l_knee" type="hinge" axis="0 1 0" range="-5 140"/>
          <geom name="l_shin_geom" type="capsule" fromto="0 0 0 0 0 -0.40" size="0.042" material="limb_mat" mass="3.0"/>
          <body name="l_foot" pos="0 0 -0.40">
            <joint name="l_ankle_pitch" type="hinge" axis="0 1 0" range="-55 55"/>
            <joint name="l_ankle_roll" type="hinge" axis="1 0 0" range="-30 30"/>
            <geom name="l_foot_geom" type="box" pos="0.035 0 -0.035" size="0.115 0.055 0.025" conaffinity="1" friction="1.1 0.05 0.01" material="foot_mat" mass="1.2"/>
          </body>
        </body>
      </body>

      <!-- RIGHT LEG (y = -0.105) -->
      <body name="r_thigh" pos="0 -0.105 -0.05">
        <joint name="r_hip_yaw" type="hinge" axis="0 0 1" range="-30 30"/>
        <joint name="r_hip_roll" type="hinge" axis="1 0 0" range="-35 35"/>
        <joint name="r_hip_pitch" type="hinge" axis="0 1 0" range="-125 60"/>
        <geom name="r_thigh_geom" type="capsule" fromto="0 0 0 0 0 -0.40" size="0.052" material="limb_mat" mass="4.5"/>
        <body name="r_shin" pos="0 0 -0.40">
          <joint name="r_knee" type="hinge" axis="0 1 0" range="-5 140"/>
          <geom name="r_shin_geom" type="capsule" fromto="0 0 0 0 0 -0.40" size="0.042" material="limb_mat" mass="3.0"/>
          <body name="r_foot" pos="0 0 -0.40">
            <joint name="r_ankle_pitch" type="hinge" axis="0 1 0" range="-55 55"/>
            <joint name="r_ankle_roll" type="hinge" axis="1 0 0" range="-30 30"/>
            <geom name="r_foot_geom" type="box" pos="0.035 0 -0.035" size="0.115 0.055 0.025" conaffinity="1" friction="1.1 0.05 0.01" material="foot_mat" mass="1.2"/>
          </body>
        </body>
      </body>
    </body>
  </worldbody>

  <actuator>
    <motor name="l_hip_yaw_m"        joint="l_hip_yaw"        gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_hip_roll_m"       joint="l_hip_roll"       gear="150" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_hip_pitch_m"      joint="l_hip_pitch"      gear="220" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_knee_m"           joint="l_knee"           gear="220" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_ankle_pitch_m"    joint="l_ankle_pitch"    gear="120" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_ankle_roll_m"     joint="l_ankle_roll"     gear="80"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_hip_yaw_m"        joint="r_hip_yaw"        gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_hip_roll_m"       joint="r_hip_roll"       gear="150" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_hip_pitch_m"      joint="r_hip_pitch"      gear="220" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_knee_m"           joint="r_knee"           gear="220" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_ankle_pitch_m"    joint="r_ankle_pitch"    gear="120" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_ankle_roll_m"     joint="r_ankle_roll"     gear="80"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_shoulder_pitch_m" joint="l_shoulder_pitch" gear="100" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_shoulder_roll_m"  joint="l_shoulder_roll"  gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="l_elbow_m"          joint="l_elbow"          gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_shoulder_pitch_m" joint="r_shoulder_pitch" gear="100" ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_shoulder_roll_m"  joint="r_shoulder_roll"  gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
    <motor name="r_elbow_m"          joint="r_elbow"          gear="90"  ctrllimited="true" ctrlrange="-1 1"/>
  </actuator>
</mujoco>
"""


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
