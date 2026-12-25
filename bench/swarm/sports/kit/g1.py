"""Unitree G1 with Dex3 hands for our own sports events: model builder, 500 Hz servo in C, batched bodies, running policy.

    from g1 import G1                       # G1(count, seed).step(action), .obs(): drop-in for kit/ppo.py
    m = build(arena="<geom .../>")          # any MJCF for the world body; names starting with "prop" are reported as touched

The robot is MuJoCo Menagerie's `g1_with_hands.xml` (pinned; masses, limits and link shapes untouched). What we add:
- **Motors**: PD at 500 Hz, torque cut by Unitree's *measured* torque-speed curves (unitree_rl_lab, unitree_actuators.py) and
  each motor's own reflected inertia from the same file. Past the no-load speed a motor gives nothing, neither drive nor brake.
- **Shoes on a track**: foot friction 1.0 (menagerie has 0.6). The ground is an infinitely deep plane.
`train=True` welds the fingers, replaces link meshes by fitted capsules and boxes, keeps self-contact only between
hands and trunk or legs and between the legs, drops the 0.3 N m joint friction and steps at 4 ms.
Judge with `train=False`: real link shapes, self-contact, moving fingers, 2 ms.
"""
import ctypes
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

from h1 import skip_mesh_trees

HERE = Path(__file__).resolve().parent
MENAGERIE = Path(os.environ.get("MENAGERIE", Path.home() / "mujoco_menagerie"))
PIN = "0b8773ab17a2472e819ac366cd9f73d4df352435"
DT = 0.02

LEG = ["hip_pitch", "hip_roll", "hip_yaw", "knee", "ankle_pitch", "ankle_roll"]
ARM = ["shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow", "wrist_roll", "wrist_pitch", "wrist_yaw"]
HAND = ["thumb_0", "thumb_1", "thumb_2", "middle_0", "middle_1", "index_0", "index_1"]
JOINTS = [f"{s}_{j}_joint" for s in ("left", "right") for j in LEG] + [f"waist_{j}_joint" for j in ("yaw", "roll", "pitch")] + \
         [f"{s}_{j}_joint" for s in ("left", "right") for j in ARM]
FINGERS = [f"{s}_hand_{j}_joint" for s in ("left", "right") for j in HAND]
N = 29
MIRROR = np.array([*range(6, 12), *range(6), 12, 13, 14, *range(22, 29), *range(15, 22)])
FLIP = np.array([-1.0 if i in (1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28) else 1.0 for i in range(N)])

# motor: torque with the motion Y1, against it Y2 (N m), full torque up to X1, none at X2 (rad/s), reflected inertia (kg m2)
M14 = (71.0, 83.3, 22.63, 35.52, 0.01017752)
M22 = (111.0, 131.0, 14.5, 22.7, 0.025101925)
M20 = (24.8, 31.9, 30.86, 40.13, 0.003609725)
M20x2 = (49.6, 63.8, 30.86, 40.13, 0.00721945)     # ankles, waist roll and pitch: two motors on one linkage
M10 = (4.8, 8.6, 15.3, 24.76, 0.00425)             # wrist pitch and yaw
MF = (1.4, 1.4, 12.0, 20.0, 0.0005)                # Dex3 finger: torque from its URDF, speed and inertia are guesses
MOTOR = {"hip_pitch": M14, "hip_roll": M22, "hip_yaw": M14, "knee": M22, "ankle": M20x2, "waist_yaw": M14, "waist": M20x2,
         "shoulder": M20, "elbow": M20, "wrist_roll": M20, "wrist": M10, "hand_thumb_0": (2.45, 2.45, 12.0, 20.0, 0.0005), "hand": MF}


def motor(joint):
    return next(v for k, v in MOTOR.items() if k in joint)


