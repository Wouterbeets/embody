#!/usr/bin/env python3
"""The frozen visit.py with the same arguments and the same results, cheaper for a single task. It runs visit.py's own text and swaps four parts:

- the head camera skips what is outside its view (no light here casts shadows), so every pixel stays the same
- foot forces and the fixtures' touch tests look only at the contacts that matter, instead of looping over all of them
- after the last task is held, the next scene isn't loaded: nobody would play it
- the textures of robosuite's own unused renderer are dropped, which takes a trial from 4.1 to 2.8 GB

ONE_TASK_CHECK=1 also computes the old answer every time and stops at the first difference.
"""
import ctypes
import gc
import os
import sys
from pathlib import Path

VISIT = Path(os.environ.get("EMBODY", "/home/user/embody")) / "bench/swarm/kitchens/setup/visit.py"
CHECK = os.environ.get("ONE_TASK_CHECK") == "1"


def patch(world, ow):
    import mujoco
    import numpy as np
    from robosuite.environments.base import MujocoEnv

    # ---- the camera: hide geoms whose bounding sphere lies outside the view cone
    whole = world.RoboCasaG1World._render_retina

    def culled(self):
        m, d = self.env.sim.model._model, self.env.sim.data._data
        cam = m.camera(self.head_cam).id
        rel = (d.geom_xpos - d.cam_xpos[cam]) @ d.cam_xmat[cam].reshape(3, 3)     # camera frame: x right, y up, looking along -z
        tan = np.tan(np.radians(m.cam_fovy[cam]) / 2)
        r, deep, out = m.geom_rbound * 1.01 + 1e-3, -rel[:, 2], np.zeros(m.ngeom, bool)
        for side, t in ((rel[:, 0], tan * self.panel_w / self.panel_h), (rel[:, 1], tan)):
            out |= np.abs(side) - deep * t > r * np.hypot(1, t)
        out |= deep < -r
        out &= m.geom_rbound > 0                                                   # a plane has no size
        keep = m.geom_group.copy()
        if CHECK:
            whole(self)
            before = bytes(self.retina._mm[world.RETINA_HDR_SIZE:])
        m.geom_group[out] = 0                                                      # the runner already hides group 0
        try:
            whole(self)
        finally:
            m.geom_group[:] = keep
        if CHECK and bytes(self.retina._mm[world.RETINA_HDR_SIZE:]) != before:
            raise AssertionError("the culled picture differs")

    world.RoboCasaG1World._render_retina = culled

    # ---- contacts: the same sums over the same contacts in the same order
    slow_feet, wrench = world._foot_normal_forces, np.zeros(6)

    def feet(sim, info):
        m, d = sim.model._model, sim.data._data
        left, right, sums = info["l_foot_geoms"], info["r_foot_geoms"], [0.0, 0.0]
        pairs = d.contact.geom[:d.ncon]
        for i in np.flatnonzero(np.isin(pairs, [*left, *right]).any(axis=1)):
            g, h = pairs[i]
            mujoco.mj_contactForce(m, d, i, wrench)
            f = max(0.0, float(wrench[0]))
            for k, foot in enumerate((left, right)):
                if g in foot or h in foot:
                    sums[k] += f
        out = round(sums[0], 1), round(sums[1], 1)
        assert not CHECK or out == slow_feet(sim, info)
        return out

    world._foot_normal_forces = feet

    slow_touch = MujocoEnv.check_contact

    def touch(self, geoms_1, geoms_2=None):
        """Almost always nothing touches: rule that out on the contact list at once, and leave the rest to the original."""
        if type(geoms_2) is str:
            m, d = self.sim.model._model, self.sim.data._data
            g = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, geoms_2)
            if g < 0 or not (d.contact.geom[:d.ncon] == g).any():
                assert not CHECK or not slow_touch(self, geoms_1, geoms_2)
                return False
        return slow_touch(self, geoms_1, geoms_2)

    MujocoEnv.check_contact = touch

    # ---- one scene is enough
    load = world.RoboCasaG1World._load_task

    def load_once(self, idx):
        if len(self.tasks_done) == len(self.tasks):
            self.ep += 1            # what the runner reads as "held"
            return
        load(self, idx)
        spare = self.env.sim._render_context_offscreen      # robosuite's own renderer, never used here, holds a second copy of every texture
        spare.gl_ctx.make_current()
        spare.con.free()                                    # only the textures: closing its GL context as well turns our own camera black
        self._renderer._gl_context.make_current()
        gc.collect()
        ctypes.CDLL(None).malloc_trim(0)

    world.RoboCasaG1World._load_task = load_once


text = VISIT.read_text()
at = "style = a.style if a.style is not None else a.layout\n"
assert text.count(at) == 1
sys.argv[0] = str(VISIT)
exec(compile(text.replace(at, "PATCH(world, ow); " + at), str(VISIT), "exec"), {"__name__": "__main__", "__file__": str(VISIT), "PATCH": patch})
