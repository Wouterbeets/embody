#!/usr/bin/env python3
"""Q13's one_task.py plus a referee's notebook for drawers and taps. The body sees nothing of it.

OUT/private/truth.jsonl, every 50 ticks: the target's joint, every other drawer or door that has moved, and what each hand touches.
OUT/private/target.json: the true place and size of the handle, once.
"""
import json
from pathlib import Path

here = Path(__file__).resolve().parents[2] / "Q13-kitchen-track/candidate/kitchen/one_task.py"


def notebook(world):
    step, fh, memo = world.RoboCasaG1World.step, open("private/truth.jsonl", "w"), {}

    def watched(self):
        s = step(self)
        if s["tick"] % 50 == 0:
            env = self.env
            m, d = env.sim.model._model, env.sim.data._data
            if memo.get("m") is not m:
                memo.clear(); memo["m"] = m
                fx = next(getattr(env, k) for k in ("drawer", "sink", "fxtr", "microwave", "coffee_machine") if hasattr(env, k))
                pre = fx.naming_prefix
                memo["j"] = {j: m.joint(j).name for j in range(m.njnt) if m.jnt_type[j] in (2, 3) and not m.joint(j).name.startswith(("robot", "gripper"))}
                memo["mine"] = {j for j, n in memo["j"].items() if n.startswith(pre)}
                memo["zero"] = {j: float(d.qpos[m.jnt_qposadr[j]]) for j in memo["j"]}
                memo["body"] = [m.body(i).name for i in range(m.nbody)]
                hs = [g for g in range(m.ngeom) if memo["body"][m.geom_bodyid[g]].startswith(pre) and "handle" in memo["body"][m.geom_bodyid[g]]]
                Path("private/target.json").write_text(json.dumps(dict(fixture=pre, lang=self.lang, handle=[[round(float(v), 3) for v in d.geom_xpos[g]] for g in hs][:8])))
            q = {n: round(float(d.qpos[m.jnt_qposadr[j]]) - memo["zero"][j], 3) for j, n in memo["j"].items()}
            touch = set()
            for a, b in d.contact.geom[:d.ncon]:
                x, y = memo["body"][m.geom_bodyid[a]], memo["body"][m.geom_bodyid[b]]
                if y.startswith("gripper"): x, y = y, x
                if x.startswith("gripper") and not y.startswith(("gripper", "robot")): touch.add(x[9] + ">" + y)
            fh.write(json.dumps(dict(tick=s["tick"], ok=s["task"]["success"], mine={memo["j"][j]: q[memo["j"][j]] for j in memo["mine"]},
                                     other={n: v for j, n in memo["j"].items() if j not in memo["mine"] and abs(v := q[n]) > 0.02}, touch=sorted(touch))) + "\n")
            fh.flush()
        return s

    world.RoboCasaG1World.step = watched


text = here.read_text()
at = '"PATCH": patch}'
assert text.count(at) == 1
text = text.replace(at, '"PATCH": lambda w, o: (patch(w, o), NOTEBOOK(w))}')
exec(compile(text, str(here), "exec"), {"__name__": "__main__", "__file__": str(here), "NOTEBOOK": notebook})
