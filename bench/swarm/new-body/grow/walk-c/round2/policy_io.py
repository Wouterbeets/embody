"""What the walking network sees and does. Shared by trainer and runtime, numpy only."""
import numpy as np

Q0 = np.array([-.312, 0, 0, .669, -.363, 0, -.312, 0, 0, .669, -.363, 0, 0, 0, 0, .2, .2, 0, .6, 0, 0, 0, .2, -.2, 0, .6, 0, 0, 0])
ACT = np.array([*range(15), 15, 16, 18, 22, 23, 25])          # legs, waist, shoulder pitch and roll, elbow
LEG = [.9, .6, .6, 1.0, .8, .5]
SCALE = np.array([*LEG, *LEG, .5, .4, .4, 1.0, .6, .6, 1.0, .6, .6])
VMAX = np.array([1.2, .5, 1.3]); VBACK = .7
RAMP = np.array([1.5, 1.5, 4.0]) * .02
HOLD = 50                                                      # decisions the gait clock keeps running after a shove
LEAN = .35                                                     # m/s of unasked drift that starts it
N_OBS = 81
# left-right mirror of the 21 driven joints
_leg = [1, -1, -1, 1, 1, -1]
AP = np.array([6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 12, 13, 14, 18, 19, 20, 15, 16, 17])
AS = np.array([*_leg, *_leg, -1, -1, 1, 1, -1, 1, 1, -1, 1], np.float32)


def obs(quat, angvel, linvel, z, cmd, on, phase, contact, q, dq, last):
    """Batched. quat wxyz, angvel in the pelvis frame, linvel in the world, cmd after ramping, on = clock running."""
    w, x, y, zz = quat.T
    grav = np.stack([2 * (w * y - x * zz), -2 * (y * zz + w * x), 2 * (x * x + y * y) - 1], 1)
    vb = to_heading(quat, linvel)
    p = 2 * np.pi * phase
    return np.concatenate([grav, angvel * .25, vb, ((z - .74) * 5)[:, None], cmd, (on * np.sin(p))[:, None], (on * np.cos(p))[:, None], on[:, None],
                           contact, (q[:, ACT] - Q0[ACT]), dq[:, ACT] * .05, last], 1).astype(np.float32)


def to_heading(quat, v):
    w, x, y, z = quat.T
    h = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)); c, s = np.cos(h), np.sin(h)
    return np.stack([v[:, 0] * c + v[:, 1] * s, v[:, 1] * c - v[:, 0] * s, *([v[:, 2]] if v.shape[1] > 2 else [])], 1)


_P = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 16]
_S = [1, -1, 1, -1, 1, -1, 1, -1, 1, 1, 1, -1, -1, -1, -1, 1, 1, 1]
OP = np.array(_P + [18 + i for i in AP] + [39 + i for i in AP] + [60 + i for i in AP])
OS = np.array([*_S, *AS, *AS, *AS], np.float32)


def clock(cmd, vb, on_left, phase):
    """Batched gait clock. Returns (on, new on_left, new phase). It runs for a command, or for a while after a shove."""
    walking = np.abs(cmd).max(1) > .08
    drift = np.hypot(vb[:, 0] - cmd[:, 0], vb[:, 1] - cmd[:, 1]) > LEAN
    left = np.where(walking | drift, HOLD, np.maximum(on_left - 1, 0))
    start = (on_left == 0) & (left > 0)
    f = 1.45 + .35 * np.hypot(vb[:, 0], vb[:, 1]).clip(0, 1.5)
    phase = np.where(start, np.where(vb[:, 1] >= 0, .0, .5), (phase + f * .02) % 1)   # first swing: the foot on the side we fall to
    return (left > 0).astype(float), left, phase