def fetch():
    if not (MENAGERIE / "unitree_g1").is_dir():
        run = lambda *a: subprocess.run(["git", *a], check=True)
        run("clone", "-q", "--filter=blob:none", "--no-checkout", "https://github.com/google-deepmind/mujoco_menagerie.git", str(MENAGERIE))
        run("-C", str(MENAGERIE), "sparse-checkout", "set", "unitree_g1")
        run("-C", str(MENAGERIE), "checkout", "-q", PIN)
    return MENAGERIE / "unitree_g1"


def build(arena="", train=False, fingers=None, friction=1.0, dt=None, asset="", offscreen=(1280, 720), extra="", exact=False):
    """MjModel of the robot on flat ground. arena, asset: MJCF snippets for <worldbody> and <asset>; extra: top-level elements.
    exact: the training model also gets the real shapes of pelvis on hips and trunk on upper arms, where a fast runner touches itself."""
    src = fetch()
    fingers = (not train) if fingers is None else fingers
    root = ET.parse(src / "g1_with_hands.xml").getroot()
    root.find("compiler").set("meshdir", str(src / "assets"))
    if train:
        root.find("default/default/joint").set("frictionloss", "0")        # 29 solver rows for 0.3 N m
    for tag in ("actuator", "sensor", "keyframe"):
        for e in root.findall(tag):
            root.remove(e)
    names = JOINTS + (FINGERS if fingers else [])
    for body in root.iter("body"):
        for j in body.findall("joint"):
            if j.get("name") in FINGERS and not fingers:
                body.remove(j)
            else:
                j.set("armature", str(motor(j.get("name"))[4]))
        for g in list(body.findall("geom")):
            kind = g.get("class")
            if kind == "foot":
                g.set("friction", f"{friction} 0.005 0.0001")
            if train and kind == "visual":
                body.remove(g)
            elif train and kind == "collision":
                g.set("type", "box" if body.get("name") in ("pelvis", "torso_link") else "capsule")
                g.set("group", "3")
    if train and not fingers:
        weld_hands(root, src)
    if train:                      # bits: 1 ground, 2 robot on ground, 4 hands and forearms on trunk and legs, 8 left leg on right leg
        for body in root.iter("body"):
            n = body.get("name")
            arm, leg = "elbow" in n or "wrist" in n, "hip_yaw" in n or "knee" in n or "ankle" in n
            for g in body.findall("geom"):
                g.set("contype", str(2 + 4 * arm + 8 * (leg and "left" in n)))
                g.set("conaffinity", str(1 + 4 * (leg or "hip" in n or n in ("pelvis", "torso_link")) + 8 * (leg and "right" in n)))
        for body in root.iter("body") if exact else ():
            n = body.get("name")
            bits = {"pelvis": (16, 0), "torso_link": (32, 0)}.get(n) or ((0, 16) if "hip_roll" in n else (0, 32) if "shoulder_yaw" in n else None)
            for g in body.findall("geom") if bits else ():
                if g.get("mesh"):
                    shape = {k: v for k, v in g.attrib.items() if k in ("class", "mesh", "pos", "quat", "group")}
                    ET.SubElement(body, "geom", {**shape, "type": "mesh", "contype": str(bits[0]), "conaffinity": str(bits[1])})
    opt = root.find("option")
    opt.attrib.clear()
    opt.set("timestep", str(dt or (0.004 if train else 0.002)))
    opt.set("integrator", "Euler" if train else "implicitfast")
    if train:
        opt.set("iterations", "4"); opt.set("ls_iterations", "8")
        ET.SubElement(opt, "flag", eulerdamp="disable")
    act = ET.SubElement(root, "actuator")
    for n in names:
        ET.SubElement(act, "motor", name=n, joint=n)
    con = "contype='1' conaffinity='2'" if train else ""
    sky = """<texture type="skybox" builtin="gradient" rgb1=".55 .7 .85" rgb2=".9 .93 .96" width="256" height="1536"/>
      <texture type="2d" name="track" builtin="checker" rgb1=".62 .27 .2" rgb2=".58 .24 .18" width="200" height="200"/>
      <material name="track" texture="track" texuniform="true" texrepeat="1 1"/>"""
    parts = f"""<x><asset>{sky}{asset}</asset><visual><global offwidth="{offscreen[0]}" offheight="{offscreen[1]}"/>
      <headlight diffuse=".45 .45 .45" ambient=".35 .35 .35" specular="0 0 0"/><map zfar="60"/></visual>
      <worldbody><light pos="0 0 6" dir=".3 .2 -1" directional="true" diffuse=".5 .5 .5"/>
      <geom name="floor" type="plane" size="0 0 .05" material="track" {con}/>{arena}</worldbody>{extra}</x>"""
    root.extend(ET.fromstring(parts))
    return mujoco.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))


