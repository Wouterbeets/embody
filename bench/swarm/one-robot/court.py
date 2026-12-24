"""The house without the furniture: same robot, same hoop, same ball, same solver, a hundred times faster. For learning the throw.

    build: house.py's own compiled XML, minus every body that is not the robot, the floor, the hoop or the ball, with the numbers the house
    changes after loading (joint, contact and motor settings) copied over from the live model.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
KEEP = ("robot0_", "gripper0_", "hoop", "ball")


def strip(xml, out):
    root = ET.fromstring(xml)
    w = root.find("worldbody")
    for b in list(w):
        if b.tag == "site" or b.tag == "body" and not (b.get("name") or "").startswith(KEEP):
            w.remove(b)
    ET.SubElement(w, "geom", name="floor", type="box", size="6 6 .5", pos="0 0 -.5", rgba=".6 .6 .6 1")
    used = {g.get(k) for g in w.iter("geom") for k in ("mesh", "material")}
    a = root.find("asset")
    tex = {m.get("texture") for m in a if m.tag == "material" and m.get("name") in used}
    for x in list(a):
        if x.tag in ("mesh", "material") and x.get("name") not in used or x.tag == "texture" and x.get("name") not in tex:
            a.remove(x)
    names = {e.get("name") for e in w.iter()}
    s = root.find("sensor")
    for x in list(s if s is not None else ()):
        if not ((x.get("site") or x.get("joint") or x.get("objname") or x.get("body") or "") in names):
            s.remove(x)
    Path(out).write_text(ET.tostring(root, encoding="unicode"))


FIELDS = dict(jnt=("jnt_stiffness", "jnt_range", "jnt_limited", "jnt_solref", "jnt_solimp", "jnt_margin", "jnt_actfrclimited", "jnt_actfrcrange"),
              body=("body_mass", "body_inertia", "body_ipos", "body_iquat", "body_gravcomp"),
              actuator=("actuator_ctrlrange", "actuator_gear", "actuator_forcerange", "actuator_gainprm", "actuator_biasprm"),
              geom=("geom_friction", "geom_solref", "geom_solimp", "geom_condim", "geom_priority", "geom_contype", "geom_conaffinity", "geom_margin", "geom_solmix"))


def match(m, live):
    """Copy what the house set at run time onto the court."""
    for kind, fields in FIELDS.items():
        n = {"jnt": m.njnt, "body": m.nbody, "actuator": m.nu, "geom": m.ngeom}[kind]
        obj = {"jnt": mujoco.mjtObj.mjOBJ_JOINT, "body": mujoco.mjtObj.mjOBJ_BODY, "actuator": mujoco.mjtObj.mjOBJ_ACTUATOR, "geom": mujoco.mjtObj.mjOBJ_GEOM}[kind]
        for i in range(1 if kind == "body" else 0, n):
            name = mujoco.mj_id2name(m, obj, i)
            j = mujoco.mj_name2id(live, obj, name) if name else -1
            if j < 0:
                continue
            for f in fields:
                getattr(m, f)[i] = getattr(live, f)[j]
            if kind == "jnt":
                k = {0: 6, 1: 3}.get(int(m.jnt_type[i]), 1)
                for f in ("dof_damping", "dof_armature", "dof_frictionloss", "dof_solref", "dof_solimp"):
                    getattr(m, f)[m.jnt_dofadr[i]:m.jnt_dofadr[i] + k] = getattr(live, f)[live.jnt_dofadr[j]:live.jnt_dofadr[j] + k]
    for f in ("timestep", "integrator", "cone", "impratio", "solver", "iterations", "ls_iterations", "tolerance", "ls_tolerance", "jacobian"):
        setattr(m.opt, f, getattr(live.opt, f))
    f = m.geom("floor").id
    src = next(g for g in range(live.ngeom) if live.geom(g).name.startswith("floor") and live.geom_contype[g])
    for k in FIELDS["geom"]:
        getattr(m, k)[f] = getattr(live, k)[src]
    mujoco.mj_setConst(m, mujoco.MjData(m))
    return m


if __name__ == "__main__":
    xml, live, out = sys.argv[1:4]
    strip(Path(xml).read_text(), out + ".xml")
    m = match(mujoco.MjModel.from_xml_path(out + ".xml"), mujoco.MjModel.from_binary_path(live))
    mujoco.mj_saveModel(m, out + ".mjb")
    print("bodies", m.nbody, "geoms", m.ngeom, "nq", m.nq, "mass", round(float(m.body_subtreemass[m.body("robot0_pelvis").id]), 2) if m.body("robot0_pelvis") else "")
    import time
    d = mujoco.MjData(m); t = time.time()
    for _ in range(2000): mujoco.mj_step(m, d)
    print("steps/s", round(2000 / (time.time() - t)))
