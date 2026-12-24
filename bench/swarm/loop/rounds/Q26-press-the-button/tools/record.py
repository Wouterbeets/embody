#!/usr/bin/env python3
"""The kitchen track's one_task.py plus a referee's notebook for the microwave button. The body sees nothing of it.

OUT/private/truth.jsonl   every 50 ticks: true places of start button, stop button and handle, the right hand's site, what the right hand touches
OUT/private/eye.jsonl     with RECORD_EYE=1: the state that came with every head picture, and in eye.bin the pictures (zlib), for tools/replay_eye.py
"""
import json
import os
import sys
import zlib
from pathlib import Path

KIT = Path(__file__).resolve().parents[3] / "kit/kitchen/one_task.py"


def notebook(world):
    import mujoco
    step, fh = world.RoboCasaG1World.step, open("private/truth.jsonl", "w")
    eye = (open("private/eye.jsonl", "w"), open("private/eye.bin", "wb")) if os.environ.get("RECORD_EYE") == "1" else None
    shot, last = {}, [None, None]
    publish = world.DualRetinaWriter.publish

    def kept(self, rgb):
        shot["rgb"] = rgb[:, :320].tobytes()
        return publish(self, rgb)

    world.DualRetinaWriter.publish = kept

    def watched(self):
        s = step(self)
        env = self.env
        m, d = env.sim.model._model, env.sim.data._data
        if eye and s["retina"]["seq"] != last[0]:
            last[0] = s["retina"]["seq"]
            z = zlib.compress(shot["rgb"], 1)
            at = eye[1].tell()
            eye[1].write(z)
            eye[0].write(json.dumps({"at": at, "n": len(z), "state": s}, separators=(",", ":")) + "\n")
        fx = getattr(env, "microwave", None)
        if fx is None:
            return s
        if last[1] is not env:
            last[1] = env
            shot["geoms"] = {k: mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, f"{fx.naming_prefix}{k}") for k in ("start_button", "stop_button")}
            shot["handle"] = next((g for g in range(m.ngeom) if fx.handle_name in m.geom(g).name + m.body(m.geom_bodyid[g]).name), -1)
            shot["hand"] = {g for part in env.robots[0].gripper["right"].contact_geoms for g in [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, part)] if g >= 0}
            size = {k: [round(float(x), 4) for x in m.geom_size[g]] for k, g in shot["geoms"].items() if g >= 0}
            fh.write(json.dumps({"tick": s["tick"], "size": size, "yaw": round(float(getattr(fx, "rot", 0.0)), 3), "xml": str(getattr(fx, "folder", ""))[-60:]}) + "\n")
        hits = set()
        for c, (g, h) in enumerate(d.contact.geom[:d.ncon].tolist()):
            if g in shot["hand"] or h in shot["hand"]:
                o = h if g in shot["hand"] else g
                if o not in shot["hand"]:
                    hits.add(m.geom(o).name or m.body(m.geom_bodyid[o]).name)
                    if o == shot["geoms"]["start_button"] or fx.naming_prefix in m.geom(o).name + m.body(m.geom_bodyid[o]).name:
                        shot["met"] = [round(float(x), 4) for x in d.contact.pos[c]]         # where on the oven the finger was
        shot.setdefault("hits", set()).update(hits)
        if s["tick"] % 50 == 0:
            out = {"tick": s["tick"], "l": s["body"]["l_hand"], "r": s["body"]["r_hand"], "ok": s["task"]["success"], "on": bool(fx.get_state()["turned_on"])}
            for k, g in (*shot["geoms"].items(), ("handle", shot["handle"])):
                if g >= 0:
                    out[k] = [round(float(x), 3) for x in d.geom_xpos[g]]
            out["hits"] = sorted(shot.pop("hits"))
            if "met" in shot:
                out["met"] = shot.pop("met")
            fh.write(json.dumps(out) + "\n")
            fh.flush()
        return s

    world.RoboCasaG1World.step = watched


text = KIT.read_text()
at = '"PATCH": patch}'
assert text.count(at) == 1
exec(compile(text.replace(at, '"PATCH": lambda w, o: (patch(w, o), NOTEBOOK(w))}'), str(KIT), "exec"), {"__name__": "__main__", "__file__": str(KIT), "NOTEBOOK": notebook})