def weld_hands(root, src):
    """Fold the finger bodies' mass and inertia into the wrists: 14 bodies fewer to simulate."""
    m = mujoco.MjModel.from_xml_path(str(src / "g1_with_hands.xml"))
    d = mujoco.MjData(m)
    mujoco.mj_kinematics(m, d)
    for body in list(root.iter("body")):
        if not body.get("name").endswith("wrist_yaw_link"):
            continue
        w = m.body(body.get("name")).id
        ids = [b for b in range(m.nbody) if b == w or "_hand_" in m.body(b).name and m.body(b).name[0] == m.body(w).name[0]]
        mass, R = m.body_mass[ids], d.xmat[w].reshape(3, 3)
        com = [R.T @ (d.xpos[b] + d.xmat[b].reshape(3, 3) @ m.body_ipos[b] - d.xpos[w]) for b in ids]
        c = mass @ np.array(com) / mass.sum()
        I = np.zeros((3, 3))
        for b, p, mb in zip(ids, com, mass):
            q = np.zeros(9)
            mujoco.mju_quat2Mat(q, m.body_iquat[b])
            A = R.T @ d.xmat[b].reshape(3, 3) @ q.reshape(3, 3)
            r = p - c
            I += A @ np.diag(m.body_inertia[b]) @ A.T + mb * (r @ r * np.eye(3) - np.outer(r, r))
        for e in body.findall("inertial"):
            body.remove(e)
        f = lambda v: " ".join(f"{x:.8g}" for x in v)
        ET.SubElement(body, "inertial", pos=f(c), mass=f([mass.sum()]), fullinertia=f([I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2]]))
        for b in ids[1:]:                                                     # the fingers keep their shape, as capsules
            q = np.zeros(4)
            mujoco.mju_mat2Quat(q, (R.T @ d.xmat[b].reshape(3, 3)).ravel())
            ET.SubElement(body, "geom", {"class": "collision", "type": "capsule", "group": "3", "mesh": m.body(b).name,
                                         "pos": f(R.T @ (d.xpos[b] - d.xpos[w])), "quat": f(q)})
        for child in body.findall("body"):
            body.remove(child)


def library():
    """Compile g1_step.c once, against the MuJoCo that Python has loaded."""
    pkg = Path(mujoco.__file__).parent
    so = Path(os.environ.get("G1_CACHE", Path.home() / ".cache")) / f"g1_step-{mujoco.__version__}.so"
    src = HERE / "g1_step.c"
    if not so.exists() or so.stat().st_mtime < src.stat().st_mtime:
        so.parent.mkdir(parents=True, exist_ok=True)
        tmp = so.with_suffix(f".{os.getpid()}")
        lib = next(pkg.glob("libmujoco.so*"))
        subprocess.run(["gcc", "-O3", "-march=native", "-shared", "-fPIC", "-o", str(tmp), str(src), f"-I{pkg / 'include'}",
                        str(lib), f"-Wl,-rpath,{pkg}", "-lm"], check=True)
        tmp.replace(so)
    return ctypes.CDLL(str(so))


def ptr(a):
    return a.ctypes.data_as(ctypes.c_void_p)


