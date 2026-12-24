"""The kitchen champion's legs on a bare floor: its get-up policy, then its walking policy.

Weights and policy code are copied unchanged from bench/kitchen60/runs/2-unknown-k54/body.
This file only decides which of the two owns the body.
"""
import json
import math
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if not (HERE / "libloco_net.so").exists():
    subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(HERE / "libloco_net.so"),
                    str(HERE / "loco_net.c"), "-lm"], check=True)

from loco_policy import PolicyRunner, mirror_state   # noqa: E402
from robot_core import RobotModel, is_down, mirror   # noqa: E402


class Controller:
    STABLE, SPELL = 100, 1250       # as in the champion's GetUp rung

    def __init__(self, spec):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fh:
            json.dump(spec, fh)
            fh.flush()
            self.robot = RobotModel(fh.name)
        lo, hi = self.robot.q_min, self.robot.q_max
        self.up, self.walk = PolicyRunner("getup_policy", lo, hi), PolicyRunner("loco_policy", lo, hi)
        self.down, self.good, self.low, self.flip = True, 0, 0, False
        self.note = None

    def act(self, s):
        b, m = s["body"], s["motors"]
        z, fn = b["pelvis_pos"][2], b["foot_fn"]
        if is_down(z, b["upright"], sum(fn)):
            if not self.down:
                self.up.reset()
                self.low, self.flip = 0, False
            self.down, self.good = True, 0
            self.low = self.low + 1 if z < .45 else 0
            if self.low >= self.SPELL:
                self.low, self.flip = 0, not self.flip
                self.up.reset()
        elif self.down:
            v, w = b["pelvis_vel"], b["pelvis_angvel"]
            calm = z > .66 and b["upright"] > .92 and math.hypot(v[0], v[1]) < .5 and math.hypot(w[0], w[1]) < 1. and min(fn) > 5.
            self.good = self.good + 1 if calm else 0
            if self.good >= self.STABLE:
                self.down = False
                self.walk.reset()
        run = self.up if self.down else self.walk
        self.note = "getup" if self.down else "walk"
        if self.down:
            q = run.step(mirror_state(s) if self.flip else s) + [0.] * 14
            q = mirror(q) if self.flip else q
        else:
            q = run.step(s, s["goal"]) + [0.] * 14
        u = self.robot.act(q, run.net.kp, run.net.kd, m["q"], m["dq"])
        if not self.down:       # the only change to the champion: the torso takes up the pelvis' yaw wobble
            u["tau"][12] = max(-60., min(60., 40. * (b["pelvis_angvel"][2] - s["goal"][2])))
        return u
