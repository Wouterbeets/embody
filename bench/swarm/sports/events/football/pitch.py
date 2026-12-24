"""The football pitch: menagerie G1s, a size 5 ball, a goal, motors with Unitree's limits, and the vector state the policies read.

Two models of the same scene. The judge has every collision hull, self-collision, finger joints and 1 ms steps. The trainer
(fast=True) welds the fingers, keeps only leg-leg self-collision (as capsules) and takes 2.5 ms steps. Scores come from the judge only.
"""
import ctypes
import math
import os
import subprocess
import sys
from pathlib import Path

import mujoco
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kit"))
import g1
from h1 import skip_mesh_trees

# ---- scale: everything a player's height matters for is 1.32 / 1.80 of the adult pitch; the ball is a full size 5 -------------
SCALE = 1.32 / 1.80
GOAL_W, GOAL_H, SPOT, POST = 7.32 * SCALE, 2.44 * SCALE, 11.0 * SCALE, 0.06 * SCALE     # 5.37, 1.79, 8.07 m; post radius 4.4 cm
BALL_R, BALL_M = 0.11, 0.43
DRAG = 0.5 * 1.2 * 0.25 * math.pi * BALL_R ** 2          # N per (m/s)^2, drag coefficient 0.25; no lift from spin

# ---- the robot's motors: Unitree's measured torque-speed curves and rotor inertias, from kit/g1.py -----------------------------
JOINTS = [j.removesuffix("_joint") for j in g1.JOINTS]
MOTORS = np.array([g1.motor(j) for j in g1.JOINTS])          # torque with the motion, against it, full up to, none from, inertia


# ---- the scene --------------------------------------------------------------------------------------------------------------
FLOOR, BODY, BALL, LEGS = 1, 2, 4, 8         # collision bits
TURF = {"solref": [-8000.0, -28.0], "solimp": [0.95, 0.95, 0.001, 0.5, 2], "friction": [0.6, 0.6, 0.003, 0.018, 0.018]}     # ball on turf
SKIN = {"solref": [-100000.0, -75.0], "solimp": [0.95, 0.95, 0.001, 0.5, 2]}                                                    # ball on anything else


CAPSULES = {"ankle_roll_link": ([-0.03, 0, -0.01, 0.10, 0, -0.01], 0.03), "knee_link": ([0.01, 0, -0.05, 0.0, 0, -0.27], 0.045)}   # training only


def add_g1(scene, prefix, pos, yaw, fast, tumble):
    robot = mujoco.MjSpec.from_file(str(g1.fetch() / "g1_with_hands.xml"))
    for x in [*robot.keys, *robot.actuators]:
        robot.delete(x)
    if fast:
        for j in list(robot.joints):
            if "_hand_" in j.name:
                robot.delete(j)
    robot.compiler.fitaabb = True
    for j in robot.joints:
        if j.name.endswith("_joint") and "floating" not in j.name:
            j.armature = g1.motor(j.name)[4]
    for b in robot.bodies:
        for g in list(b.geoms):
            if g.contype == 0 and g.conaffinity == 0:
                if fast:
                    robot.delete(g)
                continue
            if g.type == mujoco.mjtGeom.mjGEOM_SPHERE:                # sole points: floor only, rubber on turf
                g.contype, g.conaffinity, g.friction, g.priority = 0, FLOOR, [1.0, 0.005, 0.0001], 1
            elif fast:
                g.contype, g.conaffinity = 0, BALL
                if tumble and "_hand_" in b.name and "_0" not in b.name:
                    g.conaffinity = 0
                if tumble:                                            # a capsule or box fitted to the link; it may meet the ground
                    g.conaffinity, g.type = g.conaffinity and BALL | FLOOR, mujoco.mjtGeom.mjGEOM_BOX if b.name in ("pelvis", "torso_link") else mujoco.mjtGeom.mjGEOM_CAPSULE
            else:
                g.contype, g.conaffinity = BODY, FLOOR | BODY | BALL
        if b.name.endswith("ankle_roll_link"):       # the menagerie's sole is four points; the ball meets the real foot
            b.add_geom(name=b.name + "_foot", type=mujoco.mjtGeom.mjGEOM_MESH, meshname=b.name, mass=0, density=0, group=3,
                       contype=0, conaffinity=BALL | (0 if fast else BODY))
        if fast and (ends := CAPSULES.get(b.name.split("_", 1)[-1])):
            b.add_geom(name=b.name + "_cap", type=mujoco.mjtGeom.mjGEOM_CAPSULE, fromto=ends[0], size=[ends[1], 0, 0], mass=0,
                       density=0, group=3, contype=LEGS, conaffinity=LEGS)
    for side in ("left", "right"):                   # the real foot's hull overlaps its own shin's
        robot.add_exclude(bodyname1=f"{side}_ankle_roll_link", bodyname2=f"{side}_knee_link")
    frame = scene.worldbody.add_frame(pos=pos, quat=[math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)])
    scene.attach(robot, prefix=prefix, frame=frame)


