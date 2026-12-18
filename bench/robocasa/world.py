#!/usr/bin/env python3
"""Live real-time RoboCasa365 + Unitree G1 (SonicG1 43-DOF) MuJoCo world server for embody.

Runs the official 29-DOF free-floating Unitree G1 humanoid + dual 7-DOF Dex3 hands
(43 motors total, true 6-DOF floating pelvis, zero gravity-comp cheats, zero elastic
band during live episodes) inside photorealistic RoboCasa365 kitchens.

Exposes:
  - /run/robot/robot.sock   : JSONL telemetry out (50 Hz) / MotorCmd JSONL in
  - /run/robot/observe.sock : read-only JSONL telemetry stream
  - /run/robot/retina.bin   : tear-free 960x240 RGB24 SHM framebuffer (RETA v1 + bit-63 busy bit)
                              Left   320x240 = robot0_head_camera (egocentric POV)
                              Middle 320x240 = 3rd-person wall-avoiding spring-arm overview
                              Right  320x240 = top-down bird's-eye kitchen map
  - /run/robot/spec.json    : static hardware joint map, limits, factory gains, camera & task spec
"""
from __future__ import annotations

import argparse
import json
import math
import mmap
import os
import select
import socket
import struct
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

import mujoco
import numpy as np
from scipy.spatial.transform import Rotation

import robosuite
import robosuite.macros as macros
from robosuite.controllers.composite.composite_controller import (
    CompositeController,
    register_composite_controller,
)
from robosuite.scripts.collect_sonic_g1_demos import match_base_sim_physics
from robosuite.utils.sonic.bridge import (
    MOTOR_KD,
    MOTOR_KP,
    NUM_BODY_MOTORS,
    NUM_HAND_MOTORS,
    _BODY_JOINT_KEYWORDS,
)

import robocasa  # noqa: F401  registers all RoboCasa kitchen environments

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

N_MOTORS = NUM_BODY_MOTORS + 2 * NUM_HAND_MOTORS  # 29 body + 7 left hand + 7 right hand = 43
SIM_HZ = 250
CTRL_HZ = 50
DT = 1.0 / CTRL_HZ

RETINA_MAGIC = 0x41544552  # "RETA"
RETINA_HDR_FMT = "<IIQIIIIQ24s"
RETINA_HDR_SIZE = struct.calcsize(RETINA_HDR_FMT)
BUSY_BIT = 1 << 63

DEFAULT_TASKS = [
    "OpenDrawer",
    "CloseDrawer",
    "TurnOnSinkFaucet",
    "StartCoffeeMachine",
    "OpenMicrowave",
    "TurnOnMicrowave",
    "OpenCabinet",
    "PickPlaceCounterToSink",
]

# Startup settle-only pelvis hold (released the moment reset() completes!)
SETTLE_KP_POS, SETTLE_KD_POS, SETTLE_KP_ANG, SETTLE_KD_ANG = 10000.0, 1000.0, 1000.0, 10.0

G1_PD_CFG = {
    "type": "G1_PD",
    "body_parts": {
        "right": {
            "type": "JOINT_POSITION_VELOCITY",
            "interpolation": None,
            "gripper": {"type": "JOINT_POSITION_VELOCITY"},
        },
        "left": {
            "type": "JOINT_POSITION_VELOCITY",
            "interpolation": None,
            "gripper": {"type": "JOINT_POSITION_VELOCITY"},
        },
        "torso": {"type": "JOINT_POSITION_VELOCITY", "interpolation": None},
        "legs": {"type": "JOINT_POSITION_VELOCITY", "interpolation": None},
    },
}


# ---------------------------------------------------------------------------
# Standalone Unitree G1 43-DOF PD+FF Composite Controller (zero gear_sonic dep)
# ---------------------------------------------------------------------------

def build_g1_motor_map(sim) -> dict:
    model = sim.model._model
    actuator_joints = model.actuator_trnid[:, 0]
    actuator_joint_names = [
        mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_JOINT, int(j)) for j in actuator_joints
    ]
    body_names = [
        mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, b) for b in range(model.nbody)
    ]

    def actuators_named(*keywords):
        return [
            a for a, name in enumerate(actuator_joint_names)
            if name and any(k in name for k in keywords)
        ]

    body = actuators_named(*_BODY_JOINT_KEYWORDS)
    left_hand = sorted(actuators_named("left_hand"), key=lambda a: int(actuator_joints[a]))
    right_hand = sorted(actuators_named("right_hand"), key=lambda a: int(actuator_joints[a]))
    if (len(body), len(left_hand), len(right_hand)) != (NUM_BODY_MOTORS, NUM_HAND_MOTORS, NUM_HAND_MOTORS):
        raise RuntimeError(
            f"Unexpected SonicG1 motor counts: body={len(body)} lhand={len(left_hand)} rhand={len(right_hand)}"
        )

    actuator_ids = np.array(body + left_hand + right_hand, dtype=int)
    joint_ids = actuator_joints[actuator_ids].astype(int)
    joint_names = [actuator_joint_names[a] for a in actuator_ids]
    qpos_adr = model.jnt_qposadr[joint_ids].astype(int)
    qvel_adr = model.jnt_dofadr[joint_ids].astype(int)
    q_min = model.jnt_range[joint_ids, 0].astype(float)
    q_max = model.jnt_range[joint_ids, 1].astype(float)

    # Read effort limits directly from MuJoCo actuator ctrlrange / jnt actuatorfrcrange
    ctrl_lo = model.actuator_ctrlrange[actuator_ids, 0].astype(float)
    ctrl_hi = model.actuator_ctrlrange[actuator_ids, 1].astype(float)
    effort_limit = np.maximum(np.abs(ctrl_lo), np.abs(ctrl_hi))
    # Fallback for any unlimited finger actuator
    effort_limit = np.where(effort_limit > 0.0, effort_limit, 5.0)

    base_joint = next(
        j for j in range(model.njnt)
        if model.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE
        and "pelvis" in (body_names[int(model.jnt_bodyid[j])] or "")
    )
    pelvis_body_id = int(model.jnt_bodyid[base_joint])
    base_qpos_adr = int(model.jnt_qposadr[base_joint])
    base_qvel_adr = int(model.jnt_dofadr[base_joint])
    torso_body_id = next(b for b, n in enumerate(body_names) if n and "torso_link" in n)

    def find_body(substrs):
        for s in substrs:
            for b, n in enumerate(body_names):
                if n and s in n:
                    return b
        raise RuntimeError(f"Missing SonicG1 telemetry body: expected one of {substrs}")

    # Dex3's grip site is on the gripper end effector, 5 cm past the wrist.
    # The palm name is a mesh; looking it up as a body silently gave the pelvis.
    l_hand_body = model.body("gripper0_left_eef").id
    r_hand_body = model.body("gripper0_right_eef").id
    l_foot_body = find_body(["l_leg_ankle_roll", "left_ankle_roll"])
    r_foot_body = find_body(["r_leg_ankle_roll", "right_ankle_roll"])

    l_foot_geoms = {
        g for g in range(model.ngeom) if int(model.geom_bodyid[g]) == l_foot_body
    }
    r_foot_geoms = {
        g for g in range(model.ngeom) if int(model.geom_bodyid[g]) == r_foot_body
    }

    return {
        "actuator_ids": actuator_ids,
        "joint_ids": joint_ids,
        "joint_names": joint_names,
        "qpos_adr": qpos_adr,
        "qvel_adr": qvel_adr,
        "q_min": q_min,
        "q_max": q_max,
        "effort_limit": effort_limit,
        "pelvis_body_id": pelvis_body_id,
        "base_qpos_adr": base_qpos_adr,
        "base_qvel_adr": base_qvel_adr,
        "torso_body_id": torso_body_id,
        "l_hand_body": l_hand_body,
        "r_hand_body": r_hand_body,
        "l_foot_body": l_foot_body,
        "r_foot_body": r_foot_body,
        "l_foot_geoms": l_foot_geoms,
        "r_foot_geoms": r_foot_geoms,
    }