class Stepper:
    """The servo and the physics for a list of (model, data) pairs that share one joint layout."""

    def __init__(self, models, datas):
        self.ms, self.ds, self.k = models, datas, len(datas)
        m = models[0]
        for x in {id(x): x for x in models}.values():
            if x.nbvh:
                skip_mesh_trees(x)
        self.nu, self.lib = m.nu, library()
        names = [m.actuator(i).name for i in range(m.nu)]
        self.qa = np.array([m.joint(n).qposadr[0] for n in names], np.int32)
        self.va = np.array([m.joint(n).dofadr[0] for n in names], np.int32)
        self.act = np.arange(m.nu, dtype=np.int32)
        self.y1, self.y2, self.x1, self.x2, _ = np.array([motor(n) for n in names]).T.copy()
        self.lo, self.hi = np.array([m.joint(n).range for n in names]).T.copy()
        self.kp, self.kd = np.full(m.nu, 1.5), np.full(m.nu, 0.1)
        self.strength = np.ones(self.k)
        self.out = np.zeros((self.k, 18))
        self.cls = np.zeros(m.ngeom, np.int32)
        root = m.body("pelvis").id
        for g in range(m.ngeom):
            body, name = m.body(m.geom_bodyid[g]).name, m.geom(g).name
            if not (m.geom_contype[g] or m.geom_conaffinity[g]):
                continue
            if m.body_rootid[m.geom_bodyid[g]] == root:
                self.cls[g] = 1 if body == "left_ankle_roll_link" else 2 if body == "right_ankle_roll_link" else 3
            elif name.startswith("prop") or body.startswith("prop"):
                digits = "".join(c for c in (name if name.startswith("prop") else body)[4:6] if c.isdigit())
                self.cls[g] = 5 + int(digits or 0)
            else:
                self.cls[g] = 4
        self.pm = (ctypes.c_void_p * self.k)(*[x._address for x in models])
        self.pd = (ctypes.c_void_p * self.k)(*[x._address for x in datas])

    def step(self, target, nsub, ff=None):
        """target (k, nu): joint angles in actuator order; ff: extra joint torque, inside the same motor limits."""
        t = np.ascontiguousarray(target, float)
        f = None if ff is None else np.ascontiguousarray(ff, float)
        self.lib.g1_step(self.k, self.pm, self.pd, nsub, self.nu, ptr(self.qa), ptr(self.va), ptr(self.act), ptr(t), ptr(self.kp),
                         ptr(self.kd), ptr(self.y1), ptr(self.y2), ptr(self.x1), ptr(self.x2), ptr(self.strength), ptr(self.cls),
                         ptr(self.out), None if f is None else ptr(f))
        return self.out


def running_policy():
    """The 8.5 m/s velocity policy from bench/kitchen42/runs/10-merged-body, trimmed to its 103 real inputs and 30 real outputs."""
    z = np.load(HERE / "g1_run.npz")
    return {k: z[k] for k in z.files}


RUN = running_policy()
Q0, SCALE, KP, KD, GAIN = (RUN[k] for k in ("q0", "scale", "kp", "kd", "gain"))
HEAD_FLIP = np.array([-1, 1, -1, 1, -1, 1, 1, -1, -1, 1, -1, 1, 1, -1, -1, 1.0])


