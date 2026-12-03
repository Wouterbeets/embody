#!/usr/bin/env python3
"""MuJoCo 4.0.1 Cart Double/Triple Inverted Pendulum Swing-Up & Balance World (500 Hz).

Starts hanging straight down (q1 ≈ pi, q2 ≈ 0[, q3 ≈ 0]) and requires swinging all links
up to the inverted equilibrium (q_i ≈ 0 mod 2*pi) and holding upright within the track bounds
x in [-2.4, 2.4] m.

Supports:
  - `--links 2` (Cart-Double-Pendulum, 45 N max cart force)
  - `--links 3` (Cart-Triple-Pendulum, 65 N max cart force)
  - `--regime nominal` (pure swing-up + hold, varied initial perturbations across seeds)
  - `--regime shove` (swing-up + mid-balance horizontal impulse shove once upright)
  - Direct eval (`--cmd`), real `embody run` stdio mode (no `--cmd`), and studio GIF rendering (`--gif`).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import select
import statistics
import subprocess
import sys
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

import mujoco
import numpy as np

DT_SIM = 0.001
SUBSTEPS = 2          # 500 Hz control
DT_CTRL = DT_SIM * SUBSTEPS
TRACK_LIMIT = 2.4     # |x| > 2.4 m terminates as out-of-bounds

PLANTS = {
    "ladder": {"dt_sim": DT_SIM, "substeps": SUBSTEPS, "track": TRACK_LIMIT, "upright_tol": 0.22, "hold_s": 1.5, "full_episode": False},
    "uniform": {"dt_sim": 0.005, "substeps": 4, "track": 3.0, "upright_tol": 0.15, "hold_s": 5.0, "full_episode": True},
}
UNIFORM_MAX_F = 80.0
UNIFORM_TOTAL_LEN = 3.0
UNIFORM_TOTAL_MASS = 1.0
UNIFORM_DAMPING_TOTAL = 0.015
UNIFORM_NOISE_STD = 0.05
PALETTE = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1",
           "0.98 0.92 0.35 1", "0.98 0.35 0.85 1", "0.35 0.95 0.98 1", "0.98 0.55 0.30 1", "0.92 0.96 0.99 1"]


def build_mjcf(links: int) -> str:
    if links == 2:
        max_f = 45.0
        lengths = [0.45, 0.45]
        masses = [0.35, 0.30]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1"]
        cam_pos = "0 -3.75 0.10"
        cam_target = "0 0 0.10"
    elif links == 3:
        max_f = 65.0
        lengths = [0.42, 0.40, 0.38]
        masses = [0.34, 0.28, 0.22]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1"]
        cam_pos = "0 -4.55 0.14"
        cam_target = "0 0 0.14"
    elif links == 4:
        max_f = 85.0
        lengths = [0.38, 0.36, 0.34, 0.32]
        masses = [0.32, 0.26, 0.20, 0.16]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1"]
        cam_pos = "0 -5.20 0.16"
        cam_target = "0 0 0.16"
    elif links == 5:
        max_f = 110.0
        lengths = [0.34, 0.32, 0.30, 0.28, 0.26]
        masses = [0.30, 0.25, 0.20, 0.16, 0.12]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1"]
        cam_pos = "0 -5.60 0.18"
        cam_target = "0 0 0.18"
    elif links == 6:
        max_f = 135.0
        lengths = [0.30, 0.28, 0.26, 0.24, 0.22, 0.20]
        masses = [0.28, 0.24, 0.20, 0.16, 0.13, 0.10]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1", "0.98 0.92 0.35 1"]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    elif links == 7:
        max_f = 160.0
        lengths = [0.27, 0.25, 0.23, 0.21, 0.20, 0.18, 0.16]
        masses = [0.26, 0.22, 0.19, 0.16, 0.13, 0.11, 0.09]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1", "0.98 0.92 0.35 1", "0.98 0.35 0.85 1"]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    elif links == 8:
        max_f = 185.0
        lengths = [0.24, 0.22, 0.21, 0.19, 0.18, 0.17, 0.15, 0.14]
        masses = [0.24, 0.21, 0.18, 0.16, 0.14, 0.12, 0.10, 0.08]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1", "0.98 0.92 0.35 1", "0.98 0.35 0.85 1", "0.35 0.95 0.98 1"]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    elif links == 9:
        max_f = 210.0
        lengths = [0.21, 0.20, 0.19, 0.18, 0.17, 0.16, 0.14, 0.13, 0.12]
        masses = [0.22, 0.20, 0.18, 0.16, 0.14, 0.12, 0.10, 0.08, 0.06]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1", "0.98 0.92 0.35 1", "0.98 0.35 0.85 1", "0.35 0.95 0.98 1", "0.98 0.55 0.30 1"]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    elif links == 10:
        max_f = 235.0
        lengths = [0.20, 0.19, 0.18, 0.17, 0.16, 0.15, 0.13, 0.12, 0.11, 0.09]
        masses = [0.21, 0.19, 0.17, 0.15, 0.14, 0.12, 0.10, 0.09, 0.07, 0.06]
        colors = ["0.18 0.68 0.95 1", "0.98 0.68 0.18 1", "0.95 0.32 0.36 1", "0.68 0.42 0.98 1", "0.22 0.95 0.68 1", "0.98 0.92 0.35 1", "0.98 0.35 0.85 1", "0.35 0.95 0.98 1", "0.98 0.55 0.30 1", "0.92 0.96 0.99 1"]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    elif links >= 11 and links <= 20:
        max_f = 235.0 + 25.0 * (links - 10)
        # Smooth geometric taper summing to 1.50 m total length
        raw_l = [0.92 ** i for i in range(links)]
        s_l = sum(raw_l)
        lengths = [round(1.50 * v / s_l, 4) for v in raw_l]
        raw_m = [0.89 ** i for i in range(links)]
        s_m = sum(raw_m)
        masses = [round(1.40 * v / s_m, 4) for v in raw_m]
        colors = [PALETTE[i % len(PALETTE)] for i in range(links)]
        cam_pos = "0 -5.65 0.18"
        cam_target = "0 0 0.18"
    else:
        raise ValueError(f"links must be 2..20, got {links}")

    def nest_links(i: int) -> str:
        L = lengths[i]
        m = masses[i]
        col = colors[i]
        jname = f"hinge{i+1}"
        bname = f"link{i+1}"
        pos = "0 0 0" if i == 0 else f"0 0 {lengths[i-1]:.3f}"
        tip_site = f'<site name="tip" pos="0 0 {L:.3f}" size="0.036" rgba="0.96 0.98 1.0 1"/>' if i == links - 1 else ""
        child = nest_links(i + 1) if i + 1 < links else ""
        return f"""
        <body name="{bname}" pos="{pos}">
          <joint name="{jname}" type="hinge" axis="0 1 0" damping="0.004"/>
          <geom name="joint_cap_{i+1}" type="cylinder" fromto="0 -0.045 0 0 0.045 0" size="0.032" rgba="0.88 0.90 0.94 1" contype="0" conaffinity="0" mass="0.001"/>
          <geom name="rod_{i+1}" type="capsule" fromto="0 0 0 0 0 {L:.3f}" size="0.022" rgba="{col}" mass="{m:.3f}" contype="0" conaffinity="0"/>
          {tip_site}
          {child}
        </body>"""

    # Rail ticks every 0.5 m
    ticks = []
    for k in range(-4, 5):
        tx = k * 0.5
        ticks.append(
            f'<geom name="tick_{k+4}" type="box" pos="{tx:.2f} 0.05 -0.05" size="0.008 0.01 0.04" rgba="0.38 0.44 0.54 1" contype="0" conaffinity="0"/>'
        )
    ticks_xml = "\n    ".join(ticks)

    return f"""<mujoco model="cart_{links}pendulum">
  <compiler angle="radian" inertiafromgeom="true"/>
  <option timestep="{DT_SIM}" integrator="RK4" gravity="0 0 -9.81"/>
  <visual>
    <global offwidth="960" offheight="600"/>
    <headlight ambient="0.35 0.38 0.44" diffuse="0.72 0.74 0.78" specular="0.25 0.25 0.25"/>
    <rgba haze="0.06 0.08 0.12 1"/>
  </visual>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.07 0.09 0.14" rgb2="0.03 0.04 0.07" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.10 0.12 0.17" rgb2="0.13 0.16 0.22" width="256" height="256"/>
    <material name="floor_mat" texture="grid" texrepeat="12 12" reflectance="0.12"/>
  </asset>
  <worldbody>
    <light pos="0 -3.5 3.5" dir="0 0.7 -0.7" diffuse="0.9 0.92 0.96" specular="0.3 0.3 0.3"/>
    <light pos="2.5 -2.0 2.0" dir="-0.5 0.4 -0.6" diffuse="0.35 0.42 0.55"/>
    <camera name="side" pos="{cam_pos}" xyaxes="1 0 0 0 0 1" fovy="46"/>
    <geom name="floor" type="plane" pos="0 0 -1.85" size="10 5 0.1" material="floor_mat" contype="0" conaffinity="0"/>
    <geom name="rail" type="capsule" fromto="-2.45 0 0 2.45 0 0" size="0.018" rgba="0.45 0.52 0.62 1" contype="0" conaffinity="0"/>
    <geom name="stop_l" type="box" pos="-2.48 0 0" size="0.04 0.09 0.11" rgba="0.85 0.25 0.28 1" contype="0" conaffinity="0"/>
    <geom name="stop_r" type="box" pos="2.48 0 0" size="0.04 0.09 0.11" rgba="0.85 0.25 0.28 1" contype="0" conaffinity="0"/>
    {ticks_xml}
    <body name="cart" pos="0 0 0">
      <joint name="slider" type="slide" axis="1 0 0" damping="0.05" limited="false"/>
      <geom name="cart_box" type="box" size="0.16 0.09 0.065" rgba="0.80 0.85 0.92 1" mass="1.0" contype="0" conaffinity="0"/>
      {nest_links(0)}
    </body>
  </worldbody>
  <actuator>
    <motor name="cart_force" joint="slider" gear="{max_f:.1f}" ctrllimited="true" ctrlrange="-1 1"/>
  </actuator>