@register_composite_controller
class G1DirectPDController(CompositeController):
    """Direct 43-DOF Unitree G1 PD+FF controller matching real unitree_sdk2 MotorCmd physics.

    Applies tau = clip(kp * (q_des - q) + kd * (dq_des - dq) + tau_ff, -max_tau, max_tau)
    at every 200 Hz MuJoCo substep with zero magic gravity compensation.
    """

    name = "G1_PD"

    def __init__(self, sim, robot_model, grippers):
        super().__init__(sim, robot_model, grippers)
        self.mmap = build_g1_motor_map(sim)
        self.part_motors: dict[str, np.ndarray] = {}
        self.q_des = np.zeros(N_MOTORS, dtype=float)
        self.dq_des = np.zeros(N_MOTORS, dtype=float)
        self.kp = np.array(MOTOR_KP, dtype=float)
        self.kd = np.array(MOTOR_KD, dtype=float)
        self.tau_ff = np.zeros(N_MOTORS, dtype=float)
        self.active = False  # False during env.reset() zero-action settle
        self.settling = True  # Hold pelvis ONLY during RoboCasa's reset settle!
        self._settle_anchor = None

    def _init_controllers(self):
        super()._init_controllers()
        motor_of_joint = {int(j): m for m, j in enumerate(self.mmap["joint_ids"])}
        for part, pc in self.part_controllers.items():
            motors = np.array([motor_of_joint[int(j)] for j in pc.joint_index], dtype=int)
            self.part_motors[part] = motors
            effort = self.mmap["effort_limit"][motors]
            pc.torque_limits = np.array([-effort, effort])
            pc.use_torque_compensation = False

    @property
    def action_limits(self):
        return self.mmap["q_min"].copy(), self.mmap["q_max"].copy()

    def set_goal(self, all_action):
        arr = np.asarray(all_action, dtype=float)
        if not arr.any():
            # Zero vector during RoboCasa reset settling -> keep torques off
            return
        self.q_des = arr.copy()
        self.active = True

    def set_motor_cmd(
        self,
        q: np.ndarray | None = None,
        dq: np.ndarray | None = None,
        kp: np.ndarray | None = None,
        kd: np.ndarray | None = None,
        tau: np.ndarray | None = None,
    ) -> None:
        if q is not None:
            q_arr = np.nan_to_num(np.asarray(q, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
            q_lo = np.where(self.mmap["q_min"] < self.mmap["q_max"], self.mmap["q_min"] - 0.25, -math.pi)
            q_hi = np.where(self.mmap["q_min"] < self.mmap["q_max"], self.mmap["q_max"] + 0.25, math.pi)
            self.q_des = np.clip(q_arr, q_lo, q_hi)
        if dq is not None:
            self.dq_des = np.clip(np.nan_to_num(np.asarray(dq, dtype=float), nan=0.0), -20.0, 20.0)
        if kp is not None:
            kp_cap = np.full(N_MOTORS, 250.0, dtype=float)
            kp_cap[NUM_BODY_MOTORS:] = 25.0  # low-inertia Dex3 finger joints stable at 250 Hz
            self.kp = np.clip(np.nan_to_num(np.asarray(kp, dtype=float), nan=0.0), 0.0, kp_cap)
        if kd is not None:
            kd_cap = np.full(N_MOTORS, 40.0, dtype=float)
            kd_cap[NUM_BODY_MOTORS:] = 5.0
            self.kd = np.clip(np.nan_to_num(np.asarray(kd, dtype=float), nan=0.0), 0.0, kd_cap)
        if tau is not None:
            lim = self.mmap["effort_limit"]
            self.tau_ff = np.clip(np.nan_to_num(np.asarray(tau, dtype=float), nan=0.0), -lim, lim)
        self.active = True

    def release_settle_band(self) -> None:
        self.settling = False
        self.sim.data._data.xfrc_applied[self.mmap["pelvis_body_id"]] = 0.0

    def update_state(self):
        pass

    def _apply_settle_band(self):
        model, data = self.sim.model._model, self.sim.data._data
        pelvis = self.mmap["pelvis_body_id"]
        if not self.settling:
            data.xfrc_applied[pelvis] = 0.0
            return
        quat = data.xquat[pelvis]
        rot = Rotation.from_quat([quat[1], quat[2], quat[3], quat[0]])
        if self._settle_anchor is None:
            self._settle_anchor = (np.array(data.xpos[pelvis]), rot)
        apos, arot = self._settle_anchor
        vel = np.zeros(6)
        mujoco.mj_objectVelocity(model, data, mujoco.mjtObj.mjOBJ_BODY, pelvis, vel, 0)
        force = SETTLE_KP_POS * (apos - data.xpos[pelvis]) - SETTLE_KD_POS * vel[3:6]
        torque = -SETTLE_KP_ANG * (rot * arot.inv()).as_rotvec() - SETTLE_KD_ANG * vel[0:3]
        data.xfrc_applied[pelvis] = np.concatenate([force, torque])

    def run_controller(self, enabled_parts):
        self._apply_settle_band()
        if not self.active:
            self.sim.data.ctrl[self.mmap["actuator_ids"]] = 0.0
            return {}
        torques = {}
        for part, pc in self.part_controllers.items():
            if enabled_parts.get(part, False):
                m = self.part_motors[part]
                pc.set_pd_command(
                    self.q_des[m],
                    qvel=self.dq_des[m],
                    kp=self.kp[m],
                    kd=self.kd[m],
                    tau_feedforward=self.tau_ff[m],
                )
                torques[part] = pc.run_controller()
        return torques


# ---------------------------------------------------------------------------
# Tear-free RETA v1 SHM Retina Writer (640x240 dual-panel RGB24)
# ---------------------------------------------------------------------------

class DualRetinaWriter:
    def __init__(self, path: str, width: int = 640, height: int = 240):
        self.path = path
        self.w = width
        self.h = height
        self.seq = 0
        self.t0 = time.monotonic()
        total = RETINA_HDR_SIZE + width * height * 3
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o644)
        os.fchmod(fd, 0o644)
        os.ftruncate(fd, total)
        self._mm = mmap.mmap(fd, total, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE)
        os.close(fd)
        self._mm[:RETINA_HDR_SIZE] = struct.pack(
            RETINA_HDR_FMT, RETINA_MAGIC, 1, 0, self.w, self.h, 3, 0, 0, b"\x00" * 24
        )

    def publish(self, rgb: np.ndarray) -> int:
        raw = np.ascontiguousarray(rgb, dtype=np.uint8).tobytes()
        nxt = self.seq + 1
        t_ms = int((time.monotonic() - self.t0) * 1000.0)
        struct.pack_into("<Q", self._mm, 8, nxt | BUSY_BIT)
        self._mm[RETINA_HDR_SIZE : RETINA_HDR_SIZE + len(raw)] = raw
        struct.pack_into("<Q", self._mm, 32, t_ms)
        struct.pack_into("<Q", self._mm, 8, nxt)
        self.seq = nxt
        return nxt

    def close(self) -> None:
        try:
            self._mm.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Socket Server Helper (non-blocking JSONL broadcast + command receiver)
# ---------------------------------------------------------------------------

class JsonlUnixServer:
    def __init__(self, path: str, writable: bool = True):
        self.path = path
        self.writable = writable
        if os.path.exists(path):
            os.unlink(path)
        self._srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._srv.bind(path)
        os.chmod(path, 0o666)
        self._srv.listen(16)
        self._srv.setblocking(False)
        self._clients: list[socket.socket] = []
        self._bufs: dict[socket.socket, bytes] = {}

    def poll_commands(self) -> list[dict]:
        # Accept any new clients
        while True:
            try:
                c, _ = self._srv.accept()
                c.setblocking(False)
                self._clients.append(c)
                self._bufs[c] = b""
            except BlockingIOError:
                break
        if not self.writable or not self._clients:
            return []
        cmds: list[dict] = []
        rlist, _, _ = select.select(self._clients, [], [], 0.0)
        dead: list[socket.socket] = []
        for c in rlist:
            try:
                chunk = c.recv(65536)
            except BlockingIOError:
                continue
            except OSError:
                dead.append(c)
                continue
            if not chunk:
                dead.append(c)
                continue
            buf = self._bufs.get(c, b"") + chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line.decode("utf-8"))
                    if isinstance(obj, dict):
                        cmds.append(obj)
                except Exception:
                    pass
            self._bufs[c] = buf
        for c in dead:
            self._drop(c)
        return cmds

    def broadcast(self, payload: bytes) -> None:
        if not self._clients:
            return
        dead: list[socket.socket] = []
        for c in list(self._clients):
            try:
                c.sendall(payload)
            except BlockingIOError:
                pass  # slow reader drops frame instead of stalling physics
            except OSError:
                dead.append(c)
        for c in dead:
            self._drop(c)

    def _drop(self, c: socket.socket) -> None:
        if c in self._clients:
            self._clients.remove(c)
        self._bufs.pop(c, None)
        try:
            c.close()
        except Exception:
            pass

    def close(self) -> None:
        for c in list(self._clients):
            self._drop(c)
        try:
            self._srv.close()
        except Exception:
            pass
        try:
            if os.path.exists(self.path):
                os.unlink(self.path)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# RoboCasa G1 Live World
