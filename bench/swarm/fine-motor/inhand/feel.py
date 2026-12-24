"""What the reflex sees, written once and used both in practice and in the body. Plain numpy, no simulator.

Two facts do most of the work:
  - A plain block looks the same after any of 24 turns, an egg after any spin about its long axis. The hand cannot tell,
    so the reflex is never shown the difference. One lesson then covers every colour-side-up.
  - What is left to do is the turn from here to the goal, seen from the hand. That does not depend on the colours either.
"""
import itertools

import numpy as np

JOINTS = 24
PALM = np.array([1.0, 0.87, 0.16])
PLACE = True      # False for the Rotate benches, where the goal's position does not count


def quat_mat(q):
    w, x, y, z = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
                     2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
                     2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(q.shape[:-1] + (3, 3))


def quat_mul(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0)
    bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw * bw - ax * bx - ay * by - az * bz, aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx, aw * bz + ax * by - ay * bx + az * bw], -1)


def turn_left(obj_quat, goal_quat):
    """Rotation vector that takes the object to the goal, in the world frame. Its length runs from 0 to 2 pi.

    The benchmark compares quaternions without folding q and -q together, so an object that looks right can score as a
    full turn away. Which of the two it is depends on the way round it came. Sometimes the long way is the only way."""
    d = quat_mul(goal_quat, obj_quat * np.array([1., -1, -1, -1]))
    s = np.linalg.norm(d[..., 1:], axis=-1, keepdims=True)
    angle = 2 * np.arctan2(s, d[..., :1])
    return d[..., 1:] * np.where(s > 1e-9, angle / np.maximum(s, 1e-9), 2.0 * np.sign(d[..., :1]))


def gaps(pose, goal):
    """Distance in metres and turn in radians, as the benchmark measures them."""
    return (np.linalg.norm(pose[..., :3] - goal[..., :3], axis=-1) * PLACE,
            2 * np.arccos(np.clip((pose[..., 3:] * goal[..., 3:]).sum(-1), -1, 1)))


def _cube_group():
    out = []
    for perm in itertools.permutations(range(3)):
        for sign in itertools.product((1, -1), repeat=3):
            m = np.zeros((3, 3))
            m[range(3), perm] = sign
            if np.linalg.det(m) > 0:
                out.append(m)
    return np.array(out)


CUBE = _cube_group()
QUARTIC = [i for i in itertools.combinations_with_replacement(range(3), 4)]


def shape_view(kind, quat):
    r = quat_mat(quat)
    if kind == 'egg':
        u = r[..., :, 2]
        return np.stack([u[..., 0] ** 2, u[..., 1] ** 2, u[..., 2] ** 2, u[..., 0] * u[..., 1],
                         u[..., 0] * u[..., 2], u[..., 1] * u[..., 2]], -1) * 2
    same = r[..., None, :, :] @ CUBE                       # the 24 turns nobody can tell apart
    best = np.argmax(np.trace(same, axis1=-2, axis2=-1), -1)
    near = np.take_along_axis(same, best[..., None, None, None], -3)[..., 0, :, :]
    smooth = np.stack([(r[..., a, :] * r[..., b, :] * r[..., c, :] * r[..., d, :]).sum(-1) for a, b, c, d in QUARTIC], -1)
    return np.concatenate([near.reshape(near.shape[:-2] + (9,)), smooth * 2], -1)


class Hand:
    """Forward kinematics of the Shadow Hand from its published link sizes (hand.npz)."""

    def __init__(self, table):
        self.t = {k: np.asarray(table[k]) for k in ('parent', 'pos', 'quat', 'joint', 'axis', 'spots', 'spot_pos')}
        self.rot = quat_mat(self.t['quat'].astype(float))

    def points(self, q):
        t, xs, rs = self.t, [], []
        for b in range(len(t['parent'])):
            p = t['parent'][b]
            x, r = t['pos'][b], self.rot[b]
            if p >= 0:
                x, r = xs[p] + rs[p] @ x, rs[p] @ r
            else:
                x, r = np.broadcast_to(x, q.shape[:-1] + (3,)), np.broadcast_to(r, q.shape[:-1] + (3, 3))
            for j, ax in zip(t['joint'][b], t['axis'][b]):
                if j >= 0:
                    half = q[..., j:j + 1] / 2
                    r = r @ quat_mat(np.concatenate([np.cos(half), np.sin(half) * ax], -1))
            xs.append(x), rs.append(r)
        return np.stack([xs[b] + rs[b] @ o for b, o in zip(t['spots'], t['spot_pos'])], -2)


def state_view(kind, hand, qpos, qvel, obj_vel, pose, touch=None):
    pts = (hand.points(qpos) - pose[..., None, :3]) * 15
    parts = [qpos, np.clip(qvel * .2, -5, 5), (pose[..., :3] - PALM) * 20, np.clip(obj_vel[..., :3] * 3, -5, 5),
             np.clip(obj_vel[..., 3:] * .2, -5, 5), shape_view(kind, pose[..., 3:]), pts.reshape(pts.shape[:-2] + (-1,))]
    if touch is not None:
        parts.append(np.log1p(np.maximum(touch, 0)))
    return np.concatenate(parts, -1).astype(np.float32)


def goal_view(pose, goal):
    d, w = (goal[..., :3] - pose[..., :3]) * PLACE, turn_left(pose[..., 3:], goal[..., 3:])
    a = np.linalg.norm(w, axis=-1, keepdims=True)
    half = np.concatenate([np.cos(a / 2), w * np.sinc(a / 2 / np.pi) / 2], -1)
    return np.concatenate([d * 20, np.tanh(d / .015), np.linalg.norm(d, axis=-1, keepdims=True) * 20, w, np.tanh(w / .15), a,
                           half * 2], -1).astype(np.float32)


def act(net, x):
    """The reflex: a small network. net is a dict of arrays."""
    x = np.clip((x - net['mean']) / net['std'], -5, 5)
    i = 0
    while f'w{i + 1}' in net:
        x = np.maximum(x @ net[f'w{i}'] + net[f'b{i}'], 0)
        i += 1
    return np.tanh(x @ net[f'w{i}'] + net[f'b{i}'])
