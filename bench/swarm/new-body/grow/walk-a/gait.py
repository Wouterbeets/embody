"""What trainer and runtime share, in numpy: joint choice, observation, clock, command ramp, mirror. Arrays are batched (n first)."""
import json, os
import numpy as np

_here = os.path.dirname(os.path.abspath(__file__))
SPEC = json.load(open(next(p for p in (os.environ.get("G1_SPEC"), "/run/robot/spec.json", os.path.join(_here, "spec.json")) if p and os.path.isfile(p))))["joints"]
ACT = np.array(list(range(19)) + list(range(22, 26)))   # legs 12, waist 3, shoulders 3 + elbow on each side; wrists stay at zero
col = lambda k: np.array([SPEC[i][k] for i in ACT])
Q0, KP, KD, TAU = col("q_init"), col("default_kp"), col("default_kd"), col("max_tau")
LO, HI = col("q_min") + .03, col("q_max") - .03
SCALE = .25 * TAU / KP
NA, DT = 23, .02
FOOT_Y = .1185                 # half the nominal distance between the ankles
VMAX, VMIN = np.array([1.2, .5, 1.3]), np.array([-.6, -.5, -1.3])
RAMP = np.array([1.5, 1.5, 4.0]) * DT

# mirror: value at i comes from PERM[i] times SIGN[i]
JP = np.r_[6:12, 0:6, 12:15, 19:23, 15:19]
_leg, _arm = [1, -1, -1, 1, 1, -1], [1, -1, -1, 1]
JS = np.array(_leg + _leg + [-1, -1, 1] + _arm + _arm, float)


def blocks(*bl):
    p, s, o = [], [], 0
    for perm, sign in bl:
        p.append(np.asarray(perm) + o); s.append(np.asarray(sign, float)); o += len(perm)
    return np.concatenate(p), np.concatenate(s)


J = (JP, JS)
FEET = ([3, 4, 5, 0, 1, 2], [1, -1, 1, 1, -1, 1])
OBS_P, OBS_S = blocks(([0, 1, 2], [1, -1, 1]), ([0, 1, 2], [-1, 1, -1]), ([0, 1, 2], [1, -1, 1]), ([0], [1]), ([0, 1, 2], [1, -1, -1]),
                      ([0, 1], [-1, -1]), ([0], [1]), ([1, 0], [1, 1]), FEET, J, J, J)
NO = len(OBS_P)


def heading(quat):
    w, x, y, z = quat.T
    h = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    grav = -np.stack([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], 1)   # world down seen from the pelvis
    return h, grav


def turn(v, h):
    """World to heading frame."""
    c, s = np.cos(h), np.sin(h); o = v.copy()
    o[:, 0], o[:, 1] = c * v[:, 0] + s * v[:, 1], c * v[:, 1] - s * v[:, 0]
    return o


def features(pos, quat, vel, lf, rf):
    h, g = heading(quat)
    return h, g, turn(vel, h), np.concatenate([turn(lf - pos, h), turn(rf - pos, h)], 1)


class Clock:
    """Runs while a command is given or the body is disturbed; stops at a double support when all is quiet."""

    def __init__(self, n): self.phase, self.on, self.cmd, self.vf = np.zeros(n), np.zeros(n, bool), np.zeros((n, 3)), np.zeros((n, 3))

    def reset(self, i, phase=0.0, on=False): self.phase[i], self.on[i], self.cmd[i], self.vf[i] = phase, on, 0, 0

    def step(self, want, vel, yawrate, feet):
        self.cmd += np.clip(np.clip(want, VMIN, VMAX) - self.cmd, -RAMP, RAMP)
        v = np.concatenate([vel[:, :2], yawrate[:, None]], 1)
        self.vf += .08 * (v - self.vf)
        asked = np.abs(self.cmd) @ [1, 1, .5] > .05
        speed = np.hypot(vel[:, 0], vel[:, 1])
        dx, dy = np.abs(feet[:, 0] - feet[:, 3]), np.abs(feet[:, 1] - feet[:, 4] - 2 * FOOT_Y)
        start = ~self.on & (asked | (speed > .35) | (dx > .16) | (dy > .14))
        side = np.where(asked & (np.abs(self.cmd[:, 1]) > .02), self.cmd[:, 1], vel[:, 1])
        self.phase[start] = np.where(side >= 0, 0.0, .5)[start]
        f = 1.45 + .35 * np.minimum(np.abs(self.cmd) @ [1, 1, .3], 1.2)
        f = f + .8 * np.clip(np.hypot(vel[:, 0] - self.cmd[:, 0], vel[:, 1] - self.cmd[:, 1]) - .35, 0, 1)   # hurry when shoved
        nxt = self.phase + f * DT * (self.on & ~start)
        crossed = np.floor(nxt * 2) > np.floor(self.phase * 2)
        stop = self.on & crossed & ~asked & (speed < .2) & (dx < .08) & (dy < .08)
        self.on = (self.on | start) & ~stop
        self.phase = np.where(self.on, nxt % 1.0, 0.0)
        s = np.where(self.on, np.sin(2 * np.pi * self.phase), 0.0)
        c = np.where(self.on, np.cos(2 * np.pi * self.phase), 0.0)
        return s, c


def reference(s):
    """Feed-forward: each leg folds in its half of the clock."""
    r = np.zeros((len(s), NA)); u = np.stack([np.maximum(0, s), np.maximum(0, -s)], 1)
    for k in (0, 1):
        r[:, 6 * k], r[:, 6 * k + 3], r[:, 6 * k + 4] = -.3 * u[:, k], .6 * u[:, k], -.3 * u[:, k]
    return Q0 + r


def observe(g, angvel, vel, z, cmd, s, c, on, contact, feet, q, dq, last):
    return np.concatenate([g, angvel * .25, vel, z[:, None] * 5, cmd, s[:, None], c[:, None], on[:, None], contact, feet * 2, q - Q0, dq * .05, last], 1)
