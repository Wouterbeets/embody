"""Puts the grown estimate of place, heading and speed (where.py) where the state line carries the simulator's own.

    p = Pose(); state = p.tick(state)        a new line with body.pelvis_*, upright, l_foot and r_foot rewritten; everything else as it came

The room's origin is then the pelvis on the first tick of a scene. Without an IMU the line passes unchanged. POSE=state turns it off.
"""
import os

import numpy as np

import kin
from where import SOLE, Where

LEGS = kin.chain(*SOLE)


class Pose:
    def __init__(self):
        self.where, self.scene, self.off = None, None, os.environ.get("POSE") == "state"
        self.last, self.seed = None, None                    # the newest answer of where.py; where a restarted body was

    def tick(self, state):
        if self.off or "imu" not in (state.get("senses") or {}):
            return state
        scene = (state.get("ep", 0), state.get("task", {}).get("name", ""))
        if self.where is None or scene != self.scene:        # put down somewhere else: nothing known about it
            self.where, self.scene = Where(), scene
            if self.seed:
                self._put(state, *self.seed)
        w = self.last = self.where.tick(state)
        R, p = w["R"], w["pos"]
        _, at = kin.links(state["motors"]["q"], only=LEGS)
        l, r = (p + R @ at[k] for k in SOLE)
        return {**state, "body": {**state["body"], "pelvis_pos": p.tolist(), "pelvis_quat": list(map(float, w["quat"])), "pelvis_vel": w["vel"].tolist(),
                                  "pelvis_angvel": list(map(float, state["senses"]["imu"]["gyro"])), "upright": float(R[2, 2]),
                                  "l_foot": l.tolist(), "r_foot": r.tolist()}}

    def _put(self, state, pos, yaw):
        """Carries on in the frame from before a restart: what the modules remember is written in it."""
        w, self.seed = self.where, None
        a = w.tick(state)
        w.D = kin.exp_mat(np.array((0.0, 0.0, yaw - a["yaw"]))) @ w.D
        w.R = w.D @ w.Ri
        w.p = np.array(pos) + w.R @ kin.IMU_POS
        w.past.clear()

    def record(self):
        return self.last and [self.last["pos"].tolist(), self.last["yaw"]]

    def restore(self, r):
        self.seed = r
