"""What trainer and runtime must agree on: nominal pose, action scale, observation layout, left-right mirror. Numpy only."""
import numpy as np
from g1_world import KP0, KD0, TAU, QMIN, QMAX

NOM = np.zeros(29)
NOM[[0, 6]], NOM[[3, 9]], NOM[[4, 10]] = -.30, .62, -.32
NOM[[15, 22]], NOM[16], NOM[23], NOM[[18, 25]] = .2, .2, -.2, .6
SCALE = np.minimum(.5 * TAU[:29] / KP0[:29], .7)
LO, HI = QMIN[:29], QMAX[:29]
RATED = np.array([32, 20, 32, 20, 30, 30] * 2 + [32, 30, 30] + [37] * 5 + [22] * 2 + [37] * 5 + [22] * 2, float)   # rad/s, notes/scripts/robot_core.md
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

# ---- what is around the body: 12 clearances from lidar, one touch bit per hand, and a flag for each sense that is alive
REACH, NRAY = 1.2, 12
NEXT = NRAY + 1 + 3
EP = np.r_[(-np.arange(NRAY)) % NRAY, NRAY, NRAY + 2, NRAY + 1, NRAY + 3]      # mirror: rays swap sides, left hand and right hand swap
ESCALE = np.r_[np.full(NRAY, .4), 1, 1, 1, 1]


def heading(quat):
    """Unit direction the robot will face once up, n x 2: the chest's when upright, the feet's when on its back, the head's when face down."""
    w, x, y, z = quat.T
    X = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)], 1)
    Z = np.stack([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)], 1)
    f = X[:, :2] - X[:, 2:] * Z[:, :2]
    return f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)


def rays(xy, f, boxes, half):
    """Horizontal distance from the pelvis to the nearest box along 12 headings, counter-clockwise from f. boxes: n x k x 3, half: k x 3."""
    a = np.arange(NRAY) * 2 * np.pi / NRAY
    d = np.stack([f[:, :1] * np.cos(a) - f[:, 1:] * np.sin(a), f[:, 1:] * np.cos(a) + f[:, :1] * np.sin(a)], -1)[:, :, None]   # n x r x 1 x 2
    d = np.where(np.abs(d) < 1e-9, 1e-9, d)
    c = (boxes[:, None, :, :2] - xy[:, None, None]); t1, t2 = (c - half[:, :2]) / d, (c + half[:, :2]) / d
    near, far = np.minimum(t1, t2).max(-1), np.maximum(t1, t2).min(-1)
    return np.where((far > 0) & (near < far), np.maximum(near, 0), np.inf).min(-1)


def around(dist, lidar_on, touch, touch_on):
    """n x NEXT. A dead sense reads zero and says so."""
    c = np.clip(1 - dist / REACH, 0, 1) * lidar_on[:, None]
    return np.concatenate([c, lidar_on[:, None], touch * touch_on[:, None], touch_on[:, None]], 1)
