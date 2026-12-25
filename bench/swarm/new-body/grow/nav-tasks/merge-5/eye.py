"""Turns sightings of the head camera into fixed points in the room: votes (does it exist) and doubt (how well is it placed).

`net` is the detector: get(after) -> (seq, [(class, confidence, u, v, depth, normal, flag)], own-body mask) or None.
A frame is paired with the pose of the first state that carries its number. Across the ray a sighting is sharp, along it vague.
"""
import math

import numpy as np

import robot_core as core

CLASSES = ("drawer", "door", "appliance", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")
W, H, FOCAL = 320, 240, 120.0 / math.tan(math.radians(89.2411275) / 2)
SHORT = {"object": 0.90, "sink": 0.97, "faucet": 0.97, "spout": 0.97}     # depth reads short by this factor
ALONG, ACROSS, STEP = 0.15, 0.014, 0.04               # share of depth, rad, metres between views that count as different


class Track:
    def __init__(self, cls):
        self.cls, self.L, self.b, self.votes, self.views, self.seen = cls, np.zeros((3, 3)), np.zeros(3), 0.0, [], 0
        self.normal = np.zeros(3)                                  # world, towards the user, summed over sightings

    def add(self, eye, L, p, conf, tick):
        """Views from the same place share their errors: each counts for less than the one before."""
        near = [v for v in self.views if np.linalg.norm(v[0] - eye) < STEP]
        if near:
            near[0][1] += 1
            weight = 1.0 / near[0][1]
        else:
            self.views.append([eye, 1])
            weight = 1.0
        self.L += weight * L
        self.b += weight * L @ p
        self.votes += conf
        self.seen = tick

    def place(self, prior=None):
        """-> (point, 3x3 covariance). `prior`: (point, information) from outside, such as the height of a worktop."""
        L, b = self.L + 1e-3 * np.eye(3), self.b
        if prior:
            L, b = L + prior[1], b + prior[1] @ prior[0]
        C = np.linalg.inv(L)
        return C @ b, C


class Eye:
    def __init__(self, net=None):
        self.net, self.R = net, np.array(core.CAMERA_R).reshape(3, 3)
        self.scene()

    def scene(self):
        self.tracks, self.poses, self.last_state, self.done, self.table = [], {}, None, 0, None

    def forget(self, *classes):
        self.tracks = [t for t in self.tracks if t.cls not in classes]

    def observe(self, ctx):
        s, seq = ctx.s, ctx.state.get("retina", {}).get("seq")
        if seq is not None and seq != self.last_state:
            if self.last_state is not None:                       # the first state with a new number was sampled as it was drawn
                T = np.array(core.mul(s.R, s.pose.R[core.TORSO])).reshape(3, 3)
                self.poses[seq] = (T @ self.R, np.array(s.world(s.pose.point(core.TORSO, core.CAMERA_P))), s.standing)
                self.poses.pop(seq - 20, None)
            self.last_state = seq
        out = self.net.get(self.done) if self.net and s.tick % 5 == 0 else None
        if out:
            self.done = out[0]
            pose = self.poses.get(out[0])
            if pose and pose[2]:
                self._frame(out[1], *pose[:2], s.tick)

    def _frame(self, dets, R, eye, tick):
        fresh = []
        for cls, conf, u, v, depth, normal, *_ in dets:
            name = CLASSES[cls]
            q = np.array(((u - W / 2) / FOCAL, (H / 2 - v) / FOCAL, -1.0)) * (depth / SHORT.get(name, 1.0))
            d = np.linalg.norm(q)
            ray, p = R @ q / d, eye + R @ q
            along, across = 1 / (ALONG * d) ** 2, 1 / (ACROSS * d + 0.004) ** 2
            fresh.append((name, conf, p, across * np.eye(3) + (along - across) * np.outer(ray, ray), R @ np.asarray(normal, float)))
        pairs = []
        for i, (name, _, p, L, _) in enumerate(fresh):
            for k, t in enumerate(self.tracks):
                if t.cls == name:
                    m, C = t.place(self._height(name))
                    e = p - m
                    pairs.append((float(e @ np.linalg.solve(C + np.linalg.inv(L), e)), i, k))
        used_i, used_k = set(), set()
        for dist, i, k in sorted(pairs):
            if dist < 14 and i not in used_i and k not in used_k:
                used_i.add(i); used_k.add(k)
                name, conf, p, L, normal = fresh[i]
                self.tracks[k].add(eye, L, p, conf, tick)
                self.tracks[k].normal += conf * normal
        for i, (name, conf, p, L, normal) in enumerate(fresh):
            if i not in used_i:
                t = Track(name)
                t.add(eye, L, p, conf, tick)
                t.normal += conf * normal
                self.tracks.append(t)
        self.tracks = [t for t in self.tracks if tick - t.seen < 1000 or t.votes > 6 and len(t.views) > 1 or t.votes > 12]

    def _height(self, name):
        """Loose things stand on the worktop, sinks lie in it."""
        if self.table is None or name not in ("object", "sink"):
            return None
        up, tight = (0.05, 0.035) if name == "object" else (0.0, 0.01)
        return np.array((0, 0, self.table + up)), np.diag((0, 0, 1 / tight ** 2))

    def width(self):
        """Half the longest side of the sink, or None: these marks carry no sizes."""
        return None

    def facing(self, cls, votes=2.5):
        """Heading (rad, world) in which the best thing of this class faces its user, or None while the sightings are few or disagree."""
        t = max((t for t in self.tracks if t.cls == cls and t.votes >= votes), key=lambda t: t.votes, default=None)
        if t is None or math.hypot(*t.normal[:2]) < 0.7 * t.votes:
            return None
        return math.atan2(t.normal[1], t.normal[0])

    def find(self, cls, votes=1.5):
        """-> [(point, doubt in metres on the floor plan, votes, last seen)], best first."""
        out = []
        for t in self.tracks:
            if t.cls == cls and t.votes >= votes:
                p, C = t.place(self._height(cls))
                out.append((p, math.sqrt(max(np.linalg.eigvalsh(C[:2, :2]))) + 0.01, t.votes, t.seen))
        return sorted(out, key=lambda o: -o[2])