</mujoco>
"""


def build_uniform_mjcf(links: int) -> str:
    L = UNIFORM_TOTAL_LEN / links
    m = UNIFORM_TOTAL_MASS / links
    damp = UNIFORM_DAMPING_TOTAL / links

    def nest_links(i: int) -> str:
        pos = "0 0 0.07" if i == 0 else f"0 0 {L:.9f}"
        tip_site = f'<site name="tip" pos="0 0 {L:.9f}" size="0.045" rgba="0.96 0.98 1.0 1"/>' if i == links - 1 else ""
        child = nest_links(i + 1) if i + 1 < links else ""
        return f"""
        <body name="link{i+1}" pos="{pos}">
          <joint name="hinge{i+1}" type="hinge" axis="0 1 0" damping="{damp:.11f}"/>
          <site name="joint_cap_{i+1}" type="sphere" size="0.04" rgba="0.88 0.90 0.94 1"/>
          <geom name="rod_{i+1}" type="capsule" fromto="0 0 0 0 0 {L:.9f}" size="0.025" rgba="{PALETTE[i % len(PALETTE)]}" mass="{m:.9f}"/>
          {tip_site}
          {child}
        </body>"""

    ticks = "\n    ".join(
        f'<geom name="tick_{k+6}" type="box" pos="{k * 0.5:.2f} 0.05 -0.07" size="0.01 0.01 0.05" rgba="0.38 0.44 0.54 1"/>'
        for k in range(-6, 7)
    )
    cfg = PLANTS["uniform"]
    return f"""<mujoco model="uniform_cart_{links}pendulum">
  <compiler angle="radian" inertiafromgeom="true"/>
  <option timestep="{cfg['dt_sim']}" integrator="RK4" gravity="0 0 -9.81"/>
  <visual>
    <global offwidth="960" offheight="600"/>
    <headlight ambient="0.35 0.38 0.44" diffuse="0.72 0.74 0.78" specular="0.25 0.25 0.25"/>
    <rgba haze="0.06 0.08 0.12 1"/>
  </visual>
  <default>
    <geom contype="0" conaffinity="0" friction="0 0 0"/>
    <joint armature="0.0005"/>
  </default>
  <asset>
    <texture name="sky" type="skybox" builtin="gradient" rgb1="0.07 0.09 0.14" rgb2="0.03 0.04 0.07" width="256" height="256"/>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.10 0.12 0.17" rgb2="0.13 0.16 0.22" width="256" height="256"/>
    <material name="floor_mat" texture="grid" texrepeat="16 16" reflectance="0.12"/>
  </asset>
  <worldbody>
    <light pos="0 -5 6" dir="0 0.7 -0.7" diffuse="0.9 0.92 0.96" specular="0.3 0.3 0.3"/>
    <light pos="4 -3 3" dir="-0.5 0.4 -0.6" diffuse="0.35 0.42 0.55"/>
    <camera name="side" pos="0 -10.5 0.35" xyaxes="1 0 0 0 0 1" fovy="46"/>
    <geom name="floor" type="plane" pos="0 0 -3.45" size="14 6 0.1" material="floor_mat"/>
    <geom name="rail" type="capsule" fromto="-3.05 0 -0.04 3.05 0 -0.04" size="0.025" rgba="0.45 0.52 0.62 1"/>
    <geom name="stop_l" type="box" pos="-3.1 0 -0.04" size="0.05 0.1 0.13" rgba="0.85 0.25 0.28 1"/>
    <geom name="stop_r" type="box" pos="3.1 0 -0.04" size="0.05 0.1 0.13" rgba="0.85 0.25 0.28 1"/>
    {ticks}
    <body name="cart" pos="0 0 0">
      <joint name="slider" type="slide" axis="1 0 0" damping="0.02" limited="false"/>
      <geom name="cart_box" type="box" size="0.18 0.12 0.07" rgba="0.80 0.85 0.92 1" mass="1.0"/>
      {nest_links(0)}
    </body>
  </worldbody>
  <actuator>
    <motor name="cart_force" joint="slider" gear="{UNIFORM_MAX_F:.1f}" ctrllimited="true" ctrlrange="-1 1"/>
  </actuator>
