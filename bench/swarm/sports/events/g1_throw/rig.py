"""Unitree G1 with Dex3 hands, a ball or a light javelin held by finger contact, and nothing else.

Model: mujoco_menagerie g1_with_hands.xml, pinned in setup.sh. Motors are torque motors with the envelope Unitree
publishes (unitree_rl_lab/unitree_actuators.py and g1_29dof_with_hand_rev_1_0.urdf): full torque up to speed X1, then
falling to zero at X2 in the direction of motion. No weld, no actuator on the object. Air acts on the object only:
sphere drag (Cd 0.5) for the ball, strip theory plus a small tail fin for the javelin.
"""
import ctypes
import math
import os
import re
import subprocess
from pathlib import Path

import mujoco
import numpy as np

XML = Path(os.environ.get("G1_XML", Path.home() / "men/unitree_g1/g1_with_hands.xml"))
DT = float(os.environ.get("THROW_DT", 0.001))   # 0.001 is the event; the search may use 0.002 to look around
ARM = ["shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow", "wrist_roll", "wrist_pitch", "wrist_yaw"]
LEG = ["hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll"]
FINGERS = ["thumb_0", "thumb_1", "thumb_2", "middle_0", "middle_1", "index_0", "index_1"]
#            torque, X1, X2, armature, kp, kd
MOTOR = {"hip_pitch": (71, 22.6, 32, .01018, 400, 8), "hip_yaw": (71, 22.6, 32, .01018, 300, 6),
         "hip_roll": (111, 14.5, 20, .0251, 400, 8), "knee": (111, 14.5, 20, .0251, 500, 10),
         "ankle_pitch": (35, 24, 30, .00722, 240, 5), "ankle_roll": (35, 24, 30, .00722, 160, 3.4),
         "waist_yaw": (71, 22.6, 32, .01018, 200, 5), "waist_roll": (35, 24, 30, .00722, 200, 4),
         "waist_pitch": (35, 24, 30, .00722, 200, 4),
         "shoulder": (24.8, 30.9, 37, .00361, 100, 2), "elbow": (24.8, 30.9, 37, .00361, 100, 2),
         "wrist_roll": (24.8, 30.9, 37, .00361, 60, 1), "wrist": (4.8, 15.3, 22, .00425, 30, .5),
         "thumb_0": (2.45, 1.57, 3.14, .0005, 8, .06), "hand": (1.4, 6, 12, .0005, 8, .06)}  # finger inertia is the shared kit's guess (kit/g1.py)
BALL = dict(mass=0.058, radius=0.0335)             # tennis ball
JAVELIN = dict(mass=0.300, radius=0.0125, half=0.345, fin=0.004)  # 300 g, 69 cm, 40 cm2 of fin


def motor(name):
    for k, v in MOTOR.items():
        if k in name:
            return v
    raise KeyError(name)


def build(obj="ball", friction=0.9):
    s = mujoco.MjSpec.from_file(str(XML))
    for k in list(s.keys):
        s.delete(k)
    for a in list(s.actuators):
        s.delete(a)
    s.option.timestep = DT
    # a thin shaft spins fast about its axis; without the gyroscopic terms in the integrator 8% of its throws blow up
    s.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST if obj == "ball" else mujoco.mjtIntegrator.mjINT_IMPLICIT
    s.option.cone = mujoco.mjtCone.mjCONE_ELLIPTIC
    s.option.impratio = 10
    s.option.iterations, s.option.ls_iterations = 30, 20
    s.visual.headlight.ambient, s.visual.headlight.diffuse, s.stat.extent = [.4] * 3, [.45] * 3, 12
    s.visual.global_.offwidth, s.visual.global_.offheight = 960, 540
    s.worldbody.add_light(pos=[0, 0, 6], dir=[0, 0, -1], type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL)
    s.add_texture(name="grass", type=mujoco.mjtTexture.mjTEXTURE_2D, builtin=mujoco.mjtBuiltin.mjBUILTIN_CHECKER,
                  rgb1=[.32, .45, .30], rgb2=[.36, .50, .33], width=256, height=256)
    s.add_texture(name="sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
                  rgb1=[.55, .72, .88], rgb2=[.92, .95, .98], width=128, height=768)
    mat = s.add_material(name="grass", texrepeat=[1, 1], texuniform=True)
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "grass"
    s.worldbody.add_geom(name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[60, 60, 1], material="grass",
                         friction=[1, .005, .0001], condim=3)
    b = s.worldbody.add_body(name="obj", pos=[0, 0, 3])
    b.add_freejoint()
    common = dict(name="obj", friction=[friction, .005, .0001], condim=4, rgba=[.85, .95, .15, 1],
                  priority=1, solref=[.004, 1])
    if obj == "ball":
        g = b.add_geom(type=mujoco.mjtGeom.mjGEOM_SPHERE, size=[BALL["radius"], 0, 0], mass=BALL["mass"], **common)
    else:
        g = b.add_geom(type=mujoco.mjtGeom.mjGEOM_CAPSULE, size=[JAVELIN["radius"], JAVELIN["half"], 0],
                       mass=JAVELIN["mass"], **common)
        for r in (0, 90):  # the fins are drawn, not solid; their force is in G1.air
            a = math.radians(r) / 2
            b.add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, size=[.028, .001, .035], pos=[0, 0, -JAVELIN["half"] + .035],
                       quat=[math.cos(a), 0, 0, math.sin(a)], contype=0, conaffinity=0, mass=0, rgba=[.9, .3, .2, 1])
    for j in s.joints:
        if j.type == mujoco.mjtJoint.mjJNT_HINGE:
            j.armature = motor(j.name)[3]
            a = s.add_actuator(name=j.name, target=j.name, trntype=mujoco.mjtTrn.mjTRN_JOINT)
            a.gainprm[0] = 1
    return s.compile()