# ---------------------------------------------------------------------------

def _upright_from_quat(q_wxyz: np.ndarray) -> float:
    w, x, y, z = float(q_wxyz[0]), float(q_wxyz[1]), float(q_wxyz[2]), float(q_wxyz[3])
    # World-Z component of body-Z axis = 1 - 2*(x^2 + y^2)
    return 1.0 - 2.0 * (x * x + y * y)


def _foot_normal_forces(sim, mmap_info: dict) -> tuple[float, float]:
    model, data = sim.model._model, sim.data._data
    l_geoms = mmap_info["l_foot_geoms"]
    r_geoms = mmap_info["r_foot_geoms"]
    l_fn, r_fn = 0.0, 0.0
    wrench = np.zeros(6)
    for i in range(int(data.ncon)):
        con = data.contact[i]
        g1, g2 = int(con.geom1), int(con.geom2)
        is_l = (g1 in l_geoms) or (g2 in l_geoms)
        is_r = (g1 in r_geoms) or (g2 in r_geoms)
        if not (is_l or is_r):
            continue
        mujoco.mj_contactForce(model, data, i, wrench)
        fn = max(0.0, float(wrench[0]))
        if is_l:
            l_fn += fn
        if is_r:
            r_fn += fn
    return round(l_fn, 1), round(r_fn, 1)