</mujoco>
"""


def wrap_pi(a: float) -> float:
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class PendulumWorld:
    def __init__(self, links: int = 2, seed: int = 1, steps: int = 3000, regime: str = "nominal", pert_scale: float = 1.0, plant: str = "ladder"):
        self.links = links
        self.seed = seed
        self.steps = steps
        self.regime = regime
        self.pert_scale = pert_scale
        self.plant = plant
        cfg = PLANTS[plant]
        if plant == "uniform" and regime != "nominal":
            raise ValueError("the uniform plant supports only the nominal regime")
        self.substeps = cfg["substeps"]
        self.dt_ctrl = cfg["dt_sim"] * cfg["substeps"]
        self.track = cfg["track"]
        self.upright_tol = cfg["upright_tol"]
        self.need_streak = int(round(cfg["hold_s"] / self.dt_ctrl))
        self.full_episode = cfg["full_episode"]
        self.rng = random.Random(seed * 9973 + links * 131)

        xml = build_uniform_mjcf(links) if plant == "uniform" else build_mjcf(links)
        self.model = mujoco.MjModel.from_xml_string(xml)
        self.data = mujoco.MjData(self.model)
        self.tip_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SITE, "tip")
        self.cart_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, "cart")
        if plant == "uniform":
            self.total_len = UNIFORM_TOTAL_LEN
            sd = UNIFORM_NOISE_STD * pert_scale
            self.data.qpos[0] = 0.0
            self.data.qvel[0] = self.rng.gauss(0.0, sd)
            self.data.qpos[1] = math.pi + self.rng.gauss(0.0, sd)
            for i in range(1, links):
                self.data.qpos[1 + i] = self.rng.gauss(0.0, sd)
            for i in range(links):
                self.data.qvel[1 + i] = self.rng.gauss(0.0, sd)
        else:
            self.total_len = {2: 0.90, 3: 1.20, 4: 1.40}.get(links, 1.50)

            # Start hanging straight down (q1 = pi + small perturbation, q2.. = small perturbation)
            self.data.qpos[0] = self.rng.uniform(-0.08, 0.08) * pert_scale
            self.data.qpos[1] = math.pi + self.rng.uniform(-0.06, 0.06) * pert_scale
            for i in range(1, links):
                self.data.qpos[1 + i] = self.rng.uniform(-0.05, 0.05) * pert_scale
            for i in range(links + 1):
                self.data.qvel[i] = self.rng.uniform(-0.03, 0.03) * pert_scale
        mujoco.mj_forward(self.model, self.data)

        self.t = 0
        self.oob = False
        self.done = False
        self.score = 0.0
        self.upright_ticks = 0
        self.max_streak = 0
        self.cur_streak = 0
        self.first_upright_tick = -1
        self.shove_applied = False
        self.shove_ticks_left = 0
        self.shove_force = 0.0
        self.shove_tick = -1

    def _angles(self) -> tuple[list[float], list[float]]:
        # Absolute link angles from vertical-up (0 = straight up, pi = straight down)
        abs_q = []
        acc = 0.0
        for i in range(self.links):
            acc += float(self.data.qpos[1 + i])
            abs_q.append(wrap_pi(acc))
        rel_q = [wrap_pi(float(self.data.qpos[1 + i])) for i in range(self.links)]
        return rel_q, abs_q

    def _is_upright(self, abs_q: list[float], tip_z: float) -> bool:
        if self.plant == "uniform":
            return all(abs(a) < self.upright_tol for a in abs_q)
        return all(abs(a) < self.upright_tol for a in abs_q) and tip_z > 0.92 * self.total_len

    def obs(self) -> dict:
        x = float(self.data.qpos[0])
        vx = float(self.data.qvel[0])
        rel_q, abs_q = self._angles()
        dq = [float(self.data.qvel[1 + i]) for i in range(self.links)]
        tip_pos = self.data.site_xpos[self.tip_id]
        tip_x = float(tip_pos[0])
        tip_z = float(tip_pos[2])
        up = self._is_upright(abs_q, tip_z)
        return {
            "t": self.t,
            "links": self.links,
            "x": round(x, 5),
            "vx": round(vx, 5),
            "q": [round(v, 5) for v in rel_q],
            "abs_q": [round(v, 5) for v in abs_q],
            "dq": [round(v, 5) for v in dq],
            "tip_x": round(tip_x, 5),
            "tip_z": round(tip_z, 5),
            "upright": up,
            "upright_ticks": self.upright_ticks,
            "oob": self.oob,
            "done": self.done,
        }

    def step(self, u: float) -> dict:
        if self.done:
            return self.obs()
        u = max(-1.0, min(1.0, float(u)))
        if self.plant == "uniform":
            u = float(np.float32(u))
        self.data.ctrl[0] = u

        # Optional mid-balance horizontal impulse shove once cleanly upright for 0.6s
        if self.regime == "shove" and not self.shove_applied and self.cur_streak >= 300:
            self.shove_applied = True
            self.shove_ticks_left = 18  # 36 ms impulse
            sign = 1.0 if (self.seed % 2 == 0) else -1.0
            self.shove_force = sign * (12.0 if self.links == 2 else 9.0)
            self.shove_tick = self.t

        self.data.xfrc_applied[:] = 0.0
        if self.shove_ticks_left > 0:
            self.data.xfrc_applied[self.cart_id, 0] = self.shove_force
            self.shove_ticks_left -= 1

        for _ in range(self.substeps):
            mujoco.mj_step(self.model, self.data)
        self.t += 1

        x = float(self.data.qpos[0])
        rel_q, abs_q = self._angles()
        tip_z = float(self.data.site_xpos[self.tip_id][2])
        up = self._is_upright(abs_q, tip_z)

        # Smooth height + upright bonus - gentle cart excursion & effort penalty
        height_frac = max(0.0, (tip_z / self.total_len + 1.0) * 0.5)  # 0 at bottom, 1 at top
        align = sum(math.cos(a) for a in abs_q) / self.links          # -1..1
        tick_r = 0.25 * height_frac + 0.25 * max(0.0, align) - 0.02 * (x / self.track) ** 2 - 0.005 * (u * u)
        if up:
            self.upright_ticks += 1
            self.cur_streak += 1
            if self.cur_streak > self.max_streak:
                self.max_streak = self.cur_streak
            if self.first_upright_tick < 0:
                self.first_upright_tick = self.t
            tick_r += 1.0
        else:
            self.cur_streak = 0

        self.score += tick_r

        if abs(x) > self.track:
            self.oob = True
            self.done = True
            self.score -= 200.0
        elif self.t >= self.steps:
            self.done = True
        return self.obs()

    def summary(self) -> dict:
        solved = (not self.oob) and (self.max_streak >= self.need_streak)
        if self.full_episode:
            solved = solved and self.t >= self.steps
        return {
            "links": self.links,
            "seed": self.seed,
            "regime": self.regime,
            "plant": self.plant,
            "ticks": self.t,
            "oob": self.oob,
            "solved": solved,
            "upright_ticks": self.upright_ticks,
            "upright_s": round(self.upright_ticks * self.dt_ctrl, 3),
            "max_streak_ticks": self.max_streak,
            "max_streak_s": round(self.max_streak * self.dt_ctrl, 3),
            "first_upright_s": round(self.first_upright_tick * self.dt_ctrl, 3) if self.first_upright_tick >= 0 else -1.0,
            "shove_tick": self.shove_tick,
            "score": round(self.score, 2),
        }


def parse_u(line: str) -> float:
    try:
        obj = json.loads(line)
    except Exception:
        return 0.0
    if isinstance(obj, dict):
        if "acts" in obj and isinstance(obj["acts"], list) and obj["acts"]:
            a0 = obj["acts"][0]
            if isinstance(a0, dict) and "u" in a0:
                return float(a0["u"])
        if "u" in obj:
            return float(obj["u"])
        if "payload" in obj and isinstance(obj["payload"], dict) and "u" in obj["payload"]:
            return float(obj["payload"]["u"])
    return 0.0


def project_to_image(model, data, cam_name: str, w: int, h: int, pt3d: np.ndarray) -> tuple[int, int] | None:
    cam_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_CAMERA, cam_name)
    cam_pos = data.cam_xpos[cam_id]
    cam_mat = data.cam_xmat[cam_id].reshape(3, 3)
    fovy = math.radians(model.cam_fovy[cam_id])
    rel = pt3d - cam_pos
    cam_coords = cam_mat.T @ rel  # MuJoCo camera looks along -Z, +X right, +Y up
    if cam_coords[2] >= -1e-4:
        return None
    f = 0.5 * h / math.tan(0.5 * fovy)
    px = int(round(w * 0.5 + f * (cam_coords[0] / -cam_coords[2])))
    py = int(round(h * 0.5 - f * (cam_coords[1] / -cam_coords[2])))
    return (px, py)


def annotate_frame(rgb: np.ndarray, trail_px: list[tuple[int, int]], obs: dict, w_obj: PendulumWorld, lat_us: float) -> "Image.Image":
    from PIL import Image, ImageDraw, ImageFont

    img = Image.fromarray(rgb).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Glowing tip trajectory trail
    n = len(trail_px)
    for i in range(1, n):
        alpha = int(20 + 215 * (i / n) ** 1.6)
        if w_obj.links == 2:
            r, g, b = 120, 230, 255
        elif w_obj.links == 3:
            r, g, b = 255, 110, 120
        elif w_obj.links == 4:
            r, g, b = 195, 130, 255
        elif w_obj.links == 5:
            r, g, b = 70, 250, 180
        elif w_obj.links == 6:
            r, g, b = 252, 235, 95
        elif w_obj.links == 7:
            r, g, b = 252, 110, 225
        elif w_obj.links == 8:
            r, g, b = 95, 245, 255
        elif w_obj.links == 9:
            r, g, b = 255, 148, 82
        else:
            r, g, b = 240, 248, 255
        width = 2 if i < n * 0.7 else 3
        draw.line([trail_px[i - 1], trail_px[i]], fill=(r, g, b, alpha), width=width)

    img = Image.alpha_composite(img, overlay).convert("RGB")
    d = ImageDraw.Draw(img)

    # Top bar HUD
    W, H = img.size
    d.rectangle([12, 10, W - 12, 54], fill=(14, 18, 28))
    d.rectangle([12, 10, W - 12, 54], outline=(48, 62, 88), width=1)
    hz = int(round(1.0 / w_obj.dt_ctrl))
    if w_obj.plant == "uniform":
        title = f"embody Tier-4 C  |  {w_obj.links}-Link Uniform 3 m Chain, ±80 N ({hz} Hz MuJoCo)"
    else:
        title = f"embody Tier-4 C  |  {w_obj.links}-Link Inverted Pendulum Swing-Up ({hz} Hz MuJoCo)"
    t_s = obs["t"] * w_obj.dt_ctrl
    status = "BALANCED" if obs["upright"] else "SWINGING UP"
    st_col = (74, 232, 154) if obs["upright"] else (248, 184, 72)
    if w_obj.shove_tick >= 0 and 0 <= obs["t"] - w_obj.shove_tick < 90:
        status = "SHOVE RECOVERY!"
        st_col = (255, 92, 98)

    try:
        font_b = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf", 14)
        font_s = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf", 12)
    except Exception:
        font_b = ImageFont.load_default()
        font_s = font_b

    d.text((24, 16), title, fill=(232, 238, 248), font=font_b)
    stats = f"t = {t_s:4.2f}s   upright = {obs['upright_ticks']*w_obj.dt_ctrl:4.2f}s   tip_z = {obs['tip_z']:+5.2f}m   ctrl = {lat_us:4.1f} us/tick"
    d.text((24, 34), stats, fill=(160, 174, 198), font=font_s)
    d.text((W - 155, 22), status, fill=st_col, font=font_b)
    return img


def run_eval(cmd: str, links: int, seed: int, steps: int, regime: str, log_path: str | None = None, gif_path: str | None = None, pert_scale: float = 1.0, plant: str = "ladder") -> dict:
    w = PendulumWorld(links=links, seed=seed, steps=steps, regime=regime, pert_scale=pert_scale, plant=plant)
    frame_every = max(1, int(round(0.03 / w.dt_ctrl)))
    trail_len = max(8, int(round(0.28 / w.dt_ctrl)))
    proc = subprocess.Popen(
        cmd, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
    )
    renderer = None
    frames = []
    trail_px: list[tuple[int, int]] = []
    gif_w, gif_h = 720, 450
    if gif_path:
        renderer = mujoco.Renderer(w.model, height=gif_h, width=gif_w)

    lat_us: list[float] = []
    trace: list[dict] = []
    o = w.obs()
    try:
        for i in range(steps):
            if o["done"]:
                break
            if renderer is not None:
                pt = project_to_image(w.model, w.data, "side", gif_w, gif_h, w.data.site_xpos[w.tip_id])
                if pt is not None:
                    trail_px.append(pt)
                    if len(trail_px) > trail_len:
                        trail_px = trail_px[-trail_len:]
                if i % frame_every == 0:
                    renderer.update_scene(w.data, camera="side")
                    rgb = renderer.render().copy()
                    cur_lat = statistics.median(lat_us[-50:]) if lat_us else 10.0
                    frames.append(annotate_frame(rgb, list(trail_px), o, w, cur_lat))

            t0 = time.perf_counter()
            assert proc.stdin and proc.stdout
            proc.stdin.write(json.dumps(o, separators=(",", ":")) + "\n")
            proc.stdin.flush()
            rlist, _, _ = select.select([proc.stdout], [], [], 2.0)
            if not rlist:
                w.oob = True
                w.done = True
                break
            line = proc.stdout.readline()
            dt_us = (time.perf_counter() - t0) * 1e6
            if i > 0:
                lat_us.append(dt_us)
            if not line:
                w.oob = True
                w.done = True
                break
            u = parse_u(line)
            o = w.step(u)
            if log_path and (i % 5 == 0 or o["done"]):
                rec = dict(o)
                rec["u"] = round(u, 4)
                trace.append(rec)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=1.0)
        except Exception:
            proc.kill()
        if renderer is not None:
            renderer.close()

    if gif_path and frames:
        Path(gif_path).parent.mkdir(parents=True, exist_ok=True)
        frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=int(round(frame_every * w.dt_ctrl * 1000)), loop=0)

    summ = w.summary()
    summ["ctrl_p50_us"] = round(statistics.median(lat_us), 2) if lat_us else 0.0
    if log_path:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        Path(log_path).write_text(json.dumps({"summary": summ, "trace": trace}, separators=(",", ":")))
    return summ


def run_stdio_world(links: int, seed: int, steps: int, regime: str, trace_out: str | None = None, plant: str = "ladder") -> int:
    w = PendulumWorld(links=links, seed=seed, steps=steps, regime=regime, plant=plant)
    o = w.obs()
    trace: list[dict] = []
    for i in range(steps):
        sys.stdout.write(json.dumps(o, separators=(",", ":")) + "\n")
        sys.stdout.flush()
        if o["done"]:
            break
        line = sys.stdin.readline()
        if not line:
            break
        u = parse_u(line)
        o = w.step(u)
        if trace_out and (i % 5 == 0 or o["done"]):
            rec = dict(o)
            rec["u"] = round(u, 4)
            trace.append(rec)
    summ = w.summary()
    if trace_out:
        Path(trace_out).parent.mkdir(parents=True, exist_ok=True)
        Path(trace_out).write_text(json.dumps({"summary": summ, "trace": trace}, separators=(",", ":")))
    sys.stderr.write(json.dumps(summ) + "\n")
    sys.stderr.flush()
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--links", type=int, choices=range(2, 21), default=2)
    p.add_argument("--plant", choices=sorted(PLANTS), default="ladder")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--regime", choices=["nominal", "shove"], default="nominal")
    p.add_argument("--pert-scale", type=float, default=1.0)
    p.add_argument("--cmd", default="")
    p.add_argument("--log", default="")
    p.add_argument("--trace-out", default="")
    p.add_argument("--gif", default="")
    a = p.parse_args()
    if a.cmd:
        print(json.dumps(run_eval(a.cmd, a.links, a.seed, a.steps, a.regime, a.log or None, a.gif or None, pert_scale=a.pert_scale, plant=a.plant), indent=2))
        return 0
    return run_stdio_world(a.links, a.seed, a.steps, a.regime, a.trace_out or None, plant=a.plant)


if __name__ == "__main__":
    raise SystemExit(main())
