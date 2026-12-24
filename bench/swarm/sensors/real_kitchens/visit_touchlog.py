#!/usr/bin/env python3
"""kitchen-setup's visit.py with the extra senses of g1_senses.py on the wire.

    MUJOCO_GL=egl $SIM/venv/bin/python visit_senses.py --senses lidar,imu --body DIR --layout 6 --out OUT [any option of visit.py]

VISIT names visit.py (default /home/user/kitchen-setup/visit.py). It is run as it is but for the one line that steps the world, which now also adds
state["senses"]. The frame files go where the head picture already is, so the body's jail needs no new opening. With --senses '' nothing is added.
With the lidar on, private/where.jsonl keeps the true pose next to the one the body works out for itself (a second copy of its whereabouts.py,
fed the same readings); the body never sees that file.
A wrist camera is drawn only when something but the robot is within its reach; else its picture is empty, as its depth would be anyway."""
import json
import os
import sys
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
VISIT = Path(os.environ.get("VISIT", "/home/user/kitchen-setup/visit.py"))
sys.path[:0] = [str(HERE)] if (HERE / "g1_senses.py").exists() else [str(HERE.parent)]
from g1_senses import SenseRig

GROUPS = (0, 1, 0, 0, 0, 0)         # RoboCasa: 0 is collision hulls, 1 is what one sees


class Senses:
    def __init__(self, names, seed):
        self.names, self.seed, self.rig, self.model = tuple(n for n in names.split(",") if n), seed, None, None
        self.double = None
        body = Path(sys.argv[sys.argv.index("--body") + 1]).resolve()
        if {"lidar", "imu"} <= set(self.names) and (body / "whereabouts.py").exists():
            sys.path.append(str(body))
            from whereabouts import Whereabouts
            self.double = Whereabouts()

    def __call__(self, w, state):
        if not self.names:
            return state
        m, d = w.env.sim.model._model, w.env.sim.data._data
        if m is not self.model:                       # a new scene
            if self.rig:
                self.rig.close()
            self.model, folder = m, Path("view/retina").resolve()
            self.rig = SenseRig(m, d, self.names, [self.seed, w.ep], str(folder), ray_groups=GROUPS, scene_option=w._vopt)
            for f in self.rig.files.values():
                f.path = f"/live/retina/{Path(f.path).name}"
            if self.rig.wrist:
                self.only_near(self.rig.wrist)
        state["senses"] = self.rig.step(state["tick"])
        if self.rig.tactile and state["tick"] % 5 == 0:
            self.touches(m, d, state)
        if self.double:
            self.compare(state)
        return state

    def touches(self, m, d, state):
        """private/touch.jsonl: what really presses on each hand, next to what its cells say."""
        w, true = np.zeros(6), [0.0, 0.0]
        for i in range(d.ncon):
            c = d.contact[i]
            a, b = c.geom1 in self.rig.tactile.hand, c.geom2 in self.rig.tactile.hand
            if a != b:
                mujoco.mj_contactForce(m, d, i, w)
                h, body = self.rig.tactile.hand[int(c.geom1 if a else c.geom2)]
                true[h] += w[0]
        t = state["senses"].get("tactile")
        if t and (max(true) > 0.2 or sum(t["l"]) + sum(t["r"]) > 0.2):
            with open("private/touch.jsonl", "a") as f:
                f.write(json.dumps({"tick": state["tick"], "true": [round(v, 2) for v in true], "cells": [round(sum(t["l"]), 2), round(sum(t["r"]), 2)]}) + "\n")

    def compare(self, state):
        note, b = dict(state["senses"]), state["body"]
        if "lidar" in note:
            note["lidar"] = {**note["lidar"], "path": f"view/retina/{Path(note['lidar']['path']).name}"}
        mine = {**state, "senses": note, "body": dict(b), "spatial": dict(state.get("spatial") or {})}
        self.double.observe(mine)
        if state["tick"] % 50 == 0:
            with open("private/where.jsonl", "a") as f:
                f.write(json.dumps({"tick": state["tick"], "ep": state["ep"], "ready": self.double.ready, "true": [*b["pelvis_pos"], *b["pelvis_quat"]],
                                    "mine": [*mine["body"]["pelvis_pos"], *mine["body"]["pelvis_quat"]], "frames": self.double.frames, "lost": self.double.lost}) + "\n")

    @staticmethod
    def only_near(cam):
        draw, (w, h), g = cam.shoot, cam.cfg.size, np.zeros(1, np.int32)
        blank = np.zeros((h, w, 3), np.uint8), np.zeros((h, w), np.uint16)
        groups = np.array(GROUPS, np.uint8)

        def shoot(d, side):
            m, b = cam.m, cam.link[side]
            R, p = cam.pose[side]
            T = d.xmat[b].reshape(3, 3)
            R, p = T @ R, d.xpos[b] + T @ p
            for x, y in ((0, 0), (0.7, 0.4), (-0.7, 0.4), (0.7, -0.4), (-0.7, -0.4)):
                u = R @ np.array([x, y, -1.0])
                hit = mujoco.mj_ray(m, d, p, u / np.linalg.norm(u), groups, 1, b, g)
                if 0 <= hit < cam.cfg.far * 1.4 and not (m.body(m.geom_bodyid[g[0]]).name or "").startswith(("robot0", "gripper0")):
                    return draw(d, side)
            return blank
        cam.shoot = shoot


if __name__ == "__main__":
    k = sys.argv.index("--senses")
    names = sys.argv[k + 1]
    del sys.argv[k:k + 2]
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 777
    source, line = VISIT.read_text(), "s = w.step(); clock.ticks += 1"
    assert source.count(line) == 1, "visit.py has changed"
    exec(compile(source.replace(line, "s = SENSES(w, w.step()); clock.ticks += 1"), str(VISIT), "exec"), {"__name__": "__main__", "__file__": str(VISIT), "SENSES": Senses(names, seed)})
