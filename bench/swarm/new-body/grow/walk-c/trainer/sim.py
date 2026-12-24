"""Training world for walk-c: the rig's batch model plus leg-against-leg contact, foot orientation sensors and randomised copies."""
import copy, os, sys
import mujoco
import numpy as np
RIG = os.environ.get("G1_RIG", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../kit/rig"))
sys.path.insert(0, RIG)
import batch
from g1_world import KD0, KP0, Q_INIT, QMAX, QMIN  # noqa

FOOT = ("robot0_left_ankle_roll_link", "robot0_right_ankle_roll_link")
S = {"pos": slice(0, 6), "touch": slice(6, 8), "vel": slice(8, 14), "xax": slice(14, 20), "zax": slice(20, 26), "torso": slice(26, 29)}
L_GEOMS, R_GEOMS = ("robot0_g3_col", "robot0_g4_col", "robot0_g6_col"), ("robot0_g9_col", "robot0_g10_col", "robot0_g12_col")


def model():
    """batch.train_model with extras; the rig compiles inside, so extend the spec just before that compile."""
    real = mujoco.MjSpec.compile

    def extended(s, *a, **k):
        if s.sensors and s.sensors[0].name == "lfoot":
            T, O = mujoco.mjtSensor, mujoco.mjtObj
            for kind in (T.mjSENS_FRAMEXAXIS, T.mjSENS_FRAMEZAXIS):
                for f in FOOT: s.add_sensor(name=f"{f}_{int(kind)}", type=kind, objtype=O.mjOBJ_XBODY, objname=f)
            s.add_sensor(name="torso_z", type=T.mjSENS_FRAMEZAXIS, objtype=O.mjOBJ_XBODY, objname="robot0_torso_link")
            for x in L_GEOMS:
                for y in R_GEOMS: s.add_pair(name=f"{x}{y}", geomname1=x, geomname2=y, condim=3, friction=[.5, .5, .005, .0001, .0001])
        return real(s, *a, **k)
    mujoco.MjSpec.compile = extended
    try: return batch.train_model()
    finally: mujoco.MjSpec.compile = real


def randomised(k, rng):
    """k varied copies: floor grip, trunk mass and balance point, motor gains."""
    base, out = model(), []
    torso, floor = base.body("robot0_torso_link").id, base.geom("floor").id
    for i in range(k):
        m = copy.copy(base)
        if i:
            m.geom_friction[floor, 0] = rng.uniform(.6, 1.25)
            f = rng.uniform(.9, 1.15); m.body_mass[torso] *= f; m.body_inertia[torso] *= f
            m.body_ipos[torso] += rng.uniform(-.02, .02, 3)
            g = rng.uniform(.92, 1.08, m.nu); m.actuator_gainprm[:, 0] *= g; m.actuator_biasprm[:, 1] *= g
            m.actuator_biasprm[:, 2] *= rng.uniform(.9, 1.1, m.nu)
            mujoco.mj_setConst(m, mujoco.MjData(m))
        out.append(m)
    return out


def start_poses(m, k, rng):
    """Standing starts from tall to a deep crouch with joint noise, lowest foot corner on the floor."""
    d, out = mujoco.MjData(m), np.zeros((k, 36))
    ids = [m.geom("robot0_g6_col").id, m.geom("robot0_g12_col").id]
    for i in range(k):
        wide = rng.random() ** 2
        q = Q_INIT[:29].copy()
        c = rng.uniform(-.2, .2 + .8 * wide); lean = rng.normal(0, .06)
        for o in (0, 6): q[o] += -c * .5 + lean; q[o + 3] += c; q[o + 4] += -c * .5 - lean * .5
        q += rng.normal(0, .03 + .10 * wide, 29) * np.r_[np.ones(12), np.ones(3), np.full(14, 2.0)]
        q = np.clip(q, QMIN[:29] + .02, QMAX[:29] - .02)
        tilt = rng.normal(0, .02 + .08 * wide, 2)
        d.qpos[:] = np.r_[0, 0, 1, 1, tilt / 2, 0, q]; d.qpos[3:7] /= np.linalg.norm(d.qpos[3:7])
        mujoco.mj_kinematics(m, d)
        low = min((d.geom_xpos[g] + d.geom_xmat[g].reshape(3, 3) @ (np.array(c3) * m.geom_size[g]))[2] for g in ids for c3 in ((a, b, -1) for a in (-1, 1) for b in (-1, 1)))
        d.qpos[2] -= low; out[i] = d.qpos
    return out
