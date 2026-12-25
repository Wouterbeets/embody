"""A dishwasher with real contacts for the 43-motor G1: a rack on rails, plates in slots, a counter at 0.9 m.

Everything pushes back: the rack slides on a dry rail and ends at a stop, plates stand loose between tines, the counter is solid.
Only friction holds a plate. There is no weld, no equality constraint and no adhesion in the model (`test_q28.py` checks it).
"""
import math
import random
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "Q04-show-and-tell" / "kit" / "lowrack"))
import lowrack                                                      # noqa: E402  (sets the path to the robot)
from lowrack import DT, EVERY                                       # noqa: E402
from world import KD, KP, N_BODY, model_path                        # noqa: E402

TRAVEL = .20                    # how far the rack rolls before the stop
COUNTER_TOP, COUNTER_EDGE = .90, .60
PLATE_R, PLATE_T = .10, .006    # radius, half thickness
BAR_Z, PLATE_Z = .15, .115      # above the rack's floor: the front bar, the middle of a plate
PLATE_X = .185                  # behind the front bar
LANES = (.12, 0., -.12)         # left, middle, right
G = mujoco.mjtGeom
BAD = [int(getattr(mujoco.mjtWarning, f"mjWARN_BAD{k}")) for k in ("QPOS", "QVEL", "QACC")]
_CACHE = None


def _model():
    global _CACHE
    if _CACHE is None:
        s = mujoco.MjSpec.from_file(str(model_path()))
        s.option.timestep = DT
        c = s.worldbody.add_body(name="counter")
        c.add_geom(name="counter", type=G.mjGEOM_BOX, size=[.30, .60, .02], pos=[COUNTER_EDGE + .30, 0, COUNTER_TOP - .02], rgba=[.75, .7, .62, 1])
        r = s.worldbody.add_body(name="rack")
        r.add_joint(name="rail", type=mujoco.mjtJoint.mjJNT_SLIDE, axis=[1, 0, 0], range=[-TRAVEL, .005], limited=True, damping=8, frictionloss=4)
        grey = [.55, .6, .66, 1]

        def wire(a, b, rad=.004):
            r.add_geom(type=G.mjGEOM_CAPSULE, fromto=[*a, *b], size=[rad, 0, 0], rgba=grey, mass=.1)
        r.add_geom(type=G.mjGEOM_BOX, size=[.17, .20, .005], pos=[.17, 0, 0], rgba=grey, mass=1.5)
        wire((0, -.20, BAR_Z), (0, .20, BAR_Z), .007)
        for y in (-.20, .20):
            wire((0, y, 0), (0, y, BAR_Z))
            wire((0, y, BAR_Z), (.34, y, BAR_Z))
            wire((.34, y, 0), (.34, y, BAR_Z))
        for dx in (-.06, .06):                                      # two cross wires make a cradle: a plate can't roll in its slot
            wire((PLATE_X + dx, -.20, .03), (PLATE_X + dx, .20, .03))
        for y in LANES:
            for dx in (-.06, .06):
                for dy in (-.0145, .0145):
                    wire((PLATE_X + dx, y + dy, 0), (PLATE_X + dx, y + dy, .10))
        for i, y in enumerate(LANES):
            p = s.worldbody.add_body(name=f"plate{i}")
            p.add_freejoint(name=f"plate{i}")
            p.add_geom(name=f"plate{i}", type=G.mjGEOM_CYLINDER, size=[PLATE_R, PLATE_T, 0], quat=[.70710678, .70710678, 0, 0], mass=.30,
                       rgba=[.95, .95, .97, 1] if i != 1 else [.8, .86, .95, 1], condim=4)
        m = s.compile()
        act = {m.actuator(i).name: i for i in range(m.nu)}
        joints = [m.joint(i).name for i in range(m.njnt) if m.joint(i).name in act]
        body = [n for n in joints if "hand" not in n]
        order = body + [n for n in joints if n.startswith("left_hand")] + [n for n in joints if n.startswith("right_hand")]
        assert len(order) == 43
        kp, kd = np.array(KP), np.array(KD)
        kp[:15], kd[:15] = 250., 20.
        kp[15:N_BODY], kd[15:N_BODY] = 60., 6.
        aa = np.array([act[n] for n in order])
        m.actuator_gainprm[:] = 0
        m.actuator_gainprm[aa, 0] = kp
        m.actuator_biastype[:] = mujoco.mjtBias.mjBIAS_AFFINE
        m.actuator_biasprm[:] = 0
        m.actuator_biasprm[aa, 1], m.actuator_biasprm[aa, 2] = -kp, -kd
        m.actuator_ctrllimited[:] = 0
        m.actuator_forcelimited[:] = 1
        assert m.neq == 0
        _CACHE = m, order, aa, m.geom_friction.copy(), m.body_mass.copy(), m.body_inertia.copy()
    return _CACHE


def draw(seed):
    r = random.Random(f"washer:{seed}")
    return {"side": r.choice((0, 1)), "bar": r.uniform(.49, .55), "floor": r.uniform(.22, .28), "mass": r.uniform(.22, .38),
            "friction": r.uniform(.6, 1.0), "rail": r.uniform(8., 16.)}


