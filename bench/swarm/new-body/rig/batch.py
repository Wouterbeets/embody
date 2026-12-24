"""Many simplified G1s at once on CPU threads, for training. Fingers are welded, self-contact is off, limbs meet the floor as capsules, trunk as boxes.

    b = Batch(n=1024, threads=4); b.set_state(i, qpos36, qvel35); b.step(q_target[n,29], substeps); b.qpos, b.qvel, b.sensor

Joint order is the body's first 29 motors. PD and torque limits run inside MuJoCo each substep, so Python runs once per decision.
Policies trained here must be judged in g1_world.World, which has the real shapes and fingers.
"""
import mujoco
import numpy as np
from mujoco import rollout
from g1_world import HERE, KD0, KP0, TAU, build_model  # noqa


def train_model(kp=None, kd=None, timestep=0.004, floor_friction=1.0, boxes=0):
    kp, kd = KP0[:29] if kp is None else kp, KD0[:29] if kd is None else kd
    full = build_model()
    s = mujoco.MjSpec.from_file(str(HERE / "model/g1_raw.xml"))
    for j in list(s.joints):
        if j.name.startswith("gripper0"): j.delete()
    for a in list(s.actuators):
        if a.name.startswith("gripper0"): a.delete()
    G = mujoco.mjtGeom
    for g in list(s.geoms):
        if g.name == "floor": g.contype, g.conaffinity = 1, 0; continue
        if g.contype == 0 and g.conaffinity == 0: g.delete(); continue
        i = full.geom(g.name).id
        hand = g.name.startswith("gripper0")
        if hand and not g.name.endswith("g4_col"): g.delete(); continue
        g.contype, g.conaffinity = 0, 1
        if full.geom_type[i] == G.mjGEOM_MESH:   # box half-sizes in the mesh's inertia frame
            size = full.geom_size[i].copy()
            if g.name in ("robot0_g0_col", "robot0_g13_col", "robot0_g14_col", "robot0_g15_col"):   # pelvis and torso stay boxes
                off = np.zeros(3); mujoco.mju_rotVecQuat(off, full.geom_aabb[i, :3], full.geom_quat[i])
                g.type, g.meshname, g.pos, g.quat, g.size = G.mjGEOM_BOX, "", full.geom_pos[i] + off, full.geom_quat[i], size
                continue
            ax = int(size.argmax()); r = float(np.sort(size)[:2].mean())
            quat = {0: [.70711, 0, .70711, 0], 1: [.70711, -.70711, 0, 0], 2: [1, 0, 0, 0]}[ax]
            q = np.zeros(4); mujoco.mju_mulQuat(q, full.geom_quat[i], np.array(quat, float))
            g.type, g.meshname = G.mjGEOM_CAPSULE, ""
            off = np.zeros(3); mujoco.mju_rotVecQuat(off, full.geom_aabb[i, :3], full.geom_quat[i])   # box centre is not the mesh's centre of mass
            g.pos, g.quat, g.size = full.geom_pos[i] + off, q, [r, max(.005, size[ax] - r), 0]
    for k in range(boxes):  # parked far away; move them per episode through mocap
        b = s.worldbody.add_body(name=f"box{k}", mocap=True, pos=[50 + k, 0, 0])
        b.add_geom(name=f"box{k}", type=G.mjGEOM_BOX, size=[.3, .6, .45], contype=1, conaffinity=0)
    for i, a in enumerate(s.actuators):
        a.biastype = mujoco.mjtBias.mjBIAS_AFFINE
        a.gainprm[0], a.biasprm[1], a.biasprm[2] = kp[i], -kp[i], -kd[i]
        a.ctrllimited, a.forcelimited, a.forcerange = 0, 1, [-TAU[i], TAU[i]]
    for x in list(s.sensors): x.delete()
    s.add_sensor(name="lfoot", type=mujoco.mjtSensor.mjSENS_FRAMEPOS, objtype=mujoco.mjtObj.mjOBJ_BODY, objname="robot0_left_ankle_roll_link")
    s.add_sensor(name="rfoot", type=mujoco.mjtSensor.mjSENS_FRAMEPOS, objtype=mujoco.mjtObj.mjOBJ_BODY, objname="robot0_right_ankle_roll_link")
    for side, leg in (("l", "left"), ("r", "right")):
        st = s.body(f"robot0_{leg}_ankle_roll_link").add_site(name=f"{side}sole", type=G.mjGEOM_BOX, size=[.13, .06, .04], pos=[.035, 0, -.03])
        s.add_sensor(name=f"{side}touch", type=mujoco.mjtSensor.mjSENS_TOUCH, objtype=mujoco.mjtObj.mjOBJ_SITE, objname=st.name)
    for tag, leg in (("l", "left"), ("r", "right")):
        s.add_sensor(name=f"{tag}fvel", type=mujoco.mjtSensor.mjSENS_FRAMELINVEL, objtype=mujoco.mjtObj.mjOBJ_BODY, objname=f"robot0_{leg}_ankle_roll_link")
    m = s.compile()
    m.opt.timestep, m.opt.cone, m.opt.impratio = timestep, mujoco.mjtCone.mjCONE_PYRAMIDAL, 1
    m.opt.integrator, m.opt.solver, m.opt.iterations, m.opt.ls_iterations = mujoco.mjtIntegrator.mjINT_IMPLICITFAST, mujoco.mjtSolver.mjSOL_NEWTON, 3, 5
    m.opt.density = m.opt.viscosity = 0
    f = m.geom("floor").id
    m.geom_friction[f], m.geom_solref[f] = [floor_friction, .005, .0001], [.02, 1]
    return m


