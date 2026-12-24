"""The body every arm of the experiment searches over: three whole-body key poses, a hand servo, a balance reflex.

stand -> transit -> reach -> (hold) -> transit -> stand. The reach pose is blended between one for a low rack and one
for a high rack. All angles are degrees in the words a person would use; 0 everywhere is standing straight with the
forearm level.
"""
import math

import numpy as np

JOINTS = ("hip_bend", "knee_bend", "ankle_bend", "waist_bend", "arm_raise", "elbow_open")
POSES = ("transit", "reach_low", "reach_high")
TIMES = ("t_transit", "t_reach", "t_rise")
NAMES = [f"{p}.{j}" for p in POSES for j in JOINTS] + list(TIMES)
RANGE = {"hip_bend": (-20, 140), "knee_bend": (0, 150), "ankle_bend": (-25, 48), "waist_bend": (-25, 29),
         "arm_raise": (-60, 150), "elbow_open": (-50, 110)}
LOW = np.array([RANGE[j][0] for _ in POSES for j in JOINTS] + [.4] * 3)
HIGH = np.array([RANGE[j][1] for _ in POSES for j in JOINTS] + [1.4] * 3)
START = np.array([0.] * 18 + [.9] * 3)          # upright
SCALE = np.array([10.] * 18 + [.15] * 3)        # one search unit: 10 degrees, 0.15 s
T0, HOLD = .3, 1.7
BALANCE_P, BALANCE_D, BALANCE_MAX, WEIGHT_AT = 3.0, .8, math.radians(15), .035
SERVO = math.radians(40)                        # the servo aims; it can't replace a pose


def _ease(a):
    a = min(1., max(0., a))
    return a * a * (3 - 2 * a)


class Body:
    def __init__(self, params):
        p = np.clip(np.asarray(params, float), LOW, HIGH)
        self.pose = p[:18].reshape(3, 6)
        self.t1, self.t2, self.t3 = p[18:]
        self.last = None
        self.fix = np.zeros(3)                  # shoulder pitch, shoulder roll, elbow (radians)

    def want(self, t, height):
        transit = self.pose[0]
        reach = self.pose[1] + (self.pose[2] - self.pose[1]) * (height - .25) / .20
        a, b = T0 + self.t1, T0 + self.t1 + self.t2
        c, d = b + HOLD, b + HOLD + self.t3
        if t < a:
            return transit * _ease((t - T0) / self.t1), 0.
        if t < b:
            return transit + (reach - transit) * _ease((t - a) / self.t2), 0.
        if t < c:
            return reach, 1.
        if t < d:
            return reach + (transit - reach) * _ease((t - c) / self.t3), -1.
        return transit * (1 - _ease((t - d) / self.t3)), -1.

    def act(self, s):
        w, aim = self.want(s["t"], s["target"][2])
        w = np.radians(w)
        side = s["side"]
        if aim > 0 or (s["t"] > T0 + self.t1 + .5 * self.t2 and aim == 0):
            # damped least squares on shoulder pitch, shoulder roll and elbow; geometry from the robot's own links
            e = np.clip(s["target"] - s["palm"], -.08, .08)
            rs, re = s["palm"] - s["shoulder"], s["palm"] - s["elbow"]
            y = np.array([math.cos(s["pitch"]), 0., -math.sin(s["pitch"])])       # roll axis (pelvis forward)
            J = np.array([[rs[2], -y[2] * rs[1], re[2]],                              # axis x arm, for each joint
                          [0., y[2] * rs[0] - y[0] * rs[2], 0.],
                          [-rs[0], y[0] * rs[1], -re[0]]])
            dq = J.T @ np.linalg.solve(J @ J.T + .01 * np.eye(3), e)
            self.fix = np.clip(self.fix + .03 * dq, -SERVO, SERVO)
        elif aim < 0:
            self.fix *= .97
        # Balance reflex: press the toes down when the weight goes forward. The motors alone are too soft to stand on.
        v = 0. if self.last is None else (s["weight"] - self.last) / .01
        self.last = s["weight"]
        toes = max(-BALANCE_MAX, min(BALANCE_MAX, BALANCE_P * (s["weight"] - WEIGHT_AT) + BALANCE_D * v))
        q = np.zeros(43)
        for leg in (0, 6):
            q[leg], q[leg + 3], q[leg + 4] = -w[0], w[1], -w[2] + toes
        q[14] = w[3]
        arm = 15 + 7 * side
        q[arm], q[arm + 1], q[arm + 3] = -w[4] + self.fix[0], self.fix[1], w[5] + self.fix[2]
        return q


def play(params, seed, keep=False):
    from lowrack import LowRack
    w, b = LowRack(seed), Body(params)
    while w.step(b.act(w.observe())):
        pass
    r = w.result()
    if keep:
        r["trace"] = w.trace
    return r, w.trace
