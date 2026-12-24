"""plain_kitchen.py with joints as imperfect as real ones may be. All options of plain_kitchen.py, and --fair-no-touch for the grasp without cells.

    python rough_joints.py --body DIR --seed 700 --senses tactile

- Arms: every encoder is off by an angle of its own for the whole trial, normal with 0.7 degrees, at most 1.5. That is the size found on the TALOS
  humanoid (arXiv 2507.16369) and the setting of the wrist-camera test, drawn the same way (sensors-wrist/play.py --joint 0.7).
- Fingers: what the encoders say wanders by 0.01 rad, forgotten after half a second (the setting of when-senses-matter/real_bench.py),
  and every finger joint has dry friction of its own between 0.02 and 0.15 N m, against 0.01 in the clean kitchen. These two are guesses.
No published figure for the G1 or the Dex3-1 was found. An encoder error stands between the joint and everything outside it: what the body reads, and
what the motor holds when it is told an angle. The body is not told about any of this. Same seed, same errors in every arm.
"""
import math
import os
import sys

FAIR = "--fair-no-touch" in sys.argv
if FAIR:
    sys.argv.remove("--fair-no-touch")
    os.environ["GRASP"] = "blind"

import numpy as np

import plain_kitchen
from g1_senses import DT

ARM, WANDER, FORGET, FRICTION = 0.7, 0.01, 0.5, (0.02, 0.15)


def roughen(world, seed):
    off = np.zeros(43)
    off[15:29] = np.clip(np.random.default_rng([seed, 61]).normal(0, ARM, 14), -1.5, 1.5) * math.pi / 180
    r = np.random.default_rng([seed, 62])
    world.m.dof_frictionloss[world.va[29:43]] = r.uniform(*FRICTION, 14)
    shake, keep, step = r.normal(size=14), math.exp(-DT / FORGET), world.step

    def through(act=None):
        if act and act.get("q") is not None:
            act = {**act, "q": np.asarray(act["q"], float) - off}
        state = step(act)
        told = world.cmd["q"] + off                     # what the body had asked for, in its own angles
        shake[:] = keep * shake + math.sqrt(1 - keep * keep) * r.normal(size=14)
        off[29:43] = WANDER * shake
        state["motors"]["q"] = [round(float(v), 4) for v in world.d.qpos[world.qa] + off]
        state["applied"]["q"] = told.tolist()
        return state
    world.step = through


made = plain_kitchen.Player.__init__


def init(self, world, body_dir, seed=0):
    roughen(world, seed)
    made(self, world, body_dir, seed)
    if FAIR:                                            # the rule of sensors-hands/bench_fair.py
        servo = self.body.ctx.modules["task"].servo
        keep = servo._empty
        servo._empty = lambda state: False if servo.from_above else keep(state)


plain_kitchen.Player.__init__ = init
if __name__ == "__main__":
    plain_kitchen.main()
