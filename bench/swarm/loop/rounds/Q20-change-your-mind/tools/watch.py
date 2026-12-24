#!/usr/bin/env python3
"""Q13's one_task.py plus a referee's notebook for drawers and taps. The body sees nothing of it.

OUT/private/truth.jsonl, every 50 ticks: the target's joint, every other drawer or door that has moved, and what each hand touches.
OUT/private/target.json: the true place and size of the handle, once.
"""
import json
import os
import shutil
import time
from pathlib import Path

here = Path(__file__).resolve().parents[2] / "Q13-kitchen-track/candidate/kitchen/one_task.py"


class Post:
    """Carries the body's questions (task.stuck) to a mind and the answers back, as visit/mind/ask-N.json, ask-N.png and answer-N.json
    (or in the folder MINDBOX, when the mind sits at another machine).
    An answer always takes effect THINK ticks after the question, however fast or slow the mind was: the world waits for it there.
    MIND=list shows the attempts; MIND=nolist asks the same questions without them."""
    THINK = 15000                       # 30 s

    def __init__(self, show, header):
        self.show, self.header, self.log, self.due, self.seen = show, header, None, [], []
        self.kept = Path("mind"); self.kept.mkdir()         # what was asked and answered stays with the visit
        self.box = Path(os.environ.get("MINDBOX") or "mind"); self.box.mkdir(parents=True, exist_ok=True)

    def keep(self, name):
        if not self.box.samefile(self.kept):
            shutil.copyfile(self.box / name, self.kept / name)

    def tick(self, w, t):
        if t % 1000 == 0:
            self.seen = [*self.seen[-3:], self.sight(w)]
        if t % 100:
            return
        if self.log is None:
            f = Path("state/events.jsonl")
            self.log = open(f) if f.exists() else None
            self.part = ""
        for line in (self.log or ()):
            self.part += line
            if not self.part.endswith("\n"):
                break
            line, self.part = self.part, ""
            if '"task.stuck"' in line:
                e = json.loads(line)
                if e.get("name") == "task.stuck":
                    self.ask(w, e["payload"])
        for d in [d for d in self.due if t >= d[0]]:
            f = self.box / f"answer-{d[1]}.json"
            end = time.time() + 3600
            while not f.exists() and time.time() < end:
                time.sleep(0.2)
            if f.exists():
                time.sleep(0.5)
                a = json.loads(f.read_text())
                self.keep(f.name)
                tmp = Path(f"state/inbox/mind-{d[1]}.tmp")
                tmp.write_text(json.dumps({"name": "task.advice", "payload": {**a, "request": d[1]}}) + "\n")
                tmp.rename(tmp.with_suffix(".jsonl"))
            self.due.remove(d)

    def sight(self, w):
        import numpy as np
        a = np.frombuffer(bytes(w.retina._mm[self.header:]), np.uint8)[:w.panel_h * w.panel_w * w.n_panels * 3]
        return a.reshape(w.panel_h, -1, 3)[:, :w.panel_w]           # the head camera only: the other panels are the referee's

    def ask(self, w, p):
        import numpy as np
        from PIL import Image
        n = p["request"]
        if self.show == "nolist":
            p = {k: v for k, v in p.items() if k not in ("tries", "struck")}
        strip = np.concatenate([*self.seen[-2:], self.sight(w)], axis=1)
        im = Image.fromarray(strip)
        im.resize((im.width * 2, im.height * 2)).save(self.box / f"ask-{n}.png")
        tmp = self.box / f"ask-{n}.tmp"
        tmp.write_text(json.dumps(p, indent=1))
        tmp.rename(tmp.with_suffix(".json"))
        self.keep(f"ask-{n}.png"); self.keep(f"ask-{n}.json")
        self.due.append((p["tick"] + self.THINK, n))


def notebook(world):
    step, fh, memo = world.RoboCasaG1World.step, open("private/truth.jsonl", "w"), {}
    post = Post(os.environ["MIND"], world.RETINA_HDR_SIZE) if os.environ.get("MIND") else None

    def watched(self):
        if os.environ.get("OPEN") and not memo.get("opened"):      # to try a motion on a drawer that is already partly open; never in a scored trial
            memo["opened"] = True
            m, d = self.env.sim.model._model, self.env.sim.data._data
            j = m.joint(next(m.joint(j).name for j in range(m.njnt) if m.joint(j).name.startswith(self.env.drawer.naming_prefix)))
            d.qpos[m.jnt_qposadr[j.id]] = -float(os.environ["OPEN"])
        s = step(self)
        if post:
            post.tick(self, s["tick"])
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
