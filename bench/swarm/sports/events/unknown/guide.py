"""From lidar returns to a line to walk along: a map of what was hit, a cheapest way through it, and the next stretch of that way.

The map starts empty. Nothing about the layout is known here: ground not yet seen counts as free until the lidar says otherwise.
"""
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

FINE, STEP = 0.05, 0.10                      # m, map cells and planning cells
NEXT = [(1, 0), (0, 1), (1, 1), (1, -1), (2, 1), (2, -1), (1, 2), (1, -2)]


class Map:
    """Hits per 5 cm cell between knee and head height, in the frame the robot started in."""

    def __init__(self, lo=(-4.0, -11.0), hi=(28.0, 11.0), need=2):
        self.lo, self.need = np.array(lo), need
        self.hits = np.zeros(np.ceil((np.array(hi) - lo) / FINE).astype(int), np.int32)

    def add(self, points):
        p = points[(points[:, 2] > 0.25) & (points[:, 2] < 1.5)]
        i = ((p[:, :2] - self.lo) / FINE).astype(int)
        i = i[((i >= 0) & (i < self.hits.shape)).all(1)]
        np.add.at(self.hits, (i[:, 0], i[:, 1]), 1)

    def window(self, a, b):
        """(corner, distance to the nearest hit) on planning cells for the box a..b."""
        i = np.maximum(((np.array(a) - self.lo) / FINE).astype(int), 0)
        j = np.minimum(((np.array(b) - self.lo) / FINE).astype(int), self.hits.shape)
        full = self.hits[i[0]:j[0], i[1]:j[1]] >= self.need
        far = distance_transform_edt(~full) * FINE if full.any() else np.full(full.shape, 9.0)
        return self.lo + (i + 0.5) * FINE, far[::2, ::2]


def limbs(points, chains, radius):
    """True for points on the robot's own arms and legs, whose places it knows from its joints."""
    on = np.zeros(len(points), bool)
    for chain, r in zip(chains, radius):
        for a, b in zip(chain[:-1], chain[1:]):
            ab = b - a
            t = np.clip((points - a) @ ab / max(ab @ ab, 1e-9), 0, 1)
            on |= ((points - a - t[:, None] * ab) ** 2).sum(1) < r * r
    return on


class Planner:
    def __init__(self, hard, soft, weight=6.0, back=0.0, ramp=1e-6):
        self.back, self.ramp = back, ramp
        self.hard, self.soft, self.weight, self.old, self.shape = hard, soft, weight, None, None

    def edges(self, shape):
        if shape != self.shape:
            self.shape, ids = shape, np.arange(shape[0] * shape[1]).reshape(shape)
            A, B, L = [], [], []
            for dx, dy in NEXT:
                a = ids[:shape[0] - dx, max(0, -dy):shape[1] - max(0, dy)]
                b = ids[dx:, max(0, dy):shape[1] + min(0, dy)]
                A.append(a.ravel()); B.append(b.ravel()); L.append(np.full(a.size, STEP * np.hypot(dx, dy)))
            self.A, self.B, self.L = map(np.concatenate, (A, B, L))
        return self.A, self.B, self.L

    def way(self, corner, far, start, goal, facing=None):
        """Cheapest path (n, 2) from start to goal(X, Y) -> mask. Tight cells cost more, blocked ones a great deal."""
        cost = 1 + self.weight * np.clip((self.soft - far) / (self.soft - self.hard), 0, 1) ** 2 + 60.0 * np.clip((self.hard - far) / self.ramp, 0, 1)
        X = corner[0] + STEP * np.arange(far.shape[0])[:, None]
        Y = corner[1] + STEP * np.arange(far.shape[1])[None]
        if facing is not None:                                    # turning round next to an obstacle is how it gets touched
            ahead = (X - start[0]) * np.cos(facing) + (Y - start[1]) * np.sin(facing)
            cost = cost + self.back * ((ahead < -0.1) & (np.hypot(X - start[0], Y - start[1]) < 1.2))
        if self.old is not None:                                  # stay with the last plan unless another is clearly better
            i = np.round((self.old - corner) / STEP).astype(int)
            i = i[((i >= 0) & (i < far.shape)).all(1)]
            near = np.ones(far.shape, bool)
            near[i[:, 0], i[:, 1]] = False
            cost = cost * np.where(distance_transform_edt(near) * STEP < 0.25, 0.85, 1.0)
        A, B, L = self.edges(far.shape)
        c = cost.ravel()
        n = c.size
        graph = csr_matrix((L * 0.5 * (c[A] + c[B]), (A, B)), (n, n))
        s = np.clip(np.round((np.asarray(start) - corner) / STEP).astype(int), 0, np.array(far.shape) - 1)
        dist, back = dijkstra(graph, directed=False, indices=int(s[0] * far.shape[1] + s[1]), return_predecessors=True)
        ends = np.flatnonzero(np.broadcast_to(goal(X, Y), far.shape).ravel())
        k = int(ends[np.argmin(dist[ends])])
        out = []
        while k >= 0:
            out.append(divmod(k, far.shape[1])); k = back[k]
        path = corner + STEP * np.array(out[::-1], float)
        path[0] = start
        self.old = path
        return path


def smooth(path, sigma=0.2, step=0.05):
    """Evenly spaced and rounded off, ends kept."""
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]
    if d[-1] < 2 * step:
        return path
    s = np.arange(0, d[-1], step)
    p = np.stack([np.interp(s, d, path[:, a]) for a in (0, 1)], 1)
    n = int(3 * sigma / step)
    k = np.exp(-0.5 * (np.arange(-n, n + 1) * step / sigma) ** 2)
    k /= k.sum()
    pad = np.concatenate([2 * p[0] - p[1:n + 1][::-1] if len(p) > n else np.repeat(p[:1], n, 0), p,
                          2 * p[-1] - p[-n - 1:-1][::-1] if len(p) > n else np.repeat(p[-1:], n, 0)])
    return np.stack([np.convolve(pad[:, a], k, "valid") for a in (0, 1)], 1)


def turn(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def weave_line(path, p):
    """The stretch of a winding path to walk along now -> (point on it, heading)."""
    k = int(np.argmin(np.hypot(*(path - p).T)))
    a, b = path[min(k + 3, len(path) - 1)], path[min(k + 15, len(path) - 1)]
    return a, np.arctan2(b[1] - a[1], b[0] - a[0])


def corridor_line(path, p, top=1.8):
    """The same along corridors, with the distance to the next bend and a speed that allows for it."""
    k = int(np.argmin(np.hypot(*(path - p).T)))
    rest = path[k:]
    a, b = rest[min(2, len(rest) - 1)], rest[min(14, len(rest) - 1)]
    th = np.arctan2(b[1] - a[1], b[0] - a[0])
    seg = np.diff(rest, axis=0)
    bend = np.flatnonzero(np.abs(turn(np.arctan2(seg[:, 1], seg[:, 0]) - th)) > 0.6)
    left = min(0.05 * (bend[0] if len(bend) else len(rest)), 2.0)
    return a, th, left, 1.0 + (top - 1.0) * np.clip(left - 0.4, 0, 1)
