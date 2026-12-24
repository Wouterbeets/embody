"""The showing. A teacher sets the robot in the right posture for the middle rack and guides its hand there; all that is
kept is the arm's own joint angles, twice: hand held ready in front of the knee, hand at the rack. Geometry only.

`shown(rep)` adds 3 degrees of noise and returns search starting values for the arm joints alone."""
import math

import mujoco
import numpy as np

from lowrack import LowRack

HALF = {"hip_bend": 50, "knee_bend": 60, "ankle_bend": 25, "waist_bend": 5}
DEEP = {"hip_bend": 95, "knee_bend": 110, "ankle_bend": 45, "waist_bend": 15}
READY, RACK = (.40, .60), (.50, .35)        # palm: metres ahead of the ankles, metres high


def guide(legs, palm):
    """Arm angles (raise, open) that put the left palm there while the legs hold `legs`."""
    w = LowRack(1)
    d, m, side = w.d, w.m, 0
    best = None
    for up in range(-40, 151, 2):
        for op in range(-50, 111, 2):
            d.qpos[:] = 0
            d.qpos[3:7] = 0
            tilt = math.radians(legs["hip_bend"] - legs["knee_bend"] + legs["ankle_bend"])      # flat feet
            d.qpos[3], d.qpos[5] = math.cos(tilt / 2), math.sin(tilt / 2)
            for leg in (0, 6):
                d.qpos[w.qa[[leg, leg + 3, leg + 4]]] = np.radians([-legs["hip_bend"], legs["knee_bend"], -legs["ankle_bend"]])
            d.qpos[w.qa[14]] = math.radians(legs["waist_bend"])
            d.qpos[w.qa[15 + 7 * side]], d.qpos[w.qa[15 + 7 * side + 3]] = math.radians(-up), math.radians(op)
            mujoco.mj_kinematics(m, d)
            hand = d.xpos[m.body("left_wrist_yaw_link").id] + d.xmat[m.body("left_wrist_yaw_link").id].reshape(3, 3) @ [.1, 0, 0]
            foot = d.xpos[w.feet].mean(0)
            gap = math.hypot(hand[0] - foot[0] - palm[0], hand[2] - foot[2] + .033 - palm[1])
            if best is None or gap < best[0]:
                best = (gap, up, op)
    return best


POSES = None


def shown(rep):
    global POSES
    if POSES is None:
        POSES = guide(HALF, READY)[1:] + guide(DEEP, RACK)[1:]
    n = np.random.default_rng(7000 + rep).normal(0, 3, 4)
    r1, o1, r2, o2 = (float(round(p + e, 1)) for p, e in zip(POSES, n))
    return {"transit.arm_raise": r1, "transit.elbow_open": o1, "reach_low.arm_raise": r2, "reach_low.elbow_open": o2,
            "reach_high.arm_raise": r2, "reach_high.elbow_open": o2}


if __name__ == "__main__":
    print(guide(HALF, READY), guide(DEEP, RACK))
    print(shown(0))
