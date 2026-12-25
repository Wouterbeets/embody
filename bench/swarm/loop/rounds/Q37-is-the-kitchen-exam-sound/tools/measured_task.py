#!/usr/bin/env python3
"""The kit's one_task.py, which also writes down the thing the task is about: thing.jsonl in the visit's folder, ten times a second.

Each line: tick, done, touched (has the robot touched that fixture or object yet), and the task's own quantity (door angles as a share
of their range, the handle's angle, the button, the object's place). BLIND=1 draws no pictures, for bodies that never look at them.
The physics and the score are the kit's own.
"""
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plain as plain_scene

KIT = Path(os.environ.get("EMBODY", "/home/user/embody")) / "bench/swarm/loop/kit/kitchen/one_task.py"


def add(world, ow):
    import numpy as np
    if os.environ.get("BLIND") == "1":      # no pictures: 1 GB a trial instead of 3
        from unittest.mock import MagicMock
        plain_scene.without_textures()
        make, load = world.robosuite.make, world.RoboCasaG1World._load_task
        world.robosuite.make = lambda *a, **k: make(*a, **dict(k, has_offscreen_renderer=False))
        world.mujoco.Renderer = MagicMock()

        def unseen(self, idx):
            load(self, idx)
            self.env.sim._render_context_offscreen = MagicMock()        # the kit frees this one

        world.RoboCasaG1World._load_task = unseen
    PATCH(world, ow)        # the kit's own four savings
    if os.environ.get("BLIND") == "1":
        world.RoboCasaG1World._render_retina = lambda self: None
    out, seen, step = open("thing.jsonl", "w"), {"ids": None, "touched": None, "by": ""}, world.RoboCasaG1World.step

    def plain(x):
        return {k: plain(v) for k, v in x.items()} if isinstance(x, dict) else round(float(x), 4) if isinstance(x, (float, np.floating)) else x if isinstance(x, (str, bool, int)) else str(x)

    def fixture(e):
        return next((getattr(e, n) for n in ("fxtr", "drawer", "sink", "microwave", "coffee_machine") if getattr(e, n, None) is not None), None)

    def quantity(e):
        name = type(e).__name__
        if name in ("OpenMicrowave", "OpenCabinet"):
            return e.fxtr.get_joint_state(e, e.fxtr.door_joint_names)
        if name == "OpenDrawer":
            return fixture(e).get_door_state(env=e)
        if name == "TurnOnSinkFaucet":
            return e.sink.get_handle_state(env=e)
        if name in ("StartCoffeeMachine", "TurnOnMicrowave"):
            return fixture(e).get_state()
        at = e.sim.data.body_xpos[e.obj_body_id["obj"]]
        return {"x": at[0], "y": at[1], "z": at[2]}

    def watched(self):
        e, m, d = self.env, self.env.sim.model._model, self.env.sim.data._data
        s = step(self)
        if self.env is not e:           # held: the world has moved on
            return s
        if seen["ids"] is None:
            name = [m.body(b).name for b in m.geom_bodyid]
            mark = "obj_" if type(e).__name__ == "PickPlaceCounterToSink" else fixture(e).name
            seen["ids"] = np.array([n.startswith(mark) for n in name]), np.array([n.startswith(("robot0_", "gripper0_")) for n in name]), name
        thing, robot, name = seen["ids"]
        if seen["touched"] is None and d.ncon:
            g = d.contact.geom[:d.ncon]
            hit = np.flatnonzero(robot[g[:, 0]] & thing[g[:, 1]] | thing[g[:, 0]] & robot[g[:, 1]])
            if len(hit):
                pair = g[hit[0]]
                seen["touched"], seen["by"] = s["tick"], " ".join(name[i] or "-" for i in pair)
        if s["tick"] % 50 == 0 or s["tick"] == 1:
            out.write(json.dumps({"tick": s["tick"], "done": s["task"]["success"], "touched": seen["touched"], "by": seen["by"], "thing": plain(quantity(e))}) + "\n")
            out.flush()
        return s

    world.RoboCasaG1World.step = watched


text = KIT.read_text()
text, n = re.subn(r'"PATCH": patch\}', '"PATCH": patch, "ADD": ADD}', text)
assert n == 1
text = text.replace('"PATCH(world, ow); "', '"ADD(world, ow); "')
assert '"ADD(world, ow); "' in text
sys.argv[0] = str(KIT)
exec(compile(text.replace("text = VISIT.read_text()", "ADD.__globals__['PATCH'] = patch\ntext = VISIT.read_text()", 1), str(KIT), "exec"),
     {"__name__": "__main__", "__file__": str(KIT), "ADD": add})