class Washer:
    """One trial of the whole job. `stages` is the log: when each one was finished."""
    def __init__(self, seed, limit=40.):
        self.m, self.names, self.aa, fr, mass, inertia = _model()
        m, self.seed, self.trial = self.m, seed, draw(seed)
        t, self.side = self.trial, self.trial["side"]
        self.d = d = mujoco.MjData(m)
        self.qa = np.array([m.joint(n).qposadr[0] for n in self.names])
        self.lo, self.hi = m.jnt_range[[m.joint(n).id for n in self.names]].T
        s = ("left", "right")[self.side]
        self.hand = m.body(f"{s}_wrist_yaw_link").id
        a = 15 + 7 * self.side
        self.arm = [m.joint(n).id for n in self.names[a:a + 7]]
        self.pelvis, self.torso = m.body("pelvis").id, m.body("torso_link").id
        self.feet = [m.body(f"{x}_ankle_roll_link").id for x in ("left", "right")]
        self.foot_bodies = set(self.feet) | {m.body(f"{x}_ankle_pitch_link").id for x in ("left", "right")}
        self.robot = set(range(1, m.body("counter").id))
        self.fingers = {b for b in self.robot if m.body(b).name.startswith(f"{s}_hand")} | {self.hand}
        self.rack, self.counter = m.body("rack").id, m.body("counter").id
        self.plates = [m.body(f"plate{i}").id for i in range(3)]
        self.lane = (0, 2)[self.side]
        self.plate = self.plates[self.lane]
        m.geom_friction[:] = fr
        m.geom_friction[:, 0] = t["friction"]
        m.body_mass[:], m.body_inertia[:] = mass, inertia
        for p in self.plates:
            m.body_mass[p], m.body_inertia[p] = t["mass"], inertia[p] * t["mass"] / mass[p]
        self.rail = m.joint("rail")
        m.dof_frictionloss[self.rail.dofadr[0]] = t["rail"]
        d.qpos[:] = 0
        root = m.jnt_qposadr[0]
        d.qpos[root + 2], d.qpos[root + 3] = .79, 1.
        mujoco.mj_kinematics(m, d)
        self.x0 = float(d.xpos[self.feet].mean(0)[0])
        m.body_pos[self.rack] = [self.x0 + t["bar"], 0, t["floor"]]
        m.body_pos[self.counter] = [self.x0, 0, 0]
        for i, p in enumerate(self.plates):
            a = m.joint(f"plate{i}").qposadr[0]
            d.qpos[a:a + 7] = [self.x0 + t["bar"] + PLATE_X, LANES[i], t["floor"] + PLATE_Z + .001, 1, 0, 0, 0]
        mujoco.mj_forward(m, d)
        self.t, self.ticks = 0, int(round(limit / DT))
        self.fell, self.broke, self.why = False, False, ""

    # what the body may know: itself, and where bar, plate and counter are
    def observe(self):
        d, m = self.d, self.m
        R = d.xmat[self.hand].reshape(3, 3)
        return {"t": self.t * DT, "side": self.side, "x0": self.x0, "wrist": d.xpos[self.hand].copy(), "R": R.copy(), "axes": d.xaxis[self.arm].copy(), "anchors": d.xanchor[self.arm].copy(),
                "bar": d.xpos[self.rack] + [0, 0, BAR_Z], "plate": d.xpos[self.plate].copy(), "q": d.qpos[self.qa].copy(),
                "weight": float(d.subtree_com[1][0] - d.xpos[self.feet].mean(0)[0])}

    def step(self, q):
        d, m = self.d, self.m
        d.ctrl[self.aa] = np.clip(q, self.lo, self.hi)
        mujoco.mj_step(m, d, EVERY)
        self.t += EVERY
        if any(d.warning[k].number for k in BAD):
            self.broke, self.why = True, "the physics broke"            # never a success, and counted apart
            return False
        z, up = float(d.xpos[self.pelvis][2]), float(d.xmat[self.pelvis][8])
        if z < .30 or up < .2:
            self.fell, self.why = True, "toppled"
        g = m.geom_bodyid
        for i in range(d.ncon):
            a, b = g[d.contact.geom[i, 0]], g[d.contact.geom[i, 1]]
            if a == 0 and b in self.robot and b not in self.foot_bodies:
                self.fell, self.why = True, "touched the floor"
        return self.t < self.ticks and not self.fell

    # facts for scoring
    def out(self):
        return float(-self.d.qpos[self.rail.qposadr[0]])

    def touching(self, body, who):
        d, g = self.d, self.m.geom_bodyid
        for i in range(d.ncon):
            a, b = g[d.contact.geom[i, 0]], g[d.contact.geom[i, 1]]
            if (a == body and b in who) or (b == body and a in who):
                return True
        return False

    def plate_tilt(self):
        """0 when flat, 90 when it stands on its rim."""
        return math.degrees(math.acos(min(1., abs(float(self.d.xmat[self.plate].reshape(3, 3)[2, 1])))))

    def standing(self):
        d = self.d
        return bool(d.xpos[self.pelvis][2] > .72 and d.xmat[self.pelvis][8] > .95)