class RoboCasaG1World:
    def __init__(
        self,
        tasks: list[str],
        seed: int,
        layout_id: int,
        style_id: int,
        duration_s: float,
        retina_path: str,
        retina_state_path: str,
        spec_path: str,
        render_every: int = 5,
        rt_scale: float = 1.0,
    ):
        self.tasks = list(tasks)
        self.seed = int(seed)
        self.layout_id = int(layout_id)
        self.style_id = int(style_id)
        self.duration_s = float(duration_s)
        self.retina_state_path = retina_state_path
        self.spec_path = spec_path
        self.render_every = max(1, int(render_every))
        self.rt_scale = float(rt_scale)

        self.panel_w = 320
        self.panel_h = 240
        self.n_panels = 3
        self.retina = DualRetinaWriter(retina_path, width=self.panel_w * self.n_panels, height=self.panel_h)

        self.task_idx = 0
        self.tasks_done: dict[str, float] = {}  # task_name -> first solve wall_t
        self.solve_count = 0
        self.ep = 0
        self.ep_ticks = 0
        self.total_ticks = 0
        self.total_cmds = 0
        self.fall_count = 0
        self._was_fallen = True
        self._success_hold_ticks = 0
        self.max_upright_s = 0.0
        self.max_pelvis_z = 0.0
        self._upright_streak_ticks = 0
        self.invalid_ticks = 0
        self.rollback_ticks = 0
        self.vel_clamp_ticks = 0
        self._recovery_cooldown = 0
        self._cmd_seq = 0
        self.t0 = time.monotonic()

        macros.SIMULATION_TIMESTEP = 1.0 / SIM_HZ
        self.env = None
        self.ctrl: G1DirectPDController | None = None
        self.mmap: dict = {}
        self.q_init = np.zeros(N_MOTORS, dtype=float)
        self.lang = ""
        self.head_cam = "robot0_head_camera"
        self.view_cam = "world_track"
        self.bird_cam = "world_birdeye"
        self._renderer: mujoco.Renderer | None = None
        self._vopt = mujoco.MjvOption()
        self._vopt.geomgroup[0] = 0  # hide collision hulls, show photorealistic visual meshes
        self._track_cam = mujoco.MjvCamera()
        self._track_cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self._bird_cam = mujoco.MjvCamera()
        self._bird_cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self._spawn_fwd = np.array([1.0, 0.0, 0.0], dtype=float)
        self._spawn_az = 25.0
        self._cam_az = 25.0
        self._cam_dist = 1.85
        self._robot_body_ids: set[int] = set()
        self._spatial_cache: dict = {"clearance_8": [3.0] * 8, "min_m": 3.0, "open_dir": [1.0, 0.0]}
        self._zero_act = np.zeros(N_MOTORS, dtype=float)

        self._load_task(0)

    def _pick_cameras(self) -> tuple[str, str]:
        m = self.env.sim.model._model
        cams = [mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_CAMERA, i) for i in range(m.ncam)]
        head = "robot0_head_camera" if "robot0_head_camera" in cams else cams[0]
        view = head
        for cand in ("robot0_agentview_right", "robot0_frontview", "robot0_agentview_left", "frontview", "agentview"):
            if cand in cams:
                view = cand
                break
        return head, view

    def _load_task(self, idx: int) -> None:
        if self._renderer is not None:
            try:
                self._renderer.close()
            except Exception:
                pass
            self._renderer = None
        if self.env is not None:
            try:
                self.env.close()
            except Exception:
                pass
            self.env = None

        self.task_idx = idx % len(self.tasks)
        task_name = self.tasks[self.task_idx]
        objaverse_dir = Path(robocasa.__path__[0]) / "models" / "assets" / "objects" / "objaverse"
        obj_regs = ("objaverse", "lightwheel") if objaverse_dir.exists() and any(objaverse_dir.iterdir()) else ("lightwheel",)
        last_err = None
        for attempt in range(12):
            seed_try = self.seed + self.task_idx * 100 + attempt
            layout_try = self.layout_id if attempt < 4 else ((self.layout_id + attempt) % 10 + 1)
            style_try = self.style_id if attempt < 4 else ((self.style_id + attempt) % 10 + 1)
            env = None
            try:
                env = robosuite.make(
                    task_name,
                    robots=["SonicG1"],
                    controller_configs=G1_PD_CFG,
                    has_renderer=False,
                    has_offscreen_renderer=True,
                    use_camera_obs=False,
                    ignore_done=True,
                    control_freq=CTRL_HZ,
                    layout_ids=layout_try,
                    style_ids=style_try,
                    seed=seed_try,
                    generative_textures=None,
                    obj_registries=obj_regs,
                )
                env.reset()
                match_base_sim_physics(env.sim.model._model)
                # Use MuJoCo CG solver (faster + immune to sparse Newton FactorizeHessian faults on wedged floor/cabinet contacts)
                env.sim.model._model.opt.solver = int(mujoco.mjtSolver.mjSOL_CG)
                self.env = env
                break
            except Exception as exc:
                last_err = exc
                if env is not None:
                    try:
                        env.close()
                    except Exception:
                        pass
        if self.env is None:
            raise RuntimeError(f"Failed to initialize RoboCasa task {task_name}: {last_err}") from last_err

        self._after_reset()
        self._write_spec()

    def _after_reset(self) -> None:
        self.ep += 1
        self.ep_ticks = 0
        self._was_fallen = True
        self._success_hold_ticks = 0
        self._upright_streak_ticks = 0
        self.ctrl = self.env.robots[0].composite_controller
        self.mmap = self.ctrl.mmap
        self.head_cam, _ = self._pick_cameras()
        self.view_cam = "world_track"

        model, data = self.env.sim.model._model, self.env.sim.data._data
        self.q_init = np.array(data.qpos[self.mmap["qpos_adr"]], dtype=float)
        self.ctrl.release_settle_band()

        # Place Unitree G1 lying flat (supine) on the open kitchen floor with ALL 43 motors OFF.
        bq = self.mmap["base_qpos_adr"]
        p0 = data.qpos[bq : bq + 3].copy()
        q0 = data.qpos[bq + 3 : bq + 7].copy()  # wxyz
        r_spawn = Rotation.from_quat([q0[1], q0[2], q0[3], q0[0]])
        self._spawn_fwd = r_spawn.apply(np.array([1.0, 0.0, 0.0]))
        self._spawn_az = math.degrees(math.atan2(self._spawn_fwd[1], self._spawn_fwd[0])) + 25.0
        self._cam_az = self._spawn_az
        self._cam_dist = 1.85
        self._robot_body_ids = {
            i for i in range(model.nbody)
            if (mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, i) or "").startswith("robot0_")
        }
        back_world = r_spawn.apply(np.array([-0.45, 0.0, 0.0]))
        r_supine = r_spawn * Rotation.from_euler("y", -math.pi / 2.0)
        qs = r_supine.as_quat()
        data.qpos[bq : bq + 3] = np.array([p0[0] + back_world[0], p0[1] + back_world[1], 0.18])
        data.qpos[bq + 3 : bq + 7] = np.array([qs[3], qs[0], qs[1], qs[2]])
        data.qpos[self.mmap["qpos_adr"]] = 0.0
        data.qvel[:] = 0.0
        mujoco.mj_forward(model, data)

        # Motors completely OFF (kp=0, kd=0, tau=0) — settle naturally onto the kitchen floor
        self.ctrl.set_motor_cmd(
            q=np.zeros(N_MOTORS, dtype=float),
            dq=np.zeros(N_MOTORS, dtype=float),
            kp=np.zeros(N_MOTORS, dtype=float),
            kd=np.zeros(N_MOTORS, dtype=float),
            tau=np.zeros(N_MOTORS, dtype=float),
        )
        for _ in range(50):
            self.env.step(self._zero_act)
        self._floor_spawn_qpos = data.qpos.copy()

        self._renderer = mujoco.Renderer(model, height=self.panel_h, width=self.panel_w)
        ep_meta = self.env.get_ep_meta() if hasattr(self.env, "get_ep_meta") else {}
        self.lang = str(ep_meta.get("lang", self.tasks[self.task_idx]))
        self._render_retina()

    def _write_spec(self) -> None:
        part_by_motor: dict[int, str] = {}
        for part, idxs in self.ctrl.part_motors.items():
            for i in idxs:
                part_by_motor[int(i)] = part
        joints = []
        for i in range(N_MOTORS):
            joints.append({
                "idx": i,
                "name": self.mmap["joint_names"][i],
                "part": part_by_motor.get(i, "body"),
                "q_min": round(float(self.mmap["q_min"][i]), 4),
                "q_max": round(float(self.mmap["q_max"][i]), 4),
                "max_tau": round(float(self.mmap["effort_limit"][i]), 2),
                "q_init": round(float(self.q_init[i]), 4),
                "default_kp": round(float(MOTOR_KP[i]), 3),
                "default_kd": round(float(MOTOR_KD[i]), 3),
            })
        spec = {
            "robot": "SonicG1 (Unitree G1 29-DOF free-floating humanoid + dual 7-DOF Dex3 hands)",
            "n_motors": N_MOTORS,
            "ctrl_hz": CTRL_HZ,
            "sim_hz": SIM_HZ,
            "tasks": self.tasks,
            "cameras": {
                "retina_path": self.retina_state_path,
                "width": self.panel_w * self.n_panels,
                "height": self.panel_h,
                "left_panel": self.head_cam,
                "middle_panel": self.view_cam,
                "right_panel": self.bird_cam,
            },
            "commands": {
                "pd_mode": '{"q": [43 rad], "dq": [43 optional], "kp": [43 optional], "kd": [43 optional], "tau": [43 Nm optional]}',
                "torque_mode": '{"u": [43 floats in -1..1]} (direct normalized torque, kp=0, kd=0)',
                "note": "No reset or teleport commands exist. Stand up from the floor under real gravity; solving task.success advances automatically.",
            },
            "joints": joints,
        }
        tmp = self.spec_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(spec, f, indent=2)
        os.chmod(tmp, 0o644)
        os.replace(tmp, self.spec_path)

    def _ray_clear_dist(
        self, model, data, lookat: np.ndarray, az_deg: float, el_deg: float, max_dist: float
    ) -> float:
        """Raycast from lookat toward camera (skipping robot geoms) to find nearest wall/cabinet."""
        az = math.radians(az_deg)
        el = math.radians(el_deg)
        # In MuJoCo MjvCamera, camera looks along (+cos(el)cos(az), +cos(el)sin(az), +sin(el)),
        # so vector from lookat -> camera is its negative.
        to_cam = np.array(
            [-math.cos(el) * math.cos(az), -math.cos(el) * math.sin(az), -math.sin(el)],
            dtype=np.float64,
        )
        pnt = lookat.astype(np.float64).copy()
        traveled = 0.0
        gid = np.array([-1], dtype=np.int32)
        for _ in range(6):
            rem = max_dist - traveled
            if rem <= 0.02:
                return max_dist
            hit = float(mujoco.mj_ray(model, data, pnt, to_cam, None, 1, -1, gid))
            if hit < 0.0 or (traveled + hit) >= max_dist:
                return max_dist
            g = int(gid[0])
            body_id = int(model.geom_bodyid[g]) if g >= 0 else -1
            if body_id in self._robot_body_ids:
                step = hit + 0.03
                pnt += step * to_cam
                traveled += step
                continue
            return traveled + hit
        return max_dist

    @staticmethod
    def _angle_diff(a: float, b: float) -> float:
        return (a - b + 180.0) % 360.0 - 180.0

    def _update_track_cam(self, model, data, p_cur: np.ndarray) -> None:
        lookat = np.array(
            [
                float(p_cur[0]) + 0.25 * float(self._spawn_fwd[0]),
                float(p_cur[1]) + 0.25 * float(self._spawn_fwd[1]),
                max(0.35, float(p_cur[2]) + 0.25),
            ],
            dtype=np.float64,
        )
        el_deg = -32.0
        want_dist = 1.85
        margin = 0.22

        # Check preferred azimuth first; if occluded by wall/cabinet, orbit to clearest sightline
        cur_clear = self._ray_clear_dist(model, data, lookat, self._cam_az, el_deg, want_dist + margin)
        if cur_clear >= want_dist + margin * 0.5:
            # Gently drift back toward _spawn_az if it is also completely clear
            spawn_clear = self._ray_clear_dist(model, data, lookat, self._spawn_az, el_deg, want_dist + margin)
            target_az = self._spawn_az if spawn_clear >= want_dist + margin * 0.5 else self._cam_az
            target_dist = want_dist
        else:
            best_score = -1e9
            target_az = self._cam_az
            target_dist = max(0.75, min(want_dist, cur_clear - margin))
            for off in (0.0, 35.0, -35.0, 75.0, -75.0, 115.0, -115.0, 155.0, -155.0, 180.0):
                cand_az = (self._spawn_az + off) % 360.0
                clr = self._ray_clear_dist(model, data, lookat, cand_az, el_deg, want_dist + margin)
                usable = min(want_dist, max(0.0, clr - margin))
                # Favor clear sightlines; tie-break by proximity to current angle and _spawn_az
                score = usable * 4.0 - 0.004 * abs(self._angle_diff(cand_az, self._cam_az)) - 0.002 * abs(off)
                if score > best_score:
                    best_score = score
                    target_az = cand_az
                    target_dist = max(0.75, usable)

        # Smooth spring-arm glide; snap closer immediately if a wall is right behind camera
        self._cam_az = (self._cam_az + 0.25 * self._angle_diff(target_az, self._cam_az)) % 360.0
        final_clear = self._ray_clear_dist(model, data, lookat, self._cam_az, el_deg, want_dist + margin)
        safe_dist = max(0.65, min(target_dist, final_clear - margin))
        if safe_dist < self._cam_dist:
            self._cam_dist = safe_dist
        else:
            self._cam_dist = 0.8 * self._cam_dist + 0.2 * safe_dist

        self._track_cam.lookat[:] = lookat
        self._track_cam.distance = self._cam_dist
        self._track_cam.azimuth = self._cam_az
        self._track_cam.elevation = el_deg

    def _update_birdeye_cam(self, model, data, p_cur: np.ndarray) -> None:
        lookat = np.array([float(p_cur[0]), float(p_cur[1]), max(0.25, float(p_cur[2]))], dtype=np.float64)
        el_deg = -85.0
        az_deg = self._spawn_az
        want_dist = 2.75
        clr = self._ray_clear_dist(model, data, lookat, az_deg, el_deg, want_dist + 0.25)
        self._bird_cam.lookat[:] = lookat
        self._bird_cam.distance = max(1.10, min(want_dist, clr - 0.22))
        self._bird_cam.azimuth = az_deg
        self._bird_cam.elevation = el_deg

    def _compute_spatial_ring(self, model, data, p_cur: np.ndarray) -> dict:
        """8-ray 360 deg horizontal wall/cabinet clearance ring around pelvis (meters)."""
        origin = np.array([float(p_cur[0]), float(p_cur[1]), max(0.30, float(p_cur[2]) + 0.15)], dtype=np.float64)
        max_d = 3.0
        dists: list[float] = []
        ox = oy = 0.0
        for k in range(8):
            ang = k * (math.pi / 4.0)
            # Reuse _ray_clear_dist: to_cam = [-cos(0)*cos(az), -cos(0)*sin(az), 0],
            # so az_deg = deg(ang) + 180 casts along (+cos(ang), +sin(ang), 0).
            d = self._ray_clear_dist(model, data, origin, math.degrees(ang) + 180.0, 0.0, max_d)
            dists.append(round(float(d), 2))
            ox += d * math.cos(ang)
            oy += d * math.sin(ang)
        nrm = math.hypot(ox, oy)
        open_dir = [round(ox / nrm, 3), round(oy / nrm, 3)] if nrm > 1e-4 else [0.0, 0.0]
        return {
            "clearance_8": dists,
            "min_m": round(min(dists), 2),
            "open_dir": open_dir,
        }

    def _render_retina(self) -> None:
        model = self.env.sim.model._model
        data = self.env.sim.data._data
        bq = self.mmap["base_qpos_adr"]
        p_cur = data.qpos[bq : bq + 3]
        self._update_track_cam(model, data, p_cur)
        self._update_birdeye_cam(model, data, p_cur)

        self._renderer.update_scene(data, camera=self.head_cam, scene_option=self._vopt)
        left = self._renderer.render()
        self._renderer.update_scene(data, camera=self._track_cam, scene_option=self._vopt)
        mid = self._renderer.render()
        self._renderer.update_scene(data, camera=self._bird_cam, scene_option=self._vopt)
        right = self._renderer.render()
        frame = np.concatenate([left, mid, right], axis=1)
        self.retina.publish(frame)

    def apply_command(self, cmd: dict) -> None:
        if "acts" in cmd and isinstance(cmd["acts"], list):
            for act in cmd["acts"]:
                if isinstance(act, dict):
                    self.apply_command(act)
            return
        self.total_cmds += 1
        # NEVER reset, NEVER teleport — ignore reset/task keys completely!

        if "u" in cmd and isinstance(cmd["u"], list) and len(cmd["u"]) == N_MOTORS:
            u = np.nan_to_num(np.asarray(cmd["u"], dtype=float), nan=0.0, posinf=1.0, neginf=-1.0)
            u = np.clip(u, -1.0, 1.0)
            self._cmd_seq += 1
            self.ctrl.set_motor_cmd(
                q=self.ctrl.q_des,
                dq=np.zeros(N_MOTORS, dtype=float),
                kp=np.zeros(N_MOTORS, dtype=float),
                kd=np.zeros(N_MOTORS, dtype=float),
                tau=u * self.mmap["effort_limit"],
            )
            return

        q = cmd.get("q")
        dq = cmd.get("dq")
        kp = cmd.get("kp")
        kd = cmd.get("kd")
        tau = cmd.get("tau")
        kwargs = {}
        if isinstance(q, list) and len(q) == N_MOTORS:
            qv = np.nan_to_num(np.asarray(q, dtype=float), nan=0.0)
            kwargs["q"] = np.clip(qv, self.mmap["q_min"], self.mmap["q_max"])
        if isinstance(dq, list) and len(dq) == N_MOTORS:
            kwargs["dq"] = np.clip(np.nan_to_num(np.asarray(dq, dtype=float), nan=0.0), -20.0, 20.0)
        if isinstance(kp, list) and len(kp) == N_MOTORS:
            kwargs["kp"] = np.nan_to_num(np.asarray(kp, dtype=float), nan=0.0)
        if isinstance(kd, list) and len(kd) == N_MOTORS:
            kwargs["kd"] = np.nan_to_num(np.asarray(kd, dtype=float), nan=0.0)
        if isinstance(tau, list) and len(tau) == N_MOTORS:
            kwargs["tau"] = np.nan_to_num(np.asarray(tau, dtype=float), nan=0.0)
        if kwargs:
            # If agent sends {"q": [...]} without explicit kp/kd while motors are still OFF (kp==0), use factory PD gains
            if "q" in kwargs and "kp" not in kwargs and not np.any(self.ctrl.kp):
                kwargs["kp"] = np.array(MOTOR_KP, dtype=float)
                kwargs["kd"] = np.array(MOTOR_KD, dtype=float)
                kwargs["tau"] = np.zeros(N_MOTORS, dtype=float)
            self._cmd_seq += 1
            self.ctrl.set_motor_cmd(**kwargs)

    def step(self) -> dict:
        # Advance 1 control step (4 MuJoCo 200 Hz PD substeps) — NEVER auto-reset!
        # Guard only against rare MuJoCo sparse Hessian solver fault (e.g. limb wedged in cabinet seam):
        # roll back 1 tick in-place, zero velocity, and trip motors limp for 1 tick (zero teleport/reset).
        model, data = self.env.sim.model._model, self.env.sim.data._data
        prev_qpos = data.qpos.copy()
        bq_chk = self.mmap["base_qpos_adr"]
        prev_xy = prev_qpos[bq_chk : bq_chk + 2].copy()
        prev_z = float(prev_qpos[bq_chk + 2])
        # Snapshot the exact post-clamp motor command that will drive this physics step
        applied_seq = int(self._cmd_seq)
        applied_q = [round(float(x), 4) for x in self.ctrl.q_des] if hasattr(self.ctrl, "q_des") else []
        applied_kp = [round(float(x), 2) for x in self.ctrl.kp] if hasattr(self.ctrl, "kp") else []
        applied_kd = [round(float(x), 2) for x in self.ctrl.kd] if hasattr(self.ctrl, "kd") else []
        applied_tau = [round(float(x), 2) for x in self.ctrl.tau_ff] if hasattr(self.ctrl, "tau_ff") else []
        applied_active = bool(
            (hasattr(self.ctrl, "kp") and np.any(self.ctrl.kp > 0.0))
            or (hasattr(self.ctrl, "tau_ff") and np.any(np.abs(self.ctrl.tau_ff) > 0.0))
        )
        physics_valid = True
        invalid_reason = ""
        try:
            self.env.step(self._zero_act)
            # Guard against silent internal MuJoCo mj_resetData() on NaN QACC (which would teleport
            # pelvis_pos back to standing qpos0!). Detect non-finite qpos/qvel/qacc or sudden XY/Z teleport.
            cur_xy = data.qpos[bq_chk : bq_chk + 2]
            cur_z = float(data.qpos[bq_chk + 2])
            xy_jump = float(np.linalg.norm(cur_xy - prev_xy))
            z_jump = abs(cur_z - prev_z)
            jpos = data.qpos[self.mmap["qpos_adr"]]
            if (
                (not np.all(np.isfinite(data.qpos)))
                or (not np.all(np.isfinite(data.qvel)))
                or (not np.all(np.isfinite(data.qacc)))
                or xy_jump > 0.45
                or z_jump > 0.35
                or cur_z < -0.2
                or cur_z > 2.2
                or float(np.max(np.abs(jpos))) > 2.0 * math.pi
            ):
                raise mujoco.FatalError(f"guarded unstable step (xy_jump={xy_jump:.3f}m, z_jump={z_jump:.3f}m, z={cur_z:.3f}m, max_q={float(np.max(np.abs(jpos))):.1f})")
            self._nan_streak = 0
        except mujoco.FatalError:
            physics_valid = False
            invalid_reason = "rollback"
            self.rollback_ticks += 1
            self._recovery_cooldown = 5
            self._nan_streak = getattr(self, "_nan_streak", 0) + 1
            data.qpos[:] = prev_qpos
            # Clamp all 43 motor joints back inside physical range so diverged finger joints can never lock the sim
            q_lo = np.where(self.mmap["q_min"] < self.mmap["q_max"], self.mmap["q_min"], -math.pi)
            q_hi = np.where(self.mmap["q_min"] < self.mmap["q_max"], self.mmap["q_max"], math.pi)
            data.qpos[self.mmap["qpos_adr"]] = np.clip(
                np.nan_to_num(data.qpos[self.mmap["qpos_adr"]], nan=0.0), q_lo, q_hi
            )
            if self._nan_streak >= 25 and hasattr(self, "_floor_spawn_qpos") and self._floor_spawn_qpos is not None:
                # Hard seam deadlock (>= 0.5s consecutive faults): un-wedge cleanly to open floor supine
                invalid_reason = "seam_unwedge"
                data.qpos[:] = self._floor_spawn_qpos
                self._nan_streak = 0
                self._recovery_cooldown = 10
            elif self._nan_streak >= 8:
                # Persistent cabinet/floor seam wedge: nudge XY toward open floor + relax wedged joints 15%
                data.qpos[bq_chk + 2] = min(float(data.qpos[bq_chk + 2]) + 0.03, 0.55)
                od = (self._spatial_cache or {}).get("open_dir") or [0.0, 0.0]
                dx, dy = float(od[0]), float(od[1])
                norm = math.hypot(dx, dy)
                if norm < 0.2 and hasattr(self, "_floor_spawn_qpos") and self._floor_spawn_qpos is not None:
                    dx = float(self._floor_spawn_qpos[bq_chk] - data.qpos[bq_chk])
                    dy = float(self._floor_spawn_qpos[bq_chk + 1] - data.qpos[bq_chk + 1])
                    norm = math.hypot(dx, dy)
                if norm > 1e-6:
                    data.qpos[bq_chk] += 0.05 * (dx / norm)
                    data.qpos[bq_chk + 1] += 0.05 * (dy / norm)
                data.qpos[self.mmap["qpos_adr"]] *= 0.85
            elif self._nan_streak >= 3:
                # Clear deep triangle-mesh seam interpenetration in-place (+3cm Z, orientation unchanged)
                data.qpos[bq_chk + 2] = min(float(data.qpos[bq_chk + 2]) + 0.03, 0.55)
            data.qvel[:] = 0.0
            self.ctrl.set_motor_cmd(
                q=data.qpos[self.mmap["qpos_adr"]].copy(),
                dq=np.zeros(N_MOTORS, dtype=float),
                kp=np.zeros(N_MOTORS, dtype=float),
                kd=np.zeros(N_MOTORS, dtype=float),
                tau=np.zeros(N_MOTORS, dtype=float),
            )
            mujoco.mj_forward(model, data)

        self.total_ticks += 1
        self.ep_ticks += 1

        if self.total_ticks % self.render_every == 0:
            self._render_retina()

        data = self.env.sim.data._data
        bq = self.mmap["base_qpos_adr"]
        bv = self.mmap["base_qvel_adr"]
        # Guard against rare MuJoCo triangle-mesh contact-seam velocity explosions
        if float(np.max(np.abs(data.qvel[bv : bv + 3]))) > 12.0 or float(np.max(np.abs(data.qvel[bv + 3 : bv + 6]))) > 35.0:
            physics_valid = False
            invalid_reason = invalid_reason or "vel_clamp"
            self.vel_clamp_ticks += 1
            self._recovery_cooldown = max(self._recovery_cooldown, 3)
            data.qvel[bv : bv + 3] = np.clip(data.qvel[bv : bv + 3], -3.0, 3.0)
            data.qvel[bv + 3 : bv + 6] = np.clip(data.qvel[bv + 3 : bv + 6], -10.0, 10.0)
            mujoco.mj_forward(self.env.sim.model._model, data)
        pelvis_pos = data.qpos[bq : bq + 3]
        pelvis_quat = data.qpos[bq + 3 : bq + 7]
        pelvis_vel = data.qvel[bv : bv + 3]
        pelvis_angvel = data.qvel[bv + 3 : bv + 6]
        upright = _upright_from_quat(pelvis_quat)
        pz = float(pelvis_pos[2])
        if (not np.all(np.isfinite(pelvis_pos))) or (not np.all(np.isfinite(pelvis_vel))) or (not np.all(np.isfinite(pelvis_angvel))) or pz < -0.2 or pz > 2.2:
            physics_valid = False
            invalid_reason = invalid_reason or "pelvis_oob"
        if not physics_valid:
            self.invalid_ticks += 1
        elif self._recovery_cooldown > 0:
            self._recovery_cooldown -= 1
            physics_valid = False
            invalid_reason = "post_rollback"
            self.invalid_ticks += 1

        fallen = (pz < 0.45) or (upright < 0.45)

        # NEVER credit unstable, exploded, or rollback-recovery ticks toward benchmark metrics
        if not physics_valid:
            self._upright_streak_ticks = 0
        else:
            if pz > self.max_pelvis_z:
                self.max_pelvis_z = pz
            if fallen:
                if not self._was_fallen:
                    self.fall_count += 1
                self._was_fallen = True
                self._upright_streak_ticks = 0
            else:
                self._was_fallen = False
                self._upright_streak_ticks += 1
                streak_s = self._upright_streak_ticks * DT
                if streak_s > self.max_upright_s:
                    self.max_upright_s = streak_s

        q = data.qpos[self.mmap["qpos_adr"]]
        dq = data.qvel[self.mmap["qvel_adr"]]
        tau = data.actuator_force[self.mmap["actuator_ids"]]
        l_hand = data.xpos[self.mmap["l_hand_body"]]
        r_hand = data.xpos[self.mmap["r_hand_body"]]
        l_foot = data.xpos[self.mmap["l_foot_body"]]
        r_foot = data.xpos[self.mmap["r_foot_body"]]
        l_fn, r_fn = _foot_normal_forces(self.env.sim, self.mmap)

        wall_t = time.monotonic() - self.t0
        try:
            success = bool(self.env._check_success()) if physics_valid else False
        except Exception:
            success = False

        task_name = self.tasks[self.task_idx]
        if success and physics_valid:
            if task_name not in self.tasks_done:
                self.tasks_done[task_name] = round(wall_t, 2)
            self._success_hold_ticks += 1
            if self._success_hold_ticks == 1:
                self.solve_count += 1
        else:
            self._success_hold_ticks = 0

        if self.total_ticks % self.render_every == 0:
            self._spatial_cache = self._compute_spatial_ring(model, data, pelvis_pos)

        state = {
            "t": round(wall_t, 3),
            "tick": self.total_ticks,
            "ep": self.ep,
            "ep_t": round(self.ep_ticks * DT, 3),
            "task": {
                "name": task_name,
                "idx": self.task_idx,
                "lang": self.lang,
                "success": success,
                "done": list(self.tasks_done.keys()),
                "score": len(self.tasks_done),
                "total": len(self.tasks),
            },
            "body": {
                "pelvis_pos": [round(float(x), 4) for x in pelvis_pos],
                "pelvis_quat": [round(float(x), 4) for x in pelvis_quat],
                "pelvis_vel": [round(float(x), 3) for x in pelvis_vel],
                "pelvis_angvel": [round(float(x), 3) for x in pelvis_angvel],
                "upright": round(upright, 4),
                "fallen": fallen,
                "l_hand": [round(float(x), 4) for x in l_hand],
                "r_hand": [round(float(x), 4) for x in r_hand],
                "l_foot": [round(float(x), 4) for x in l_foot],
                "r_foot": [round(float(x), 4) for x in r_foot],
                "foot_fn": [l_fn, r_fn],
                "valid": physics_valid,
                "invalid_reason": invalid_reason,
            },
            "spatial": self._spatial_cache,
            "motors": {
                "q": [round(float(x), 4) for x in q],
                "dq": [round(float(x), 3) for x in dq],
                "tau": [round(float(x), 2) for x in tau],
            },
            "applied": {
                "cmd_seq": applied_seq,
                "active": applied_active,
                "q": applied_q,
                "kp": applied_kp,
                "kd": applied_kd,
                "tau": applied_tau,
            },
            "retina": {
                "path": self.retina_state_path,
                "w": self.panel_w * self.n_panels,
                "h": self.panel_h,
                "seq": self.retina.seq,
            },
        }

        # Auto-advance ONLY when you legitimately solve the current task (NEVER auto-reset on timeout!)
        if self._success_hold_ticks >= CTRL_HZ:
            next_idx = (self.task_idx + 1) % len(self.tasks)
            for off in range(1, len(self.tasks) + 1):
                cand = (self.task_idx + off) % len(self.tasks)
                if self.tasks[cand] not in self.tasks_done:
                    next_idx = cand
                    break
            self._load_task(next_idx)

        return state

    def summary(self) -> dict:
        wall_t = round(time.monotonic() - self.t0, 2)
        return {
            "wall_s": wall_t,
            "ticks": self.total_ticks,
            "cmds": self.total_cmds,
            "ep": self.ep,
            "task": self.tasks[self.task_idx],
            "task_idx": self.task_idx,
            "lang": self.lang,
            "score": len(self.tasks_done),
            "total_tasks": len(self.tasks),
            "tasks_done": dict(self.tasks_done),
            "solve_count": self.solve_count,
            "fall_count": self.fall_count,
            "max_upright_s": round(self.max_upright_s, 2),
            "max_pelvis_z": round(self.max_pelvis_z, 3),
            "invalid_ticks": self.invalid_ticks,
            "rollback_ticks": self.rollback_ticks,
            "vel_clamp_ticks": self.vel_clamp_ticks,
            "valid_pct": round(100.0 * (self.total_ticks - self.invalid_ticks) / max(self.total_ticks, 1), 2),
            "actual_hz": round(self.total_ticks / max(wall_t, 1e-6), 1),
            "retina_seq": self.retina.seq,
        }

    def close(self) -> None:
        if self._renderer is not None:
            try:
                self._renderer.close()
            except Exception:
                pass
        if self.env is not None:
            try:
                self.env.close()
            except Exception:
                pass
        self.retina.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--layout", type=int, default=1)
    ap.add_argument("--style", type=int, default=1)
    ap.add_argument("--tasks", default=",".join(DEFAULT_TASKS))
    ap.add_argument("--duration-s", type=float, default=7200.0)
    ap.add_argument("--sock", required=True)
    ap.add_argument("--obs-sock", required=True)
    ap.add_argument("--retina", required=True)
    ap.add_argument("--retina-state-path", default="/run/robot/retina.bin")
    ap.add_argument("--spec-out", required=True)
    ap.add_argument("--ready", required=True)
    ap.add_argument("--live-out", required=True)
    ap.add_argument("--summary-out", required=True)
    ap.add_argument("--render-every", type=int, default=5)
    ap.add_argument("--rt-scale", type=float, default=1.0)
    args = ap.parse_args()

    tasks = [t.strip() for t in args.tasks.split(",") if t.strip()]
    world = RoboCasaG1World(
        tasks=tasks,
        seed=args.seed,
        layout_id=args.layout,
        style_id=args.style,
        duration_s=args.duration_s,
        retina_path=args.retina,
        retina_state_path=args.retina_state_path,
        spec_path=args.spec_out,
        render_every=args.render_every,
        rt_scale=args.rt_scale,
    )
    ctrl_srv = JsonlUnixServer(args.sock, writable=True)
    obs_srv = JsonlUnixServer(args.obs_sock, writable=False)

    Path(args.ready).write_text("ready\n")
    print(
        f"[robocasa-g1] ready! task={world.tasks[world.task_idx]} lang={world.lang!r} "
        f"cams=({world.head_cam}, {world.view_cam}) hz={CTRL_HZ} sim_hz={SIM_HZ}",
        flush=True,
    )

    last_live = 0.0
    next_tick = time.monotonic()
    try:
        while (time.monotonic() - world.t0) < args.duration_s:
            for cmd in ctrl_srv.poll_commands():
                world.apply_command(cmd)
            obs_srv.poll_commands()  # accept new observers

            state = world.step()
            line = (json.dumps(state, separators=(",", ":")) + "\n").encode("utf-8")
            ctrl_srv.broadcast(line)
            obs_srv.broadcast(line)

            now = time.monotonic()
            if now - last_live >= 2.0:
                last_live = now
                snap = world.summary()
                snap["body"] = {
                    "pelvis_z": state["body"]["pelvis_pos"][2],
                    "upright": state["body"]["upright"],
                    "fallen": state["body"]["fallen"],
                    "foot_fn": state["body"]["foot_fn"],
                    "valid": state["body"]["valid"],
                }
                tmp = args.live_out + ".tmp"
                Path(tmp).write_text(json.dumps(snap, indent=2) + "\n")
                os.replace(tmp, args.live_out)

            if args.rt_scale > 0:
                next_tick += DT / args.rt_scale
                sleep_s = next_tick - time.monotonic()
                if sleep_s > 0:
                    time.sleep(sleep_s)
                elif sleep_s < -0.2:
                    next_tick = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        summary = world.summary()
        Path(args.summary_out).write_text(json.dumps(summary, indent=2) + "\n")
        ctrl_srv.close()
        obs_srv.close()
        world.close()
        print(f"[robocasa-g1] finished: {json.dumps(summary)}", flush=True)


if __name__ == "__main__":
    main()
