"""500 Hz plain-floor G1 world. Same robot, wire, gain caps, fall rule and validity rules as the kitchen world.

    w = World(); s = w.reset_floor(); w.command({"q": [...43], "kp": [...], "kd": [...], "dq": [...], "tau": [...]}); s = w.step()

The state dict has the kitchen's keys (body, motors, spatial, applied). Benchmarks may read w.d; a controller may not.
"""
import json, math
from pathlib import Path
import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "spec.json").read_text())
KP0 = np.array([j["default_kp"] for j in SPEC["joints"]])
KD0 = np.array([j["default_kd"] for j in SPEC["joints"]])
QMIN = np.array([j["q_min"] for j in SPEC["joints"]])
QMAX = np.array([j["q_max"] for j in SPEC["joints"]])
TAU = np.array([j["max_tau"] for j in SPEC["joints"]])
Q_INIT = np.array([j["q_init"] for j in SPEC["joints"]])
KP_CAP = np.r_[np.full(29, 250.0), np.full(14, 25.0)]
KD_CAP = np.r_[np.full(29, 40.0), np.full(14, 5.0)]


def build_model(furniture=(), floor_friction=1.0):
    """furniture: boxes as (x, y, z, half_x, half_y, half_z), fixed to the world."""
    s = mujoco.MjSpec.from_file(str(HERE / "model/g1_raw.xml"))
    for i, (x, y, z, a, b, c) in enumerate(furniture):
        s.worldbody.add_geom(name=f"box{i}", type=mujoco.mjtGeom.mjGEOM_BOX, pos=[x, y, z], size=[a, b, c], rgba=[.6, .5, .4, 1])
    m = s.compile()
    m.opt.timestep = 0.002
    m.opt.integrator = mujoco.mjtIntegrator.mjINT_EULER
    m.opt.cone = mujoco.mjtCone.mjCONE_PYRAMIDAL
    m.opt.solver = mujoco.mjtSolver.mjSOL_CG
    m.opt.impratio, m.opt.density, m.opt.viscosity = 1.0, 0.0, 0.0
    g = m.geom("floor").id
    m.geom_friction[g] = [floor_friction, 0.005, 0.0001]
    m.geom_solref[g] = [0.02, 1.0]
    return m


