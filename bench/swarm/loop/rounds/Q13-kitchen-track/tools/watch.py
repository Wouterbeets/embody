#!/usr/bin/env python3
"""one_task.py plus a referee's notebook, to find out why a body misses. The body sees nothing of it.

Writes OUT/private/truth.jsonl every 50 ticks: door angles as a share of fully open, the true place of the button (and once of the
handles) in the world, both hands, and whether anything touches the button (only the right hand can press a button here).
"""
import json
import sys
from pathlib import Path

here = Path(__file__).resolve().parents[1] / "candidate/kitchen/one_task.py"


def notebook(world):
    import numpy as np
    step, fh = world.RoboCasaG1World.step, open("private/truth.jsonl", "w")

    def watched(self):
        s = step(self)
        if s["tick"] % 50 == 0:
            env = self.env
            m, d = env.sim.model._model, env.sim.data._data
            out = {"tick": s["tick"], "task": s["task"]["name"], "l": s["body"]["l_hand"], "r": s["body"]["r_hand"], "ok": s["task"]["success"]}
            fx = next((getattr(env, k) for k in ("fxtr", "microwave", "coffee_machine", "drawer") if hasattr(env, k)), None)
            if fx is not None:
                doors = getattr(fx, "door_joint_names", None)
                if doors:
                    out["open"] = {k: round(float(v), 3) for k, v in fx.get_joint_state(env, doors).items()}
                    out["hinge"] = {k: round(float(env.sim.data.get_joint_qpos(k)), 3) for k in doors}
                if hasattr(fx, "get_state"):
                    try:
                        out["on"] = bool(fx.get_state()["turned_on"])
                    except (TypeError, KeyError):
                        pass
                start = [g for g in range(m.ngeom) if m.geom(g).name.startswith(fx.naming_prefix) and "start_button" in m.geom(g).name]
                if start:
                    g = start[0]
                    out["button"] = [round(float(x), 3) for x in d.geom_xpos[g]]
                    out["press"] = bool((d.contact.geom[:d.ncon] == g).any())
            grips = {m.geom(g).name: g for g in range(m.ngeom) if fx is not None and "handle" in m.geom(g).name + m.body(m.geom_bodyid[g]).name
                     and (m.geom(g).name + m.body(m.geom_bodyid[g]).name).startswith(fx.naming_prefix)} if s["tick"] == 50 else {}
            if grips:
                out["grips"] = {n: [round(float(x), 3) for x in d.geom_xpos[g]] for n, g in grips.items()}
            if hasattr(env, "sink"):
                try:
                    out["handle"] = round(float(env.sink.get_handle_state(env)["handle_joint"]), 3)
                except KeyError:
                    pass
            fh.write(json.dumps(out) + "\n")
            fh.flush()
        return s

    world.RoboCasaG1World.step = watched


text = here.read_text()
at = '"PATCH": patch}'
assert text.count(at) == 1
text = text.replace(at, '"PATCH": lambda w, o: (patch(w, o), NOTEBOOK(w))}')
exec(compile(text, str(here), "exec"), {"__name__": "__main__", "__file__": str(here), "NOTEBOOK": notebook})