def build(robots=(("", (0, 0, 0), 0.0),), fast=False, goal=True, dt=None, line_x=SPOT, tumble=False, draw=False):
    """robots: (name prefix, position, yaw). tumble: a fast model whose whole body may hit the ground.
    draw: keep the mesh search trees that rendering may want (three times slower steps). The ball spot is the origin and the goal line is x = line_x."""
    s = mujoco.MjSpec()
    s.option.timestep = dt or (0.0025 if fast else 0.001)
    s.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    s.option.cone = mujoco.mjtCone.mjCONE_PYRAMIDAL if fast else mujoco.mjtCone.mjCONE_ELLIPTIC
    if fast:
        s.option.iterations, s.option.ls_iterations = 4, 8
    G = mujoco.mjtGeom
    s.visual.global_.offwidth, s.visual.global_.offheight = 1920, 1080
    s.visual.headlight.ambient, s.visual.headlight.diffuse = [0.35] * 3, [0.35] * 3
    s.visual.map.shadowscale = 0.5
    s.visual.quality.shadowsize = 4096
    s.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                  rgb1=[0.55, 0.72, 0.9], rgb2=[0.85, 0.92, 0.98], width=256, height=1536)
    s.add_texture(name="grass", type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                  rgb1=[0.20, 0.46, 0.20], rgb2=[0.24, 0.52, 0.23], width=512, height=512)
    mat = s.add_material(name="grass", texrepeat=[0.25, 0.25], texuniform=True)
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "grass"
    s.add_texture(name="ball", type=mujoco.mjtTexture.mjTEXTURE_CUBE, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                  rgb1=[0.97, 0.97, 0.97], rgb2=[0.12, 0.12, 0.14], width=128, height=128)
    mat = s.add_material(name="ball", texrepeat=[1, 1])
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "ball"
    w = s.worldbody
    w.add_light(pos=[0, -4, 9], dir=[0.25, 0.35, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL, diffuse=[0.7] * 3, castshadow=True)
    w.add_geom(name="floor", type=G.mjGEOM_PLANE, size=[0, 0, 0.05], material="grass", contype=FLOOR, conaffinity=0, friction=[1, 0.005, 0.0001])
    for name, pos, yaw in robots:
        add_g1(s, name, pos, yaw, fast, tumble)
    b = w.add_body(name="ball", pos=[0, 0, BALL_R])
    b.add_freejoint(name="ball")
    i = 2 / 3 * BALL_M * BALL_R ** 2                                    # a thin shell
    b.mass, b.inertia, b.ipos, b.iquat, b.explicitinertial = BALL_M, [i, i, i], [0, 0, 0], [1, 0, 0, 0], True
    b.add_geom(name="ball", type=G.mjGEOM_SPHERE, size=[BALL_R, 0, 0], material="ball", contype=BALL, conaffinity=0, priority=2, condim=4,
               friction=[0.5, 0.003, 0.0001], solref=SKIN["solref"], solimp=SKIN["solimp"])
    p = s.add_pair(name="turf", geomname1="floor", geomname2="ball", condim=6)
    p.friction, p.solref, p.solimp = TURF["friction"], TURF["solref"], TURF["solimp"]
    if goal:
        y, z, bits = GOAL_W / 2 + POST, GOAL_H + POST, dict(contype=FLOOR, conaffinity=BALL, rgba=[1, 1, 1, 1])
        for n, side in (("post_l", 1), ("post_r", -1)):
            w.add_geom(name=n, type=G.mjGEOM_CAPSULE, fromto=[line_x, side * y, 0, line_x, side * y, z], size=[POST, 0, 0], **bits)
        w.add_geom(name="bar", type=G.mjGEOM_CAPSULE, fromto=[line_x, -y, z, line_x, y, z], size=[POST, 0, 0], **bits)
        if not fast:
            quiet = dict(contype=0, conaffinity=0)
            line = lambda n, x0, x1, y0, y1: w.add_geom(name=n, type=G.mjGEOM_BOX, pos=[(x0 + x1) / 2, (y0 + y1) / 2, 0.0005],
                                                        size=[abs(x1 - x0) / 2, abs(y1 - y0) / 2, 0.001], rgba=[1, 1, 1, 0.9], **quiet)
            line("goal_line", line_x - 0.04, line_x + 0.04, -9, 9)
            line("box_l", line_x - 4.0, line_x, 6.6, 6.68); line("box_r", line_x - 4.0, line_x, -6.68, -6.6)
            line("box_f", line_x - 4.08, line_x - 4.0, -6.68, 6.68)
            net = dict(rgba=[1, 1, 1, 0.35], size=[0.006, 0, 0], **quiet)
            back = line_x + 1.3
            for k in np.arange(-y, y + 0.01, 0.2):
                w.add_geom(type=G.mjGEOM_CAPSULE, fromto=[back, k, 0, back - 0.5, k, z], **net)
                w.add_geom(type=G.mjGEOM_CAPSULE, fromto=[line_x, k, z, back - 0.5, k, z], **net)
            for k in np.arange(0, z, 0.2):
                w.add_geom(type=G.mjGEOM_CAPSULE, fromto=[back - 0.5 * k / z, -y, k, back - 0.5 * k / z, y, k], **net)
                for side in (-y, y):
                    w.add_geom(type=G.mjGEOM_CAPSULE, fromto=[line_x, side, k, back - 0.5 * k / z, side, k], **net)
    m = s.compile()
    if fast:
        m.dof_frictionloss[:] = 0                    # advance.c applies it
    if not draw:
        skip_mesh_trees(m)
    return m


# ---- vector state of one robot in each of k worlds ----------------------------------------------------------------------------
class Robot:
    def __init__(self, m, datas, prefix=""):
        self.m, self.d, self.k, self.prefix = m, datas, len(datas), prefix
        jid = [m.joint(f"{prefix}{j}_joint").id for j in JOINTS]
        self.qa, self.va = m.jnt_qposadr[jid], m.jnt_dofadr[jid]
        self.pelvis = m.body(prefix + "pelvis").id
        free = m.body_jntadr[self.pelvis]
        self.q0, self.v0 = m.jnt_qposadr[free], m.jnt_dofadr[free]
        self.lo, self.hi = m.jnt_range[jid].T
        self.feet = [m.body(f"{prefix}{s}_ankle_roll_link").id for s in ("left", "right")]
        self.hands = [m.body(f"{prefix}{s}_wrist_yaw_link").id for s in ("left", "right")]
        self.mine = m.body_rootid[m.geom_bodyid] == m.body_rootid[self.pelvis]
        k = self.k
        self.pos, self.quat, self.v, self.w = np.zeros((k, 3)), np.zeros((k, 4)), np.zeros((k, 3)), np.zeros((k, 3))
        self.q, self.dq, self.R = np.zeros((k, 29)), np.zeros((k, 29)), np.zeros((k, 3, 3))
        self.foot, self.hand = np.zeros((k, 2, 3)), np.zeros((k, 2, 3))

    def read(self):
        for i, d in enumerate(self.d):
            self.read_one(i, d)

    def read_one(self, i, d):
        p, v = d.qpos, d.qvel
        self.pos[i], self.quat[i] = p[self.q0:self.q0 + 3], p[self.q0 + 3:self.q0 + 7]
        self.v[i], self.w[i] = v[self.v0:self.v0 + 3], v[self.v0 + 3:self.v0 + 6]
        self.q[i], self.dq[i] = p[self.qa], v[self.va]
        self.R[i] = d.xmat[self.pelvis].reshape(3, 3)
        self.foot[i], self.hand[i] = d.xpos[self.feet], d.xpos[self.hands]

    def yaw(self):
        return np.arctan2(self.R[:, 1, 0], self.R[:, 0, 0])

    def put(self, i, d, pos, yaw, q):
        d.qpos[self.q0:self.q0 + 7] = [*pos, math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]
        d.qpos[self.qa] = q


# ---- physics between two decisions, in C ------------------------------------------------------------------------------------------
FOOT, LIMB, FRAME = 1, 2, 4            # who touched the ball; a second robot's bits are shifted by 3


def _library():
    src, inc = Path(__file__).with_name("advance.c"), Path(mujoco.__file__).parent
    so = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / f"football-advance-{mujoco.__version__}-{int(src.stat().st_mtime)}.so"
    if not so.exists():
        so.parent.mkdir(parents=True, exist_ok=True)
        tmp = so.with_suffix(f".{os.getpid()}")
        lib = next(inc.glob("libmujoco.so*"))
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", f"-I{inc / 'include'}", str(src), "-o", str(tmp), str(lib), f"-Wl,-rpath,{inc}", "-lm"], check=True)
        tmp.replace(so)
    return ctypes.CDLL(str(so))


class _Rig(ctypes.Structure):
    _fields_ = [(n, ctypes.c_int) for n in ("n", "ball_v", "ball_q", "ball_geom")] + \
               [(n, ctypes.c_void_p) for n in ("qa", "va", "kp", "kd", "y1", "y2", "x1", "x2", "tag")] + \
               [(n, ctypes.c_double) for n in ("drag", "net_x", "dry", "near")]


class Physics:
    """advance(targets) runs the servos of all robots in every world for one decision (20 ms)."""

    def __init__(self, m, datas, robots, kp, kd, line_x=SPOT):
        self.m, self.d, self.k = m, datas, len(datas)
        self.steps = round(0.02 / m.opt.timestep)
        names = [m.joint(j).name for j in range(m.njnt)]
        hand = [[j for j, n in enumerate(names) if n.startswith((r.prefix + "left_hand", r.prefix + "right_hand"))] for r in robots]
        self.fingers = [len(h) for h in hand]
        cat = lambda own, finger: np.concatenate([np.r_[own, np.full(f, finger)] for f in self.fingers]).astype(np.float64)
        self.a = {"qa": np.concatenate([np.r_[r.qa, m.jnt_qposadr[h]] for r, h in zip(robots, hand)]).astype(np.int32),
                  "va": np.concatenate([np.r_[r.va, m.jnt_dofadr[h]] for r, h in zip(robots, hand)]).astype(np.int32),
                  "kp": cat(kp, 1.5), "kd": cat(kd, 0.15), **{n: np.concatenate([np.r_[MOTORS[:, c], [g1.motor(names[j])[c] for j in h]] for h in hand]) for c, n in enumerate(("y1", "y2", "x1", "x2"))}}
        ball = m.geom("ball").id
        tag = np.zeros(m.ngeom, np.int32)
        for n, r in enumerate(robots):
            for g in np.flatnonzero(r.mine):
                tag[g] = (FOOT if "ankle" in m.body(m.geom_bodyid[g]).name else LIMB) << 3 * n
        for g in range(m.ngeom):
            if m.geom(g).name in ("post_l", "post_r", "bar"):
                tag[g] = FRAME
        self.a["tag"] = tag
        j = m.body_jntadr[m.body("ball").id]
        self.bq, self.bv = int(m.jnt_qposadr[j]), int(m.jnt_dofadr[j])
        self.rig = _Rig(len(self.a["qa"]), self.bv, self.bq, ball, *(self.a[f].ctypes.data for f in ("qa", "va", "kp", "kd", "y1", "y2", "x1", "x2", "tag")),
                        DRAG, line_x + 0.9, *((0.0, 0.0) if m.dof_frictionloss.any() else (0.3, 1.2)))
        self.ptr = (ctypes.c_void_p * self.k)(*(d._address for d in datas))
        self.touch, self.peak = np.zeros(self.k, np.int32), np.zeros((self.k, self.rig.n))
        self.lib = _library()
        self.ball, self.ball_v = np.zeros((self.k, 3)), np.zeros((self.k, 3))

    def advance(self, *targets, steps=None):
        """targets: one (k, 29) array per robot."""
        t = np.concatenate([np.concatenate([q, np.zeros((self.k, f))], 1) for q, f in zip(targets, self.fingers)], 1)
        self.lib.advance(ctypes.c_void_p(self.m._address), self.ptr, self.k, steps or self.steps, ctypes.byref(self.rig), t.ctypes.data_as(ctypes.c_void_p),
                         self.touch.ctypes.data_as(ctypes.c_void_p), self.peak.ctypes.data_as(ctypes.c_void_p))

    def read(self):
        for i, d in enumerate(self.d):
            self.ball[i], self.ball_v[i] = d.qpos[self.bq:self.bq + 3], d.qvel[self.bv:self.bv + 3]