class G1:
    """Batch of G1s with the running policy's senses and actions. Subclass for an event: see `Hooks` below.

    act (k, 30): 29 joint offsets in the canonical (mirrored) frame and a cadence change. cmd (k, 3): vx, vy, yaw rate wanted.
    """

    HORIZON, EXTRA = 1000, 0
    HIDDEN, CRITIC, FREEZE_NORM = (512, 256, 128), (256, 256, 128), True        # read by kit/ppo.py
    FRICTION, MASS, STRENGTH = (0.8, 1.1), (-1.0, 1.0), (0.95, 1.05)     # drawn per body: shoe grip, kg on the torso, motor strength
    NOISE = 0.02
    CLOCK = True                                       # the half-stride mirror; events without a gait set it False
    ARENA = ASSET = EXTRA_XML = ""
    EXACT = False                                      # see build(exact)
    MODELS = 8                                         # different robots per process while training

    def __init__(self, count=1, seed=0, train=True, dt=None, vary=True):
        self.k, self.rng, self.train = count, np.random.default_rng(seed), train
        kinds = min(self.MODELS, count)
        base = [build(self.ARENA, train, friction=self.grip() if vary else 1.0, dt=dt, asset=self.ASSET, extra=self.EXTRA_XML, exact=self.EXACT)
                for _ in range(kinds)]
        for m in base:
            t = m.body("torso_link").id
            m.body_mass[t] += self.rng.uniform(*self.MASS) if vary else 0
            mujoco.mj_setConst(m, mujoco.MjData(m))
        self.ms = [base[i % kinds] for i in range(count)]
        self.m = m = self.ms[0]
        self.d = [mujoco.MjData(x) for x in self.ms]
        self.nsub = round(DT / m.opt.timestep)
        self.servo = s = Stepper(self.ms, self.d)
        if vary:
            s.strength[:] = self.rng.uniform(*self.STRENGTH, count)
        s.kp[:N], s.kd[:N] = KP, KD
        self.qa, self.va, self.lo, self.hi = s.qa[:N], s.va[:N], s.lo[:N], s.hi[:N]
        k = count
        self.nact, self.nobs = N + 1, 103 + self.EXTRA
        self.qpos, self.qvel, self.R = np.zeros((k, m.nq)), np.zeros((k, m.nv)), np.zeros((k, 3, 3))
        self.info = s.out                              # what g1_step.c reports, see there
        self.foot_id = [m.body(f"{x}_ankle_roll_link").id for x in ("left", "right")]
        self.feet = np.zeros((k, 2, 3))
        self.last, self.prev, self.target = np.zeros((k, N)), np.zeros((k, N)), np.zeros((k, m.nu))
        self.phase, self.rate, self.t, self.cmd = np.zeros(k), np.ones(k), np.zeros(k, int), np.zeros((k, 3))
        self.setup()
        for i in range(k):
            self.reset(i)

    # ---- Hooks -------------------------------------------------------------------------------------------
    def setup(self): ...
    def reset_state(self, i): ...
    def command(self): ...                                # set self.cmd from the state, before every decision
    def extra_obs(self): return np.zeros((self.k, 0))
    def mirror_extra(self, extra): return extra
    def after_step(self): ...
    def reward(self): return np.zeros(self.k), self.fallen(), {"official": np.zeros(self.k)}

    # ---- body --------------------------------------------------------------------------------------------
    def grip(self):
        return self.rng.uniform(*self.FRICTION)

    def fallen(self):
        return (self.qpos[:, 2] < 0.45) | (self.R[:, 2, 2] < 0.45)

    def reset(self, i):
        d = self.d[i]
        mujoco.mj_resetData(self.ms[i], d)
        d.qpos[self.qa] = np.clip(Q0 + self.rng.uniform(-self.NOISE, self.NOISE, N), self.lo, self.hi)
        self.last[i] = self.prev[i] = 0
        self.phase[i], self.rate[i], self.t[i] = 0.5 * (self.rng.random() < 0.5), 1, 0
        self.cmd[i] = 0
        self.reset_state(i)
        self.settle(i)
        self.read(i)
        self.command()

    def settle(self, i):
        """Put the lower foot on the ground."""
        m, d = self.ms[i], self.d[i]
        mujoco.mj_kinematics(m, d)
        low = min(d.geom_xpos[g, 2] - m.geom_size[g, 0] for g in np.flatnonzero((self.servo.cls == 1) | (self.servo.cls == 2)))
        d.qpos[2] -= low
        mujoco.mj_forward(m, d)

    def read(self, i):
        d = self.d[i]
        self.qpos[i], self.qvel[i] = d.qpos, d.qvel
        w, x, y, z = d.qpos[3:7]
        self.R[i] = ((1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
                     (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
                     (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)))
        self.feet[i] = d.xpos[self.foot_id]

    def flipped(self):
        return self.phase >= 0.5 if self.CLOCK else np.zeros(self.k, bool)

    def pace(self):
        return np.maximum(np.hypot(self.cmd[:, 0], self.cmd[:, 1]) + 0.3 * np.abs(self.cmd[:, 2]), np.hypot(self.qvel[:, 0], self.qvel[:, 1]))

    def still(self):
        return (np.abs(self.cmd).sum(1) < 0.05) & (np.hypot(self.qvel[:, 0], self.qvel[:, 1]) < 0.4)

    def joints(self, act):
        """Policy output -> joint targets (k, 29)."""
        a = np.clip(act[:, :N], -12, 12)
        a = np.where(self.flipped()[:, None], a[:, MIRROR] * FLIP, a)
        self.prev[:], self.last[:] = self.last, a
        self.rate[:] = 1 + 0.3 * np.clip(0.5 * act[:, N], -1, 1)
        return np.clip(Q0 + SCALE * a, self.lo, self.hi)

    def step(self, act):
        self.target[:, :N] = self.joints(act)
        rest = self.still()
        self.servo.step(self.target, self.nsub)
        for i in range(self.k):
            self.read(i)
        self.t += 1
        self.phase = np.where(rest, self.phase, (self.phase + DT * (1.1 + 0.28 * self.pace()) * self.rate) % 1.0)
        self.after_step()
        self.command()

    def obs(self):
        R, v, w = self.R, self.qvel[:, :3], self.qvel[:, 3:6]
        n = np.hypot(R[:, 0, 0], R[:, 1, 0]) + 1e-6
        c, s = R[:, 0, 0] / n, R[:, 1, 0] / n
        rest, th, f = self.still(), 2 * np.pi * self.phase, self.flipped()[:, None]
        cmd = self.cmd
        head = np.stack([0.25 * w[:, 0], 0.25 * w[:, 1], 0.25 * w[:, 2], -R[:, 2, 0], -R[:, 2, 1], -R[:, 2, 2], 0.3 * cmd[:, 0], cmd[:, 1],
                         0.5 * cmd[:, 2], 0.3 * (v[:, 0] * c + v[:, 1] * s), v[:, 1] * c - v[:, 0] * s, v[:, 2], 5 * (self.qpos[:, 2] - 0.75),
                         np.where(rest, 0, np.sin(th)), np.where(rest, 0, np.cos(th)), rest], 1)
        parts = [np.where(f, head * HEAD_FLIP, head)]
        for x in (self.qpos[:, self.qa] - Q0, 0.05 * self.qvel[:, self.va], 0.5 * self.last):
            parts.append(np.where(f, x[:, MIRROR] * FLIP, x))
        if self.EXTRA:
            e = self.extra_obs()
            parts.append(np.where(f, self.mirror_extra(e), e))
        return np.concatenate(parts, 1).astype(np.float32)


class Lane(G1):
    """Runs down +x at SPEED on the running policy: the steering of kitchen42's l1_run.RunWalker."""

    SPEED, LEAD = 8.5, 5.0

    def command(self):
        yaw, v, off = np.arctan2(self.R[:, 1, 0], self.R[:, 0, 0]), self.qvel[:, :2], self.qpos[:, 1]
        ye = -np.clip(0.4 * off, -0.5, 0.5) - yaw
        yr = np.where(np.abs(ye) > 0.6, 1.4, 0.8)
        self.cmd[:, 0] = np.minimum(self.SPEED, np.maximum(0, v[:, 0]) + self.LEAD) * np.minimum(1, 1.35 * np.maximum(0, np.cos(ye)) ** 3)
        self.cmd[:, 1] = np.clip(-0.9 * off - 0.3 * v[:, 1], -0.2, 0.2)
        self.cmd[:, 2] = np.clip(4 * ye, -yr, yr)
