"""How far is the furniture, and does a hand touch? Turns lidar frames and finger cells into the 16 numbers the getup policy was trained on.

    a = Around(); a.tick(state)      # every tick
    a.vector(state)                  # 12 clearances (counter-clockwise from the way it will face), lidar flag, touch left, right, touch flag

Lidar points are placed in the room with the pose of the moment each was taken, the robot's own body is cut out, and what stays between
0.1 and 0.9 m high is kept in 4 cm cells. A sense that is missing reads zero, flag included, and the policy was trained for that too.
"""
import math
from collections import deque

import numpy as np

import kin
from room_file import read_points

CELL, HALF, LOW, HIGH = .04, 2.4, .10, .90
SIDE = int(2 * HALF / CELL)
REACH, NRAY, TUBE, SEEN = 1.2, 12, .07, 2
T = kin.LINK[next(n for n in kin.LINK if "torso" in n)]
_CHILD = [(kin._PARENT[i], i) for i in kin.BODY if kin._PARENT[i] >= 0]
_TIPS = [i for i in kin.BODY if "wrist_yaw" in kin.ROWS[i]["name"] or "ankle_roll" in kin.ROWS[i]["name"]]


def segments(R, p):
    """The robot as thick lines, pelvis frame: links, hands, feet, and trunk up to the head."""
    a, b = [p[i] for i, _ in _CHILD], [p[j] for _, j in _CHILD]
    for i in _TIPS: a.append(p[i]); b.append(p[i] + R[i] @ (np.array([.2, 0, 0]) if "wrist" in kin.ROWS[i]["name"] else np.array([.12, 0, -.02])))
    a.append(p[T]); b.append(p[T] + R[T] @ np.array([0, 0, .5]))
    return np.array(a), np.array(b)


class Around:
    def __init__(self):
        self.reset()

    def reset(self):
        self.poses, self.seq, self.centre = deque(maxlen=16), None, None
        self.map = np.zeros((SIDE, SIDE), np.int16)
        self.points = np.zeros((0, 2))
        self.alive = False

    def tick(self, s):
        t, b = s["tick"], s["body"]
        if t % 10 == 0 or not self.poses:
            if self.poses and t < self.poses[-1][0]: self.reset()
            self.poses.append((t, np.array(b["pelvis_pos"]), b["pelvis_quat"], s["motors"]["q"]))
        n = (s.get("senses") or {}).get("lidar")
        if n and n["seq"] != self.seq:
            self.seq = n["seq"]
            f = read_points(n)
            if f is not None and len(f): self.scan(n["tick"], f)

    def scan(self, tick, f):
        ages = np.round((tick - f[:, 3] / 2) / 10) * 10
        if self.centre is None: self.centre = self.poses[-1][1][:2].copy()
        for t in np.unique(ages):
            pose = min(self.poses, key=lambda p: abs(p[0] - t))
            if abs(pose[0] - t) > 20: continue
            R, p = kin.links(pose[3]); P = (f[ages == t, :3] @ kin.LIDAR_ROT.T + kin.LIDAR_POS) @ R[T].T + p[T]
            W = P @ (Q := kin.quat_mat(pose[2])).T + pose[1]
            k = (W[:, 2] > LOW) & (W[:, 2] < HIGH) & (np.abs(W[:, :2] - self.centre).max(1) < HALF - .1); P, W = P[k], W[k]
            if not len(P): continue
            A, B = segments(R, p); d = B - A; u = np.clip(((P[:, None] - A) * d).sum(2) / ((d * d).sum(1) + 1e-9), 0, 1)
            W = W[np.linalg.norm(P[:, None] - A - u[..., None] * d, axis=2).min(1) > .13]
            i = ((W[:, :2] - self.centre + HALF) / CELL).astype(int)
            np.add.at(self.map, (i[:, 0], i[:, 1]), 1)
        np.minimum(self.map, 1000, out=self.map)
        self.points = (np.argwhere(self.map >= SEEN) + .5) * CELL - HALF + self.centre
        self.alive = True

    def clear(self, s):
        """12 distances from the pelvis, inf where nothing is known to stand."""
        w, x, y, z = s["body"]["pelvis_quat"]
        X = np.array([1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)]); Z = np.array([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])
        f = X[:2] - X[2] * Z[:2]; h = math.atan2(f[1], f[0]) + np.arange(NRAY) * 2 * math.pi / NRAY
        if not len(self.points): return np.full(NRAY, np.inf)
        r = self.points - np.array(s["body"]["pelvis_pos"][:2]); on = r @ np.stack([np.cos(h), np.sin(h)]); off = r @ np.stack([-np.sin(h), np.cos(h)])
        return np.where((on > .05) & (np.abs(off) < TUBE), on, np.inf).min(0) + .05   # the nearest point in a 14 cm wide tube reads 5 cm short of the ray itself

    def vector(self, s):
        o = np.zeros(NRAY + 4)
        if self.alive: o[:NRAY], o[NRAY] = np.clip(1 - self.clear(s) / REACH, 0, 1), 1
        t = (s.get("senses") or {}).get("tactile")
        if t: o[NRAY + 1:] = float(sum(t["l"]) > .5), float(sum(t["r"]) > .5), 1
        return o
