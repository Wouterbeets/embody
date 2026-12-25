"""plain_kitchen with RoboCasa's own objects on the worktop: real shapes, weights and friction, without the slow kitchens.

    import real_shapes as S; w = S.kitchen(seed); w.scene["target"], w.scene["file"]     # needs ../sensors on the path and RoboCasa's object files

The target is drawn as PickPlaceCounterToSink draws it: a category that is graspable and washable, evenly, then one of its files. ONLY=even|odd
keeps half of each category's files. Names are RoboCasa's, as the task text says them. Everything else is plain_kitchen.py, unchanged.
"""
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco
import numpy as np

import plain_kitchen as K

LIST = Path(os.environ.get("OBJECTS", Path(__file__).with_name("objects.json")))
FILES = Path(os.environ.get("ROBOCASA", "/home/user/sim/repos/robocasa")) / "robocasa/models/assets/objects"
CATALOG = json.loads(LIST.read_text())
nums = lambda t: np.array([float(v) for v in t.split()])


def pick(seed, only=os.environ.get("ONLY", "")):
    r = np.random.default_rng([seed, 41])
    cat = sorted(CATALOG)[r.integers(len(CATALOG))]
    files = [(f, reg["scale"]) for reg in CATALOG[cat].values() for f in reg["files"]]
    if only:
        files = files[only == "odd"::2] or files
    return cat, *files[r.integers(len(files))]


def shape(path, scale):
    """-> (meshes [(file, scale, refpos, refquat)], geoms [(mesh index or None, type, size, pos, quat)], bottom and top of its box)"""
    root, scale = ET.parse(FILES / path).getroot(), np.ones(3) * np.array(scale)
    lib = {m.get("name") or Path(m.get("file")).stem: m for m in root.iter("mesh")}
    meshes, geoms, box = [], [], None
    body = next(b for b in root.iter("body") if b.get("name") == "object")
    for g in body.iter("geom"):
        pos = nums(g.get("pos", "0 0 0")) * scale
        if g.get("name") == "reg_bbox":
            half = nums(g.get("size")) * scale
            box = pos - half, pos + half
        elif g.get("class") not in ("visual", "region") and g.get("contype") != "0":
            quat = nums(g.get("quat", "1 0 0 0"))
            if g.get("type", "mesh" if g.get("mesh") else "sphere") == "mesh":
                m = lib[g.get("mesh")]
                own = nums(m.get("scale", "1 1 1")) * scale
                meshes.append((str(FILES / Path(path).parent / m.get("file")), own, nums(m.get("refpos", "0 0 0")), nums(m.get("refquat", "1 0 0 0"))))
                geoms.append((len(meshes) - 1, "mesh", None, pos, quat))
            else:
                geoms.append((None, g.get("type"), nums(g.get("size")) * scale[0], pos, quat))
    return meshes, geoms, box


def put(s, b, i, path, scale):
    """Give body `b` of the spec the shape of an object file. RoboCasa weighs the visible and the solid mesh, 100 kg/m3 each."""
    meshes, geoms, box = shape(path, scale)
    for k, (f, sc, rp, rq) in enumerate(meshes):
        m = s.add_mesh()
        m.name, m.file, m.scale, m.refpos, m.refquat = f"real_{i}_{k}", f, sc, rp, rq
    for j, (mesh, kind, size, pos, quat) in enumerate(geoms):
        g = b.add_geom(name=f"thing_{i}_{j}", pos=pos.tolist(), quat=quat.tolist(), density=200, friction=[0.95, 0.3, 0.1], condim=4,
                       solref=[0.004, 1], solimp=[0.998, 0.998, 0.001, 0.5, 2], rgba=[0.8, 0.5, 0.2, 1])
        g.type = getattr(mujoco.mjtGeom, "mjGEOM_" + kind.upper())
        if mesh is None:
            g.size[:len(size)] = size
        else:
            g.meshname = f"real_{i}_{mesh}"
    b.pos = [b.pos[0], b.pos[1], K.TOP + 0.003 - box[0][2]]


# plain_kitchen's build() with one line more: a target that is a RoboCasa object gets its shape there
_src = Path(K.__file__).read_text()
_src = _src[_src.index("def build("):_src.index("\n_INDEX = ")]
_old = "        for j, (t, size, p, q) in enumerate(geoms):\n"
assert _src.count(_old) == 1
_src = _src.replace(_old, "        if not geoms:\n            _put(s, b, i, *_file)\n            continue\n" + _old)


def kitchen(seed, senses=(), only=os.environ.get("ONLY", ""), **kw):
    cat, path, scale = pick(seed, only)
    name = cat.replace("_", " ")
    env = dict(K.__dict__, _put=put, _file=(path, scale))
    env["THINGS"] = {**K.THINGS, name: ([], 1.0, 0.05)}
    exec(compile(_src, "build", "exec"), env)
    keep, K.build = K.build, env["build"]
    try:
        w = K.PlainKitchen(seed, senses, target=name, **kw)
    finally:
        K.build = keep
    lo, hi = shape(path, scale)[2]
    w.scene.update(file=path, size=[round(float(v), 3) for v in hi - lo])
    return w