class World:
    def __init__(self, model=None):
        self.m = m = model or build_model()
        self.d = mujoco.MjData(m)
        self.act = np.array([next(a for a in range(m.nu) if m.joint(m.actuator_trnid[a, 0]).name == j["name"]) for j in SPEC["joints"]])
        jid = m.actuator_trnid[self.act, 0]
        self.qa, self.va = m.jnt_qposadr[jid], m.jnt_dofadr[jid]
        body = lambda n: m.body(n).id
        self.pelvis = body("robot0_pelvis")
        self.track = [body(n) for n in ("gripper0_left_eef", "gripper0_right_eef", "robot0_left_ankle_roll_link", "robot0_right_ankle_roll_link")]
        root = m.body_rootid[self.pelvis]
        self.robot = m.body_rootid[m.geom_bodyid] == root
        self.feet = [set(np.flatnonzero(m.geom_bodyid == b)) for b in self.track[2:]]
        self.reset_floor()

    def _reset(self, z, quat, q, xy=(0, 0)):
        mujoco.mj_resetData(self.m, self.d)
        self.d.qpos[:7] = [*xy, z, *quat]
        self.d.qpos[self.qa] = q
        self.q, self.dq, self.kp, self.kd, self.tau = (np.zeros(43) for _ in range(5))
        self.tick = self.falls = self.invalid = self.cool = 0
        self.fallen = True
        self.ring = [3.0] * 8
        mujoco.mj_forward(self.m, self.d)

    def reset_floor(self, yaw=0.0, settle=500, xy=(0, 0)):
        """The kitchen's start: flat on the back, all joints zero, motors off, settled."""
        c, s = math.cos(yaw / 2), math.sin(yaw / 2)
        h = math.sqrt(.5)  # yaw * pitch(-90 deg): face up
        self._reset(0.18, (c * h, s * h, -c * h, s * h), 0.0, xy)
        for _ in range(settle):
            mujoco.mj_step(self.m, self.d)
        return self.observe()

    def reset_stand(self, yaw=0.0, xy=(0, 0)):
        """Factory standing pose with factory gains. For benches; the kitchen never starts here."""
        self._reset(0.793, (math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)), Q_INIT, xy)
        self.d.qpos[2] -= min(self.d.xpos[b][2] for b in self.track[2:]) - 0.036
        mujoco.mj_forward(self.m, self.d)
        self.q, self.kp, self.kd = Q_INIT.copy(), KP0.copy(), KD0.copy()
        self.fallen = False
        return self.observe()

    def command(self, c):
        """Fields left out keep their last value, exactly like the kitchen wire (torque included)."""
        def arr(k): return np.nan_to_num(np.asarray(c[k], float), nan=0.0)
        if c.get("q") is not None:
            self.q = np.clip(arr("q"), QMIN, QMAX)
            if c.get("kp") is None and not self.kp.any():
                self.kp, self.kd = KP0.copy(), KD0.copy()
        if c.get("dq") is not None: self.dq = np.clip(arr("dq"), -20, 20)
        if c.get("kp") is not None: self.kp = np.clip(arr("kp"), 0, KP_CAP)
        if c.get("kd") is not None: self.kd = np.clip(arr("kd"), 0, KD_CAP)
        if c.get("tau") is not None: self.tau = np.clip(arr("tau"), -TAU, TAU)

    def step(self):
        d, prev = self.d, self.d.qpos.copy()
        d.ctrl[self.act] = np.clip(self.kp * (self.q - d.qpos[self.qa]) + self.kd * (self.dq - d.qvel[self.va]) + self.tau, -TAU, TAU)
        mujoco.mj_step(self.m, d)
        self.tick += 1
        valid = True
        if not (np.isfinite(d.qpos).all() and np.isfinite(d.qvel).all()) or np.linalg.norm(d.qpos[:2] - prev[:2]) > .45 or abs(d.qpos[2] - prev[2]) > .35 or not -.2 < d.qpos[2] < 2.2:
            d.qpos[:], d.qvel[:], valid, self.cool = prev, 0, False, 5
            mujoco.mj_forward(self.m, d)
        elif np.abs(d.qvel[:3]).max() > 12 or np.abs(d.qvel[3:6]).max() > 35:
            d.qvel[:3], d.qvel[3:6] = np.clip(d.qvel[:3], -3, 3), np.clip(d.qvel[3:6], -10, 10)
            valid, self.cool = False, max(self.cool, 3)
        elif self.cool:
            self.cool -= 1; valid = False
        self.invalid += not valid
        return self.observe(valid)

    def push(self, force, ticks=1):
        """World-frame newtons on the torso until changed; push((0,0,0)) ends it."""
        self.d.xfrc_applied[self.m.body("robot0_torso_link").id, :3] = force

    def observe(self, valid=True):
        m, d, r = self.m, self.d, lambda v, n: np.round(v, n).tolist()
        w, x, y, z = d.qpos[3:7]
        up = 1 - 2 * (x * x + y * y)
        fallen = bool(d.qpos[2] < .45 or up < .45)
        self.falls += fallen and not self.fallen
        self.fallen = fallen
        fn, wr = [0.0, 0.0], np.zeros(6)
        for i in range(d.ncon):
            a, b = d.contact[i].geom1, d.contact[i].geom2
            for k in (0, 1):
                if a in self.feet[k] or b in self.feet[k]:
                    mujoco.mj_contactForce(m, d, i, wr); fn[k] += max(0.0, wr[0])
        if self.tick % 50 == 0:
            self.ring = self._rays()
        xp = d.xpos
        return {"tick": self.tick,
                "body": {"pelvis_pos": r(d.qpos[:3], 4), "pelvis_quat": r(d.qpos[3:7], 4), "pelvis_vel": r(d.qvel[:3], 3),
                         "pelvis_angvel": r(d.qvel[3:6], 3), "upright": round(float(up), 4), "fallen": fallen,
                         "l_hand": r(xp[self.track[0]], 4), "r_hand": r(xp[self.track[1]], 4), "l_foot": r(xp[self.track[2]], 4), "r_foot": r(xp[self.track[3]], 4),
                         "foot_fn": r(fn, 1), "valid": bool(valid)},
                "spatial": {"clearance_8": self.ring, "min_m": min(self.ring)},
                "motors": {"q": r(d.qpos[self.qa], 4), "dq": r(d.qvel[self.va], 3), "tau": r(d.actuator_force[self.act], 2)},
                "applied": {"q": r(self.q, 4), "kp": r(self.kp, 2), "kd": r(self.kd, 2), "tau": r(self.tau, 2)}}

    def _rays(self):
        o = np.array([*self.d.qpos[:2], max(.3, self.d.qpos[2] + .15)]); out = []; gid = np.array([-1], np.int32)
        for k in range(8):
            v, p, far = np.array([math.cos(k * math.pi / 4), math.sin(k * math.pi / 4), 0.0]), o.copy(), 0.0
            while far < 3:
                h = mujoco.mj_ray(self.m, self.d, p, v, None, 1, -1, gid)
                if h < 0: far = 3.0; break
                far += h
                if not self.robot[gid[0]]: break
                far += .03; p = o + far * v
            out.append(round(min(far, 3.0), 2))
        return out