def compile_c():
    """throw.c against the pip package's own libmujoco; its struct becomes a ctypes class of the same layout."""
    src, pkg = Path(__file__).with_name("throw.c"), Path(mujoco.__file__).parent
    lib = Path(os.environ.get("TMPDIR", "/tmp")) / f"g1_throw_{src.stat().st_mtime_ns}.so"
    if not lib.exists():
        tmp = lib.with_suffix(f".{os.getpid()}")
        subprocess.run(["gcc", "-O3", "-march=native", "-shared", "-fPIC", str(src), "-o", str(tmp), f"-I{pkg}/include",
                        f"-L{pkg}", f"-l:libmujoco.so.{mujoco.__version__}", f"-Wl,-rpath,{pkg}", "-lm"], check=True)
        tmp.rename(lib)
    text = re.sub(r"//.*", "", src.read_text())
    body = re.search(r"typedef struct \{(.*?)\} Ctx;", text, re.S).group(1)
    fields = []
    for kind, names in re.findall(r"(int|double) ([^;]+);", body):
        for n in names.split(","):
            n, *sizes = re.findall(r"\w+", n)
            t = ctypes.c_int if kind == "int" else ctypes.c_double
            for size in reversed(sizes):
                t = t * (43 if size == "NU" else int(size))
            fields.append((n, t))
    L = ctypes.CDLL(str(lib))
    L.hand_state.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    L.servo.argtypes = [ctypes.c_void_p] * 4
    L.run.argtypes = [ctypes.c_void_p] * 4 + [ctypes.c_int, ctypes.c_double, ctypes.c_double]
    return L, type("Ctx", (ctypes.Structure,), {"_fields_": fields})


LIB, Ctx = compile_c()


class G1:
    """Joint targets in, torques out. `self.names` gives the 43 motor names in order."""

    def __init__(self, obj="ball"):
        self.kind = obj
        self.m = m = build(obj)
        self.d = mujoco.MjData(m)
        self.c = Ctx()
        self.names = [m.actuator(i).name.replace("_joint", "") for i in range(m.nu)]
        self.ix = {n: i for i, n in enumerate(self.names)}
        P = np.array([motor(n) for n in self.names], float)
        self.tau, self.x1, self.x2, _, self.kp, self.kd = P.T.copy()
        self.lo, self.hi = m.jnt_range[m.actuator_trnid[:, 0]].T.copy()
        self.qa = m.jnt_qposadr[m.actuator_trnid[:, 0]]
        self.va = m.jnt_dofadr[m.actuator_trnid[:, 0]]
        assert (np.diff(self.qa) == 1).all() and (np.diff(self.va) == 1).all()
        self.oj = m.body("obj").jntadr[0]
        self.oq, self.ov = m.jnt_qposadr[self.oj], m.jnt_dofadr[self.oj]
        self.q0, self.v0 = self.qa[0], self.va[0]
        self.root = m.jnt_qposadr[m.body("pelvis").jntadr[0]]
        self.floor, self.obj = m.geom("floor").id, m.geom("obj").id
        self.foot_body = [m.body(f"{s}_ankle_roll_link").id for s in ("left", "right")]
        self.palm = m.body("right_wrist_yaw_link").id
        self.feet = [g for g in range(m.ngeom) if m.geom_bodyid[g] in self.foot_body and m.geom_contype[g]]
        self.obj_body = m.body("obj").id
        self.mass0, self.inertia0, self.fric0 = m.body_mass.copy(), m.body_inertia.copy(), m.geom_friction.copy()
        self.tau0 = self.tau.copy()
        c, o = self.c, BALL if obj == "ball" else JAVELIN
        for k in ("q0", "v0", "root", "oq", "ov", "palm", "obj_body", "floor"):
            setattr(c, k, int(getattr(self, k)))
        c.obj_geom, c.nfeet, c.foot_body[:] = self.obj, len(self.feet), self.foot_body
        c.feet[:len(self.feet)] = self.feet
        c.javelin, c.mass, c.radius, c.half, c.fin = obj == "javelin", o["mass"], o["radius"], o.get("half", 0), o.get("fin", 0)
        for k in ("kp", "kd", "x1", "x2"):
            getattr(c, k)[:] = getattr(self, k)
        self.strength(self.tau0)
        c.dt = DT

    def strength(self, tau):
        self.tau = np.array(tau)
        self.c.tau[:] = self.tau

    def step(self, target):
        """One servo step towards 43 joint targets."""
        LIB.servo(ctypes.byref(self.c), self.m._address, self.d._address, np.ascontiguousarray(target, float).ctypes.data)
