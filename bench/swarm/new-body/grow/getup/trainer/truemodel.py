"""A training model with the judged world's own shapes and self-contact. Only the fingers are welded (they are limp), and steps are 5 ms.

batch.train_model turns limbs into capsules and lets them pass through each other. Policies tuned there drifted in the judged world:
pelvis against hip and wrist against hip carried 20 and 6 newton-seconds per get-up that the training model never saw (gap.py)."""
import mujoco
import numpy as np
from g1_world import HERE, KP0, KD0, TAU


def true_model(kp=None, kd=None, timestep=.005, floor_friction=1.0, boxes=3, hull=48):
    kp, kd = KP0[:29] if kp is None else kp, KD0[:29] if kd is None else kd
    s = mujoco.MjSpec.from_file(str(HERE / "model/g1_raw.xml"))
    for j in list(s.joints):
        if j.name.startswith("gripper0"): j.delete()
    for a in list(s.actuators):
        if a.name.startswith("gripper0"): a.delete()
    G = mujoco.mjtGeom
    for g in list(s.geoms):
        if g.name != "floor" and g.contype == 0 and g.conaffinity == 0: g.delete()
    for x in s.meshes: x.maxhullvert = hull   # coarser hulls, for speed
    for k in range(boxes):
        b = s.worldbody.add_body(name=f"box{k}", mocap=True, pos=[50 + 5 * k, 0, 0])
        b.add_geom(name=f"box{k}", type=G.mjGEOM_BOX, size=[.3, .6, .45])
    for i, a in enumerate(s.actuators):
        a.biastype = mujoco.mjtBias.mjBIAS_AFFINE
        a.gainprm[0], a.biasprm[1], a.biasprm[2] = kp[i], -kp[i], -kd[i]
        a.ctrllimited, a.forcelimited, a.forcerange = 0, 1, [-TAU[i], TAU[i]]
    for x in list(s.sensors): x.delete()
    S = mujoco.mjtSensor
    add = lambda name, t, body: s.add_sensor(name=name, type=t, objtype=mujoco.mjtObj.mjOBJ_BODY, objname=body)
    add("lfoot", S.mjSENS_FRAMEPOS, "robot0_left_ankle_roll_link"); add("rfoot", S.mjSENS_FRAMEPOS, "robot0_right_ankle_roll_link")
    for side, leg in (("l", "left"), ("r", "right")):
        st = s.body(f"robot0_{leg}_ankle_roll_link").add_site(name=f"{side}sole", type=G.mjGEOM_BOX, size=[.13, .06, .04], pos=[.035, 0, -.03])
        s.add_sensor(name=f"{side}touch", type=S.mjSENS_TOUCH, objtype=mujoco.mjtObj.mjOBJ_SITE, objname=st.name)
    add("lfvel", S.mjSENS_FRAMELINVEL, "robot0_left_ankle_roll_link"); add("rfvel", S.mjSENS_FRAMELINVEL, "robot0_right_ankle_roll_link")
    for leg in ("left", "right"):   # hand touch, after the 14 numbers batch.SENSORS names: thumb, middle, index, palm of each hand
        for n in (f"gripper0_{leg}_{leg}_hand_thumb_2_link", f"gripper0_{leg}_{leg}_hand_middle_1_link", f"gripper0_{leg}_{leg}_hand_index_1_link", f"robot0_{leg}_wrist_yaw_link"):
            st = s.body(n).add_site(name="feel_" + n, type=G.mjGEOM_SPHERE, size=[.15, 0, 0])
            s.add_sensor(name="feel_" + n, type=S.mjSENS_TOUCH, objtype=mujoco.mjtObj.mjOBJ_SITE, objname=st.name)
    m = s.compile()
    m.opt.timestep, m.opt.cone, m.opt.impratio = timestep, mujoco.mjtCone.mjCONE_PYRAMIDAL, 1
    m.opt.integrator, m.opt.solver, m.opt.iterations, m.opt.ls_iterations = mujoco.mjtIntegrator.mjINT_IMPLICITFAST, mujoco.mjtSolver.mjSOL_NEWTON, 4, 8
    m.opt.density = m.opt.viscosity = 0
    f = m.geom("floor").id; m.geom_friction[f], m.geom_solref[f] = [floor_friction, .005, .0001], [.02, 1]
    return m
