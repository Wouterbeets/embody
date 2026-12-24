"""What every Adroit body knows about its own hand: where the parts are, and how the motors behave.

Forward kinematics from the joint angles, in numpy. hand.json holds link lengths and joint axes read once from the
task's XML. Nothing here looks at the simulator.

The four arm motors are soft springs with a twist: they settle at 2.5 x the commanded number. drive() uses that and
turns a wanted joint angle into a command with its own damping, so the arm lands in about 0.2 s and does not ring.
"""
import json
import math
from pathlib import Path

import numpy as np

DATA = json.loads((Path(__file__).resolve().parent / 'hand.json').read_text())


EYE = np.eye(3)


def cross(a, b):
    return np.array([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]])


def skew(axis):
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def rot(axis, a):
    k = skew(axis)
    return np.eye(3) + np.sin(a) * k + (1 - np.cos(a)) * k @ k


def quat(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


class Hand:
    def __init__(self, task):
        d = DATA[task]
        self.links = []
        for b in d['bodies']:
            joints = []
            for j in b['joints']:
                axis, k = np.array(j['axis']) / np.linalg.norm(j['axis']), skew(j['axis'])
                joints.append((j['slide'], axis, k, k @ k))
            self.links.append((b['name'], b['parent'], np.array(b['pos']), quat(b['quat']), joints,
                               {k: np.array(v) for k, v in b['sites'].items()}))
        self.names = [j['name'] for b in d['bodies'] for j in b['joints']]
        self.range = np.array([j['range'] for b in d['bodies'] for j in b['joints']])
        self.at = {n: i for i, n in enumerate(self.names)}
        self.ctrl, self.gain = np.array(d['ctrl']), np.array(d['gain'])
        self.arm = int((self.gain == 500).sum())
        self.last = None

    def fk(self, q, upto=None):
        """{part: (position, rotation)} for links, {site: position} for S_ sites. upto=3 stops at the palm, which is quick.
        Also leaves self.axes: for every joint its axis, its origin and whether it slides."""
        out, i, frames, self.axes = {}, 0, [], []
        for name, parent, pos, R, joints, sites in self.links[:upto]:
            if parent >= 0:
                p0, R0 = frames[parent]
                p, R = p0 + R0 @ pos, R0 @ R
            else:
                p = pos
            for slide, axis, k, kk in joints:
                w = R @ axis
                if slide:
                    p = p + w * q[i]
                self.axes.append((w, p, slide))
                if not slide:
                    R = R @ (EYE + math.sin(q[i]) * k + (1 - math.cos(q[i])) * kk)
                i += 1
            frames.append((p, R))
            out[name] = (p, R)
            for s, v in sites.items():
                out[s] = p + R @ v
        return out

    def reach(self, q, places, free, steps=6, damp=1e-5, upto=None):
        """Joint angles that bring points on the hand to places. places: list of (point(fk), where, weight). Only the
        joints named in free move, so they must all lie between the root and every point that is asked for, unless
        the point names its own: (point, where, weight, [joints])."""
        q, ids = q.copy(), [self.at[n] for n in free]
        for _ in range(steps):
            f = self.fk(q, upto)
            rows, rest = [], []
            for point, where, weight, *own in places:
                p = point(f)
                rest.append(weight * (where - p))
                cols = [np.zeros(3) if own and n not in own[0] else self.axes[i][0] if self.axes[i][2] else
                        cross(self.axes[i][0], p - self.axes[i][1]) for n, i in zip(free, ids)]
                rows.append(weight * np.array(cols).T)
            J, r = np.vstack(rows), np.concatenate(rest)
            step = J.T @ np.linalg.solve(J @ J.T + damp * np.eye(len(r)), r)
            q[ids] = np.clip(q[ids] + np.clip(step, -.3, .3), self.range[ids, 0], self.range[ids, 1])
            if np.abs(step).max() < 1e-4:
                break
        return q

    def drive(self, q, goal, kp, kd, lift=0., speed=0.):
        """Joint goals (radians, metres) to the benchmark's -1..1 action. The arm gets feedback, the rest goes straight.
        kp, kd, lift, speed: per arm joint. Stiffness, extra damping (20 is built in), force held against gravity,
        and the goal's own velocity."""
        v = np.zeros_like(q) if self.last is None else (q - self.last) / .01
        self.last = q.copy()
        c, a = np.array(goal, float), slice(0, self.arm)
        c[a] = (200 * q[a] + kp * (goal[a] - q[a]) + kd * (speed - v[a]) + 20 * np.asarray(speed) + lift) / 500
        return np.clip((c - self.ctrl.mean(1)) / (np.ptp(self.ctrl, axis=1) / 2), -1, 1)


class Glance:
    """How old is the picture? Exact eyes change every tick. A camera repeats itself between frames, and its picture is
    already 66 ms old when it arrives. age() says how many ticks ago the thing was where it is now shown."""
    LATE = 7

    def __init__(self):
        self.last, self.same, self.slow = None, 0, False

    def age(self, reading):
        reading = np.array(reading)
        self.fresh = self.last is None or not np.array_equal(reading, self.last)
        self.same = 0 if self.fresh else self.same + 1
        self.slow |= self.same >= 4
        self.last = reading
        return self.LATE + self.same if self.slow else 0
