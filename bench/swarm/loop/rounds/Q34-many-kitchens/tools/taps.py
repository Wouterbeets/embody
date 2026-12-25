#!/usr/bin/env python3
"""How the taps of the tuning styles move: no robot, no scene, one line per sink. Run with the simulator's Python.

`moves` is where a point on the lever goes for the first 0.4 rad (the tap counts as on from there), in the sink's own axes: x right, y away from whoever stands before it, z up."""
import json
import os
import sys
from pathlib import Path

import mujoco
import numpy as np
import robocasa
import yaml

import split

A = Path(robocasa.__path__[0]) / "models/assets"
seen = {}
for s in split.TUNE["styles"] if len(sys.argv) < 2 else map(int, sys.argv[1:]):
    assert s in split.TUNE["styles"], "not a tuning style"
    name = yaml.safe_load(next((A / "scenes/kitchen_styles").glob(f"*/style{s:03d}.yaml")).read_text())["sink"]
    seen.setdefault(name, []).append(s)
for name, styles in seen.items():
    path = next(p for p in (A / "fixtures/sinks").rglob("model.xml") if p.parent.name == name)
    m = mujoco.MjModel.from_xml_path(str(path)); d = mujoco.MjData(m)
    j = next(i for i in range(m.njnt) if m.joint(i).name.endswith("handle_joint"))
    mujoco.mj_forward(m, d)
    b = m.jnt_bodyid[j]
    kids = {b}
    for i in range(b + 1, m.nbody):
        if m.body_parentid[i] in kids: kids.add(i)
    pts = []
    for g in range(m.ngeom):
        if m.geom_bodyid[g] in kids and m.geom_contype[g]:
            R, p, h = d.geom_xmat[g].reshape(3, 3), d.geom_xpos[g], m.geom_aabb[g]
            pts += [p + R @ (h[:3] + np.array(q) * h[3:]) for q in np.ndindex(3, 3, 3) for q in [np.array(q) - 1]]
    pts = np.array(pts); lo, hi = pts.min(0), pts.max(0); top = pts[np.argmax(np.linalg.norm(np.cross(pts - d.xanchor[j], d.xaxis[j]), axis=1))]
    ax, an = d.xaxis[j], d.xanchor[j]
    c, si = np.cos(0.4), np.sin(0.4); v = top - an
    moved = v * c + np.cross(ax, v) * si + ax * (ax @ v) * (1 - c) - v
    dof = m.jnt_dofadr[j]
    print(json.dumps(dict(sink=name, styles=styles, axis=ax.round(2).tolist(), lever_from_hinge=v.round(3).tolist(), moves=moved.round(3).tolist(), size=(hi - lo).round(3).tolist(), range=m.jnt_range[j].round(2).tolist(),
                          damping=round(float(m.dof_damping[dof]), 3), friction=round(float(m.dof_frictionloss[dof]), 3), stiffness=round(float(m.jnt_stiffness[j]), 3))))