SENSORS = {"lfoot": slice(0, 3), "rfoot": slice(3, 6), "ltouch": 6, "rtouch": 7, "lfvel": slice(8, 11), "rfvel": slice(11, 14)}


class Batch:
    """models: one MjModel, or a list of n (vary mass, friction, gains per robot)."""

    def __init__(self, n, threads=4, models=None):
        self.models = models if models is not None else train_model()
        m = self.m = self.models[0] if isinstance(self.models, list) else self.models
        self.n, self.nq, self.nv = n, m.nq, m.nv
        self.spec = mujoco.mjtState.mjSTATE_FULLPHYSICS
        self.ns = mujoco.mj_stateSize(m, self.spec)
        self.state = np.zeros((n, self.ns)); self.state[:, 1:1 + m.nq] = m.qpos0
        self.warm = np.zeros((n, m.nv))
        self.sensor = np.zeros((n, m.nsensordata))
        self.data = [mujoco.MjData(m) for _ in range(threads)]
        self.pool = rollout.Rollout(nthread=threads)
        self.cspec = int(mujoco.mjtState.mjSTATE_CTRL) | int(mujoco.mjtState.mjSTATE_XFRC_APPLIED) | (int(mujoco.mjtState.mjSTATE_MOCAP_POS) if m.nmocap else 0)
        self.nc = mujoco.mj_stateSize(m, self.cspec)
        self.torso = m.body("robot0_torso_link").id
        self.push = np.zeros((n, 3))             # newtons on the torso, world frame
        self.boxes = np.tile(m.body_pos[m.body_mocapid >= 0].reshape(-1), (n, 1))  # n x 3*boxes

    qpos = property(lambda s: s.state[:, 1:1 + s.nq])
    qvel = property(lambda s: s.state[:, 1 + s.nq:1 + s.nq + s.nv])

    def set_state(self, i, qpos, qvel=0.0):
        self.qpos[i], self.qvel[i], self.warm[i] = qpos, qvel, 0

    def step(self, target, substeps=5):
        m = self.m
        c = np.zeros((self.n, 1, self.nc)); c[:, 0, :29] = target
        x = 29 + 6 * self.torso; c[:, 0, x:x + 3] = self.push
        if m.nmocap: c[:, 0, -3 * m.nmocap:] = self.boxes
        c = np.broadcast_to(c, (self.n, substeps, self.nc)).copy()
        st, se = self.pool.rollout(self.models, self.data, self.state, c, control_spec=self.cspec, nstep=substeps, initial_warmstart=self.warm)
        self.state[:], self.sensor[:] = st[:, -1], se[:, -1]
        bad = ~np.isfinite(self.state).all(1) | (np.abs(self.qvel).max(1) > 200)
        self.state[bad] = 0; self.state[bad, 1:1 + self.nq] = m.qpos0
        return bad


if __name__ == "__main__":
    import time
    for dt, sub in ((.002, 10), (.004, 5)):
        b = Batch(1024, models=train_model(timestep=dt)); q = b.m.qpos0[7:] * 0
        b.step(np.tile(q, (1024, 1)), sub); t = time.time()
        for _ in range(20): b.step(q + np.random.randn(1024, 29) * .2, sub)
        print(dt, "decisions/s", 1024 * 20 / (time.time() - t), "nv", b.nv, "z", b.qpos[:, 2].mean())
