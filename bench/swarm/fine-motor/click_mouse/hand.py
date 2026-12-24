"""Where the Allegro fingertips are, from joint angles and the sizes in the robot's XML. No simulator."""
import numpy as np


def rot(axis, a):
    x, y, z = axis
    c, s = np.cos(a), np.sin(a)
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + s * k + (1 - c) * k @ k


def matrix(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def quat(m):
    """Rotation matrix to unit quaternion, scalar first."""
    k = np.array([[m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
                  [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
                  [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
                  [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]]) / 3
    x, y, z, w = np.linalg.eigh(k)[1][:, -1]
    return np.array([w, x, y, z])


def rotvec(m):
    """Axis times angle of a rotation matrix; good up to just under half a turn."""
    v = np.array([m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1]]) / 2
    s, c = np.linalg.norm(v), (np.trace(m) - 1) / 2
    return v * (np.arctan2(s, c) / s if s > 1e-9 else 1.0)


def turn(v):
    a = np.linalg.norm(v)
    return rot(v / a, a) if a > 1e-9 else np.eye(3)


X, Y, Z = np.eye(3)
PALM = np.array([.05, 0, .03]), matrix([0, 1, 0, 1])  # the hand is bolted on half a turn from the flange axes
BASE = {'ff': ([0, .0435, -.0015], [.999048, -.0436194, 0, 0]), 'mf': ([0, 0, .0007], [1, 0, 0, 0]),
        'rf': ([0, -.0435, -.0015], [.999048, .0436194, 0, 0]),
        'th': ([-.0182, .019333, -.045987], [.477714, -.521334, -.521334, -.477714])}
FINGER = [(Z, [0, 0, .0164]), (Y, [0, 0, .054]), (Y, [0, 0, .0384]), (Y, None)]
THUMB = [(-X, [-.027, .005, .0399]), (Z, [0, 0, .0177]), (Y, [0, 0, .0514]), (Y, None)]
FIRST = {'ff': 0, 'mf': 4, 'rf': 8, 'th': 12}


def tip(joints, finger, reach=None):
    """Middle of the round fingertip in the flange frame. reach=0 gives the last joint instead."""
    p, r = PALM
    at, q = BASE[finger]
    p, r = p + r @ np.array(at), r @ matrix(q)
    for a, (axis, link) in zip(joints[FIRST[finger]:], THUMB if finger == 'th' else FINGER):
        r = r @ rot(axis, a)
        if link is None:
            link = [0, 0, (.043 if finger == 'th' else .029) if reach is None else reach]
        p = p + r @ np.array(link)
    return p
