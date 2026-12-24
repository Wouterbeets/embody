"""The bench's world: the rig's robot at a counter, one loose object on it. Truth lives here and in the benches, never in arms.py or hands.py."""
import math
import os
import sys
from pathlib import Path

KIT = Path(os.environ.get("KIT", Path(__file__).resolve().parents[2]))
SENSES = Path(os.environ.get("SENSES", Path(__file__).resolve().parents[3] / "sensors"))
sys.path[:0] = [str(KIT / "rig"), str(SENSES)]
import mujoco
import numpy as np
import g1_world
from g1_senses import SenseCfg, SenseRig

BOX, CYL = mujoco.mjtGeom.mjGEOM_BOX, mujoco.mjtGeom.mjGEOM_CYLINDER
TOP, FRONT, DEPTH = 0.92, 0.25, 0.65             # worktop height, its front edge ahead of the pelvis, counter depth

# kind -> geoms (type, half sizes, place), mass, height of the origin above the worktop
THINGS = {
    "cube": ([(BOX, (0.025, 0.025, 0.025), (0, 0, 0))], 0.15, 0.025),
    "can": ([(CYL, (0.033, 0.058, 0), (0, 0, 0))], 0.35, 0.058),
    "bar": ([(BOX, (0.0075, 0.08, 0.0075), (0, 0, 0))], 0.10, 0.0075),
    "sponge": ([(BOX, (0.035, 0.050, 0.016), (0, 0, 0))], 0.05, 0.016),
    # a mug whose handle (12 mm thick, 25 mm clear of the wall) points along -y of the object
    "mug": ([(CYL, (0.040, 0.0475, 0), (0, 0, 0)), (BOX, (0.006, 0.006, 0.035), (0, -0.071, 0)),
             (BOX, (0.006, 0.015, 0.006), (0, -0.052, 0.029)), (BOX, (0.006, 0.015, 0.006), (0, -0.052, -0.029))], 0.30, 0.0475),
}


# How things touch. "kitchen": the friction and contact stiffness robosuite 1.5.1 gives its own loose objects (assets/objects/*.xml).
# "slick": MuJoCo's soft default with hardly any torsional friction, as in sensors/plain_kitchen.py. There every grip creeps.
CONTACT = {"kitchen": dict(friction=[0.95, 0.3, 0.1], solimp=[0.998, 0.998, 0.001, 0.5, 2], solref=[0.02, 1.0], condim=4),
           "slick": dict(friction=[0.8, 0.005, 0.0002], condim=4)}


def build(kind=None, contact="kitchen"):
    s = mujoco.MjSpec.from_file(str(KIT / "rig/model/g1_raw.xml"))
    w = s.worldbody
    w.add_geom(name="counter", type=BOX, pos=[FRONT + DEPTH / 2, 0, TOP - 0.02], size=[DEPTH / 2, 1.0, 0.02], rgba=[.75, .72, .66, 1])
    w.add_geom(name="carcass", type=BOX, pos=[FRONT + 0.03 + (DEPTH - 0.03) / 2, 0, 0.49], size=[(DEPTH - 0.03) / 2, 1.0, 0.39], rgba=[.5, .4, .3, 1])
    if kind:
        geoms, mass, half = THINGS[kind]
        b = w.add_body(name="thing", pos=[0.6, 0, TOP + half + 0.001])
        b.add_freejoint()
        for i, (t, size, p) in enumerate(geoms):
            part = mass if len(geoms) == 1 else (0.9 * mass if i == 0 else 0.1 * mass / (len(geoms) - 1))
            b.add_geom(name=f"thing_{i}", type=t, size=list(size), pos=list(p), mass=part, rgba=[.8, .25, .2, 1], **CONTACT[contact])
    m = s.compile()
    # the same settings as rig/g1_world.build_model
    m.opt.timestep, m.opt.integrator = 0.002, mujoco.mjtIntegrator.mjINT_EULER
    m.opt.cone, m.opt.solver = mujoco.mjtCone.mjCONE_PYRAMIDAL, mujoco.mjtSolver.mjSOL_CG
    m.opt.impratio, m.opt.density, m.opt.viscosity = 1.0, 0.0, 0.0
    g = m.geom("floor").id
    m.geom_friction[g], m.geom_solref[g] = [1.0, 0.005, 0.0001], [0.02, 1.0]
    return m


class Counter(g1_world.World):
    """reset() starts from World.reset_stand(). The counter is intangible until solid(True): a hand hanging at the side would begin
    inside it, and there is no walking here to bring the robot up with folded arms."""

    def __init__(self, kind=None, contact="kitchen"):
        super().__init__(build(kind, contact))
        self.kind, self.contact = kind, contact
        self.furniture = [self.m.geom(n).id for n in ("counter", "carcass")]
        self.thing = self.m.body("thing").id if kind else None

    def reset(self, x=0.0, y=0.0, yaw=0.0, stand=(0.0, 0.0)):
        state = self.reset_stand(xy=stand)
        if self.kind:
            j = self.m.body_jntadr[self.thing]
            a = self.m.jnt_qposadr[j]
            self.d.qpos[a:a + 7] = [x, y, TOP + THINGS[self.kind][2] + 0.001, math.cos(yaw / 2), 0, 0, math.sin(yaw / 2)]
            mujoco.mj_forward(self.m, self.d)
        self.robot_only()
        return state

    def robot_only(self):
        """Counter solid to the thing only (contype bit 2)."""
        m = self.m
        for g in self.furniture:
            m.geom_contype[g], m.geom_conaffinity[g] = 2, 2
        if self.kind:
            for g in range(m.body_geomadr[self.thing], m.body_geomadr[self.thing] + m.body_geomnum[self.thing]):
                m.geom_contype[g], m.geom_conaffinity[g] = 3, 3

    def solid(self):
        for g in self.furniture:
            self.m.geom_contype[g], self.m.geom_conaffinity[g] = 3, 3

    def touching(self):
        """Newtons between the robot and the counter, by robot link."""
        out, f = {}, np.zeros(6)
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            for a, b in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                if a in self.furniture and self.robot[b]:
                    mujoco.mj_contactForce(self.m, self.d, i, f)
                    n = self.m.body(self.m.geom_bodyid[b]).name
                    out[n] = out.get(n, 0.0) + float(f[0])
        return out
