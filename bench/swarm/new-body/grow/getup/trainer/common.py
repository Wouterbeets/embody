"""What trainer and runtime must agree on: nominal pose, action scale, observation layout, left-right mirror. Numpy only."""
import numpy as np
from g1_world import KP0, KD0, TAU, QMIN, QMAX

NOM = np.zeros(29)
NOM[[0, 6]], NOM[[3, 9]], NOM[[4, 10]] = -.30, .62, -.32
NOM[[15, 22]], NOM[16], NOM[23], NOM[[18, 25]] = .2, .2, -.2, .6
SCALE = np.minimum(.5 * TAU[:29] / KP0[:29], .7)
LO, HI = QMIN[:29], QMAX[:29]
KP, KD = KP0[:29], KD0[:29]

_leg, _arm = [1, -1, -1, 1, 1, -1], [1, -1, -1, 1, -1, 1, -1]
JP = np.r_[6:12, 0:6, 12:15, 22:29, 15:22]
JS = np.array(_leg * 2 + [-1, -1, 1] + _arm * 2, float)
NOBS = 12 + 87
OP = np.r_[0:10, 11, 10, 12 + JP, 41 + JP, 70 + JP]
OS = np.r_[[1, -1, 1], [-1, 1, -1], [1, -1, 1], [1, 1, 1], JS, JS, JS]


def quat_inv_rot(q, v):
    """World vectors into the body frame. q: n x 4 (w x y z), v: n x 3."""
    w, u = q[:, :1], -q[:, 1:]
    t = 2 * np.cross(u, v)
    return v + w * t + np.cross(u, t)


def observe(z, quat, linvel_world, angvel_body, contact, q, dq, last):
    """n x NOBS. contact: n x 2 bits, left first. last: previous action as applied."""
    g = quat_inv_rot(quat, np.broadcast_to(np.array([0., 0, -1]), linvel_world.shape))
    return np.concatenate([g, angvel_body * .25, quat_inv_rot(quat, linvel_world) * .5, z[:, None], contact, q - NOM, dq * .05, last], 1)
