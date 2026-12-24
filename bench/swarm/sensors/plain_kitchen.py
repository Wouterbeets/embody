"""A plain MuJoCo kitchen for the K54 champion: counter with a basin, loose objects, a furnished room. No RoboCasa, no download but the G1.

    w = PlainKitchen(seed=3, senses=("tactile",)); state = w.step(cmd)      # the wire state of bench/robocasa/world.py plus state["senses"]
    python plain_kitchen.py --body DIR --seed 3 --senses tactile,lidar     # let a body play PickPlaceCounterToSink here

What it is not: photoreal. The champion's eye was trained on RoboCasa pictures, so by default a stand-in detector feeds it noisy
sightings of the true sink, tap and objects (only what the head camera could see, with the trained net's habit of reading short).
Numbers from here compare bodies and senses with each other; they are not RoboCasa scores.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import time
from collections import deque
from pathlib import Path

import mujoco
import numpy as np

from g1_senses import DT, SenseCfg, SenseRig, body_id, quat_mat

BOX, CYL, SPH, CAP, ELL = (getattr(mujoco.mjtGeom, "mjGEOM_" + n) for n in ("BOX", "CYLINDER", "SPHERE", "CAPSULE", "ELLIPSOID"))
CAM_POS, CAM_QUAT, CAM_FOVY = (0.0576235, 0.01753, 0.42987), (0.65925249, 0.25570717, -0.25570717, -0.65925249), 89.2411275
TOP, DEPTH, SINK_IN, BASIN = 0.92, 0.65, 0.34, (0.27, 0.18, 0.15)      # worktop height, counter depth, sink centre behind the front, basin half sizes and depth
SPAWN, LIE_BACK = 0.46, 0.45
CLASSES = ("drawer", "door", "appliance", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")
# name: (geoms [(type, size, pos, quat)], mass, half height)
THINGS = {
    "apple": ([(SPH, (0.037, 0, 0), (0, 0, 0), None)], 0.18, 0.037),
    "can": ([(CYL, (0.033, 0.058, 0), (0, 0, 0), None)], 0.35, 0.058),
    "carton": ([(BOX, (0.032, 0.045, 0.075), (0, 0, 0), None)], 0.30, 0.075),
    "sponge": ([(BOX, (0.035, 0.050, 0.016), (0, 0, 0), None)], 0.03, 0.016),
    "potato": ([(ELL, (0.045, 0.032, 0.028), (0, 0, 0), None)], 0.20, 0.028),
    "banana": ([(CAP, (0.017, 0.065, 0), (0, 0, 0), (0.7071, 0, 0.7071, 0))], 0.12, 0.017),
    "bottle": ([(CYL, (0.032, 0.075, 0), (0, 0, -0.03), None), (CYL, (0.013, 0.030, 0), (0, 0, 0.075), None)], 0.40, 0.105),
    "cup": ([(CYL, (0.038, 0.045, 0), (0, 0, 0), None)], 0.20, 0.045),
}
EFFORT = ((88, 139, 88, 139, 50, 50) * 2 + (88, 50, 50) + (25, 25, 25, 25, 25, 5, 5) * 2 + (2.45, 1.4, 1.4, 1.4, 1.4, 1.4, 1.4) * 2)
KP = ((99.098, 99.098, 40.179, 99.098, 28.501, 28.501) * 2 + (40.179, 28.501, 28.501) + (14.251,) * 5 + (16.778,) * 2 + (14.251,) * 5 + (16.778,) * 2 + (1.5,) * 14)
KD = ((6.309, 6.309, 2.558, 6.309, 1.814, 1.814) * 2 + (2.558, 1.814, 1.814) + (0.907,) * 5 + (1.068,) * 2 + (0.907,) * 5 + (1.068,) * 2 + (0.15,) * 14)


def joint_names():
    leg, arm = ("hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll"), ("shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow", "wrist_roll", "wrist_pitch", "wrist_yaw")
    hand = ("thumb_0", "thumb_1", "thumb_2", "middle_0", "middle_1", "index_0", "index_1")
    return [f"{s}_{j}_joint" for s in ("left", "right") for j in leg] + [f"waist_{j}_joint" for j in ("yaw", "roll", "pitch")] \
        + [f"{s}_{j}_joint" for s in ("left", "right") for j in arm] + [f"{s}_hand_{j}_joint" for s in ("left", "right") for j in hand]


def g1_xml():
    """g1_with_hands.xml: G1_XML, or the mujoco-menagerie package."""
    if os.environ.get("G1_XML"):
        return os.environ["G1_XML"]
    import subprocess
    out = subprocess.run([sys.executable, "-m", "mujoco_menagerie", "path", "unitree_g1"], capture_output=True, text=True, check=True).stdout.split()[-1]
    p = Path(out)
    return str((p if p.is_dir() else p.parent) / "g1_with_hands.xml")


def rev_1_0_waist(s):
    """Gives the menagerie G1 the waist of the robot the bodies were built for (rev 1.0). Menagerie has the roll and pitch joints together,
    44 mm up; the real ones are at 35 and 54 mm. Its arms hang right all the same, but a camera or lidar placed in the torso frame sits 10 mm
    too low. Moves the two joints and leaves every part where it was."""
    was = 0.0
    for name, z in (("waist_roll_link", 0.035), ("torso_link", 0.019)):
        b = s.body(name)
        was += b.pos[2]
        b.pos[2] = z
        up = was - (0.035 if name == "waist_roll_link" else 0.054)       # how far this link's own parts must move back
        b.ipos[2] += up
        for g in b.geoms:
            if g.meshname == "head_link":
                g.group = 5                 # the camera sits inside the shell and looks out through it, as a renderer does
        for part in (*b.geoms, *b.sites, *(c for c in b.bodies if c.name != "torso_link")):
            part.pos[2] += up


# ------------------------------------------------------------------ the room
def build(seed, target=None):
    """-> (model, scene): counter along the wall at y = 0, worktop front at y = -DEPTH, the robot faces +y."""
    r = np.random.default_rng([seed, 99])
    s = mujoco.MjSpec.from_file(g1_xml())
    rev_1_0_waist(s)
    while s.keys:
        s.delete(s.keys[0]) if hasattr(s, "delete") else s.keys[0].delete()
    while s.actuators:
        s.delete(s.actuators[0]) if hasattr(s, "delete") else s.actuators[0].delete()
    w = s.worldbody
    s.option.timestep, s.option.solver, s.option.iterations = DT, mujoco.mjtSolver.mjSOL_NEWTON, 30
    s.visual.global_.offwidth, s.visual.global_.offheight = 960, 480
    w.add_camera(name="spare", pos=[0, -3, 1.5])
    w.add_light(pos=[0.5, -1.8, 2.4], dir=[0, 0.3, -1], cutoff=90, diffuse=[0.7] * 3, ambient=[0.35] * 3)
    paint = lambda lo=0.35, hi=0.9: [*r.uniform(lo, hi, 3), 1.0]

    def box(name, lo, hi, rgba, body=w):
        lo, hi = np.array(lo, float), np.array(hi, float)
        return body.add_geom(name=name, type=BOX, size=((hi - lo) / 2).tolist(), pos=((hi + lo) / 2).tolist(), rgba=rgba)

    left, right, back = -r.uniform(1.7, 2.6), r.uniform(1.7, 2.6), -r.uniform(2.6, 3.6)
    w.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0, 0, 0.05], rgba=paint(0.4, 0.7))
    wall = paint(0.6, 0.95)
    for n, lo, hi in (("n", (left, 0, 0), (right, 0.1, 2.5)), ("s", (left, back - 0.1, 0), (right, back, 2.5)),
                      ("w", (left - 0.1, back, 0), (left, 0, 2.5)), ("e", (right, back, 0), (right + 0.1, 0, 2.5))):
        box("wall_" + n, lo, hi, wall)
    front, sx = -DEPTH, float(r.uniform(-0.25, 0.25))
    (bx, by, deep), cy = BASIN, front + SINK_IN
    end_l, end_r = max(left, sx - r.uniform(1.25, 1.6)), min(right, sx + r.uniform(1.25, 1.6))
    stone, wood = paint(), paint()
    slab = TOP - 0.04
    for i, (lo, hi) in enumerate((((end_l, front, slab), (sx - bx, 0, TOP)), ((sx + bx, front, slab), (end_r, 0, TOP)),
                                  ((sx - bx, front, slab), (sx + bx, cy - by, TOP)), ((sx - bx, cy + by, slab), (sx + bx, 0, TOP)))):
        box(f"top_{i}", lo, hi, stone)
    box("carcass_l", (end_l, front + 0.03, 0.10), (sx - bx - 0.012, 0, slab), wood)
    box("carcass_r", (sx + bx + 0.012, front + 0.03, 0.10), (end_r, 0, slab), wood)
    box("carcass_front", (sx - bx - 0.012, front + 0.03, 0.10), (sx + bx + 0.012, cy - by - 0.012, slab), wood)
    box("toe", (end_l, front + 0.09, 0), (end_r, 0, 0.10), wood)
    steel, z = [0.75, 0.75, 0.78, 1], TOP - deep
    box("basin_floor", (sx - bx - 0.012, cy - by - 0.012, z - 0.012), (sx + bx + 0.012, cy + by + 0.012, z), steel)
    for n, lo, hi in (("l", (-bx - 0.012, -by - 0.012), (-bx, by + 0.012)), ("r", (bx, -by - 0.012), (bx + 0.012, by + 0.012)),
                      ("f", (-bx, -by - 0.012), (bx, -by)), ("b", (-bx, by), (bx, by + 0.012))):
        box("basin_" + n, (sx + lo[0], cy + lo[1], z), (sx + hi[0], cy + hi[1], slab), steel)
    w.add_geom(name="tap_post", type=CYL, size=[0.016, 0.13, 0], pos=[sx, cy + by + 0.05, TOP + 0.13], rgba=steel)
    w.add_geom(name="tap_spout", type=CAP, size=[0.012, 0, 0], fromto=[sx, cy + by + 0.05, TOP + 0.25, sx, cy + 0.03, TOP + 0.23], rgba=steel)
    w.add_geom(name="tap_lever", type=BOX, size=[0.035, 0.008, 0.008], pos=[sx + 0.05, cy + by + 0.05, TOP + 0.10], rgba=steel)
    for i, x0 in enumerate(np.arange(end_l, end_r - 0.35, 0.62)):       # wall cabinets, a gap above the sink
        if abs(x0 + 0.3 - sx) > 0.35:
            box(f"upper_{i}", (x0, -0.35, 1.42), (min(x0 + 0.6, end_r), 0, 2.15), wood)
    if r.random() < 0.7:
        d = r.uniform(0.6, 0.75)
        x0 = left if r.random() < 0.5 else right - 0.8
        box("fridge", (x0, back, 0), (x0 + 0.8, back + d, 1.8), paint())
    if r.random() < 0.6:                                                # an island or a table behind the robot
        x0, y0 = r.uniform(-0.9, 0.1), back + r.uniform(0.25, 0.4)
        box("island", (x0, y0, 0), (x0 + r.uniform(0.7, 1.1), max(y0 + 0.05, min(y0 + 0.6, front - 1.75)), 0.9), paint())
    kinds = list(THINGS)
    target = target or kinds[seed % len(kinds)]
    side = 1 if r.random() < 0.5 else -1
    spots = [(target, sx + side * r.uniform(0.42, 0.72), front + r.uniform(0.12, 0.32)),
             (kinds[r.integers(len(kinds))], sx - side * r.uniform(0.45, 0.8), front + r.uniform(0.42, 0.50))]
    for i, (kind, x, y) in enumerate(spots):
        geoms, mass, half = THINGS[kind]
        a = r.uniform(-math.pi, math.pi)
        b = w.add_body(name=f"thing_{i}", pos=[x, y, TOP + half + 0.002], quat=[math.cos(a / 2), 0, 0, math.sin(a / 2)])
        b.add_freejoint()
        c = paint(0.2, 0.95)
        for j, (t, size, p, q) in enumerate(geoms):
            b.add_geom(name=f"thing_{i}_{j}", type=t, size=list(size), pos=list(p), quat=list(q or (1, 0, 0, 0)), mass=mass / len(geoms),
                       rgba=c, friction=[0.8, 0.005, 0.0002], condim=4)
    for j in s.joints:
        if j.name in _INDEX:
            i = _INDEX[j.name]
            j.armature, j.frictionloss, j.damping = (KP[i] / 3947.84, 0.1, 0.05) if i < 29 else (0.0008, 0.01, 0.02)
    for i, n in enumerate(joint_names()):
        s.add_actuator(name=n, target=n, trntype=mujoco.mjtTrn.mjTRN_JOINT, forcelimited=1, forcerange=[-EFFORT[i], EFFORT[i]])
    m = s.compile()
    return m, {"sink": (sx, cy), "front": front, "target": target, "side": side, "spawn": (sx + float(r.uniform(-0.05, 0.05)), front - SPAWN)}


_INDEX = {n: i for i, n in enumerate(joint_names())}


# ------------------------------------------------------------------ stand-in for the trained detector
class StandInNet:
    """Answers like vision.Net: what the head camera could make out of the true scene, with noise. The noise is a guess, set to the
    error sizes vision.py itself expects (Things.SHORT, noise_along)."""
    error = ""

    def __init__(self, world, seed):
        self.w, self.rng, self.out = world, np.random.default_rng([seed, 7]), deque(maxlen=4)
        m = world.m
        self.torso = body_id(m, "torso_link")
        v, u = np.mgrid[0:60, 0:80]
        f = 120.0 / math.tan(math.radians(CAM_FOVY) / 2)
        self.f, q = f, np.stack([(u.ravel() * 4 + 2 - 160) / f, (120 - v.ravel() * 4 - 2) / f, -np.ones(4800)], 1)
        self.rays = q / np.linalg.norm(q, axis=1)[:, None]

    def camera(self):
        d = self.w.d
        T = d.xmat[self.torso].reshape(3, 3)
        return T @ quat_mat(CAM_QUAT), d.xpos[self.torso] + T @ np.array(CAM_POS)

    def shoot(self, seq):
        w, m, d, r = self.w, self.w.m, self.w.d, self.rng
        R, C = self.camera()
        gid, dist = np.zeros(4800, np.int32), np.zeros(4800)
        mujoco.mj_multiRay(m, d, C, (self.rays @ R.T).ravel(), VISIBLE, 1, -1, gid, dist, 4800, 10.0)
        body = np.where(gid >= 0, m.geom_bodyid[np.maximum(gid, 0)], 0)
        own = w.is_robot[body]
        dets, (sx, sy) = [], w.scene["sink"]
        marks = [("sink", (sx, sy, TOP), None), ("faucet", m.geom("tap_lever").pos, "tap_lever"), ("spout", m.geom("tap_spout").pos, "tap_spout")]
        marks += [("object", d.xpos[b], b) for b in w.things]
        for cls, p, what in marks:
            q = R.T @ (np.asarray(p) - C)
            if q[2] > -0.15 or -q[2] > 2.6:
                continue
            u, v = 160 - self.f * q[0] / q[2], 120 + self.f * q[1] / q[2]
            if not (4 <= u < 316 and 4 <= v < 236) or r.random() < 0.15:
                continue
            ray, g = R @ q, np.zeros(1, np.int32)
            n = np.linalg.norm(q)
            hit = mujoco.mj_ray(m, d, C, ray / n, VISIBLE, 1, -1, g)
            if 0 <= hit < n - 0.06 and not (what is not None and g[0] >= 0 and (m.geom(int(g[0])).name == what or m.geom_bodyid[g[0]] == what)):
                continue
            depth = -q[2] * (0.90 if cls == "object" else 0.97) * math.exp(0.10 * r.standard_normal())
            nc = R.T @ np.array([0.0, -1.0, 0.0])
            dets.append((CLASSES.index(cls), float(np.clip(0.75 + 0.12 * r.standard_normal(), 0.35, 1)), float(u + 1.5 * r.standard_normal()), float(v + 1.5 * r.standard_normal()), float(depth), tuple(nc.tolist()), False))
        self.out.append((seq, dets, own.astype(np.uint8).tobytes()))

    def get(self, after):
        return next((o for o in self.out if o[0] > after and self.w.seq > o[0] - 1 and self.w.tick >= self.w.shot_at.get(o[0], 0) + 20), None)

    def close(self):
        pass


VISIBLE = np.array([1, 1, 1, 0, 0, 0], np.uint8)      # menagerie: 2 is what one sees of the robot, 3 its collision hulls; 5 is the head's shell


# ------------------------------------------------------------------ the world
class PlainKitchen:
    FRAME = 50                              # ticks per head picture and clearance ring (10 Hz)
    TASK = "PickPlaceCounterToSink"

    def __init__(self, seed=0, senses=(), target=None, out_dir=None, cfg: SenseCfg | None = None, supine=True, settle=250, beams=True):
        self.beams = beams                      # False: the eight waist beams report open space, as if there were none
        self.m, self.scene = build(seed, target)
        self.d = d = mujoco.MjData(self.m)
        m = self.m
        J = [m.joint(n) for n in joint_names()]
        self.qa, self.va = np.array([j.qposadr[0] for j in J]), np.array([j.dofadr[0] for j in J])
        self.q_min, self.q_max = np.array([j.range[0] for j in J]), np.array([j.range[1] for j in J])
        self.act, self.effort = np.array([m.actuator(n).id for n in joint_names()]), np.array(EFFORT, float)
        self.pelvis = body_id(m, "pelvis")
        base = m.body_jntadr[self.pelvis]
        self.bq, self.bv = m.jnt_qposadr[base], m.jnt_dofadr[base]
        root = m.body_rootid
        self.is_robot = root == root[self.pelvis]
        self.hands = [body_id(m, f"{s}_wrist_yaw_link") for s in ("left", "right")]
        self.feet = [body_id(m, f"{s}_ankle_roll_link") for s in ("left", "right")]
        self.things = [m.body(f"thing_{i}").id for i in range(2)]
        self.tick = self.seq = self.good = self.falls = 0
        self.shot_at, self.fallen, self.first_true, self.held_at = {}, True, None, None
        self.cmd = {k: np.zeros(43) for k in ("q", "dq", "kp", "kd", "tau")}
        x, y = self.scene["spawn"]
        yaw = math.pi / 2
        if supine:
            c = math.sqrt(0.5)
            q = np.zeros(4)
            mujoco.mju_mulQuat(q, np.array([math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]), np.array([c, 0, -c, 0]))
            d.qpos[self.bq:self.bq + 7] = [x, y - LIE_BACK, 0.18, *q]
        else:
            d.qpos[self.bq:self.bq + 7] = [x, y, 0.76, math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]
            d.qpos[self.qa] = (-0.3, 0, 0, 0.62, -0.32, 0) * 2 + (0, 0, 0) + (0.2, 0.22, 0, 0.6, 0, 0, 0) + (0.2, -0.22, 0, 0.6, 0, 0, 0) + (0,) * 14
        mujoco.mj_forward(m, d)
        for _ in range(settle if supine else 0):
            mujoco.mj_step(m, d)
        self.ring = self._ring()
        self.rig = SenseRig(m, d, senses, seed, out_dir, cfg, ray_groups=(1, 1, 1, 0, 0, 0)) if senses else None

    def spec(self, path):
        joints = [{"idx": i, "name": n, "q_min": round(float(self.q_min[i]), 4), "q_max": round(float(self.q_max[i]), 4), "max_tau": EFFORT[i],
                   "q_init": 0.0, "default_kp": KP[i], "default_kd": KD[i]} for i, n in enumerate(joint_names())]
        Path(path).write_text(json.dumps({"robot": "G1 29-DOF + Dex3-1, plain kitchen", "joints": joints}))

    def _ring(self):
        m, d = self.m, self.d
        o = d.qpos[self.bq:self.bq + 3].copy()
        o[2] = max(0.30, o[2] + 0.15)
        out, g = [], np.zeros(1, np.int32)
        for k in range(8):
            u, gone, p = np.array([math.cos(k * math.pi / 4), math.sin(k * math.pi / 4), 0.0]), 0.0, o.copy()
            for _ in range(8):
                r = mujoco.mj_ray(m, d, p, u, VISIBLE, 1, -1, g)
                if r < 0 or gone + r >= 3.0:
                    gone = 3.0
                    break
                gone += r
                if not self.is_robot[m.geom_bodyid[g[0]]]:
                    break
                p, gone = p + (r + 0.03) * u, gone + 0.03
            out.append(round(min(gone, 3.0), 2))
        return out

    def _feet(self):
        f, w = [0.0, 0.0], np.zeros(6)
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            for b in (self.m.geom_bodyid[c.geom1], self.m.geom_bodyid[c.geom2]):
                if b in self.feet:
                    mujoco.mj_contactForce(self.m, self.d, i, w)
                    f[self.feet.index(b)] += max(0.0, w[0])
        return f

    def success(self):
        """The target lies inside the basin, below the rim, and no hand is near it (25 cm, as in RoboCasa)."""
        p, (sx, sy) = self.d.xpos[self.things[0]], self.scene["sink"]
        hands = [self.d.xpos[b] + self.d.xmat[b].reshape(3, 3) @ (0.12, 0, 0) for b in self.hands]
        return bool(abs(p[0] - sx) < BASIN[0] and abs(p[1] - sy) < BASIN[1] and p[2] < TOP + 0.02 and all(np.linalg.norm(h - p) > 0.25 for h in hands))

    def apply(self, act):
        for k in ("q", "dq", "kp", "kd", "tau"):
            if act.get(k) is not None:
                self.cmd[k] = np.nan_to_num(np.asarray(act[k], float))
        self.cmd["kp"] = np.clip(self.cmd["kp"], 0, [250.0] * 29 + [25.0] * 14)
        self.cmd["kd"] = np.clip(self.cmd["kd"], 0, [40.0] * 29 + [5.0] * 14)

    def step(self, act=None):
        if act:
            self.apply(act)
        m, d, c = self.m, self.d, self.cmd
        tau = c["kp"] * (c["q"] - d.qpos[self.qa]) + c["kd"] * (c["dq"] - d.qvel[self.va]) + c["tau"]
        d.ctrl[self.act] = np.clip(tau, -self.effort, self.effort)
        mujoco.mj_step(m, d)
        mujoco.mj_forward(m, d) if self.tick % self.FRAME == 0 else mujoco.mj_kinematics(m, d)
        self.tick += 1
        if self.tick % self.FRAME == 0:
            self.seq += 1
            self.shot_at[self.seq], self.ring = self.tick, self._ring()
            for hook in getattr(self, "on_frame", ()):
                hook(self.seq)
        p, q, v = d.qpos[self.bq:self.bq + 3], d.qpos[self.bq + 3:self.bq + 7], d.qvel[self.bv:self.bv + 6]
        up = 1 - 2 * (q[1] ** 2 + q[2] ** 2)
        fallen = bool(p[2] < 0.45 or up < 0.45)
        self.falls += fallen and not self.fallen
        self.fallen = fallen
        ok = self.success()
        self.good = self.good + 1 if ok else 0
        if ok and self.first_true is None:
            self.first_true = self.tick
        if self.good >= 500 and self.held_at is None:
            self.held_at = self.tick
        r = lambda a, n=4: [round(float(x), n) for x in a]
        tip = lambda b, o: d.xpos[b] + d.xmat[b].reshape(3, 3) @ o
        state = {
            "t": self.tick * DT, "tick": self.tick, "ep": 1, "ep_t": self.tick * DT,
            "task": {"name": self.TASK, "idx": 0, "lang": f"pick the {self.scene['target']} from the counter and place it in the sink", "success": ok},
            "body": {"pelvis_pos": r(p), "pelvis_quat": r(q), "pelvis_vel": r(v[:3], 3), "pelvis_angvel": r(v[3:], 3), "upright": round(float(up), 4), "fallen": fallen,
                     "l_hand": r(tip(self.hands[0], (0.05, 0, 0))), "r_hand": r(tip(self.hands[1], (0.05, 0, 0))), "l_foot": r(d.xpos[self.feet[0]]), "r_foot": r(d.xpos[self.feet[1]]),
                     "foot_fn": r(self._feet(), 1), "valid": True},
            "spatial": {"clearance_8": list(self.ring) if self.beams else [3.0] * 8},
            "motors": {"q": r(d.qpos[self.qa]), "dq": r(d.qvel[self.va], 3), "tau": r(d.actuator_force[self.act], 2)},
            "applied": {"active": bool(c["kp"].any()), **{k: c[k].tolist() for k in ("q", "kp", "kd", "tau")}},
            "retina": {"seq": self.seq},
        }
        if self.rig:
            state["senses"] = self.rig.step(self.tick)
        return state

    def close(self):
        if self.rig:
            self.rig.close()


class Player:
    """A body (a kitchen60 `body` directory) playing in a PlainKitchen, in this process."""

    def __init__(self, world, body_dir, seed=0):
        self.w, self.log = world, []
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            spec = f.name
        world.spec(spec)
        sys.path.insert(0, str(body_dir))
        import robot_core
        robot_core.SPEC_PATHS = (spec,)
        import motor
        self.body = motor.Body()
        os.unlink(spec)
        eye = self.body.ctx.modules.get("eye")
        if eye:
            eye.net = StandInNet(world, seed)
            world.on_frame = [eye.net.shoot]
        aim = self.body.ctx.modules.get("wrist")
        if world.rig and world.rig.wrist and hasattr(aim, "wants"):
            self.draw_on_demand(world.rig.wrist, aim.wants)

    @staticmethod
    def draw_on_demand(cam, wants):
        """Draw a wrist picture only while the body would look at it: drawing costs more than the physics, and an unseen picture changes nothing."""
        draw, (w, h) = cam.shoot, cam.cfg.size
        blank = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.uint16)
        cam.shoot = lambda d, side: draw(d, side) if wants(side) else blank

    def run(self, seconds, watch=None):
        """-> receipt. Stops one second after the hold, like the kitchen's advance to the next task."""
        w, b, act, t0 = self.w, self.body, None, time.time()
        for _ in range(int(seconds / DT)):
            state = w.step(act)
            b.observe(state)
            step = b.loop.tick(state, b.propose)
            b.after_step(step)
            for r in step.get("result") or ():
                self.log.append((w.tick, "result", r))
            for e in b.pop_events():
                self.log.append((w.tick, e["name"], e["payload"]))
            bet = step.get("bet")
            act = bet["act"] if bet else None
            if watch:
                watch(w, state, bet)
            if w.held_at:
                break
        tries = [r for _, k, r in self.log if k == "result" and r.get("role") == "attempt"]
        return {"held": w.held_at is not None, "held_s": w.held_at and round(w.held_at * DT, 1), "first_true_s": w.first_true and round(w.first_true * DT, 1),
                "falls": w.falls, "tries": len(tries), "sim_s": round(w.tick * DT, 1), "wall_s": round(time.time() - t0, 1), "target": w.scene["target"],
                "errors": [p for _, k, p in self.log if k == "body.rung_error"][:2]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--body", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--senses", default="")
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--no-beams", action="store_true", help="blank the eight waist beams")
    ap.add_argument("--log", action="store_true")
    a = ap.parse_args()
    w = PlainKitchen(a.seed, tuple(s for s in a.senses.split(",") if s), beams=not a.no_beams, out_dir=tempfile.mkdtemp(dir="/dev/shm") if a.senses else None)
    p = Player(w, a.body, a.seed)
    out = p.run(a.seconds)
    if a.log:
        for e in p.log:
            print(e, file=sys.stderr)
    print(json.dumps({"seed": a.seed, "senses": a.senses, **out}))
    w.close()


if __name__ == "__main__":
    main()
