"""What is in front of the hand, and does it touch? From the wrist camera's depth and the fingers' force cells.

    near = Near()
    near.tick(state)                        # every state line: remembers touch and which pictures there are
    v = near.look("r")                      # the newest picture of that hand, or None. Work is done only when asked, about 5 ms
    v["wall"]                               # the broad surface in view: {"normal", "gap"}: gap is pinch point to surface, metres
    v["thing"]                              # what stands out from it, nearest the pinch point: {"mid", "size", "long", "bar", ...} or None
    near.touch("r")                         # {"force", "parts", "at", "grip", "hook", "any", "source"}

Places and directions are in the wrist_yaw link's frame of the picture's own tick: x runs along the fingers, the palm looks to -y on the
left hand and +y on the right. to_pelvis(v, point) carries one over with the joints of that same tick.
Without the camera look() gives None. Without force cells touch() falls back on finger joints that stop short, and says so.
"""
import math
import struct
from collections import deque

import numpy as np

import kin

SIZE, FOVY = (212, 120), 58.0
EYE, AIM = np.array([0.02, -0.02, 0.075]), np.array([0.165, -0.03, 0.0])           # left hand; y flips on the right
F = SIZE[1] / 2 / math.tan(math.radians(FOVY / 2))
STRIDE = 3
SHARE, HIDE = 0.7, 0.0                                   # share of the hidden half to add behind a thing, and behind a bar
PARTS = ("thumb",) * 7 + ("middle",) * 7 + ("index",) * 7 + ("palm",) * 12
FINGERS = {"l": range(29, 36), "r": range(36, 43)}
_v, _u = np.mgrid[STRIDE // 2:SIZE[1]:STRIDE, STRIDE // 2:SIZE[0]:STRIDE]
RAYS = np.stack([(_u + 0.5 - SIZE[0] / 2) / F, (SIZE[1] / 2 - _v - 0.5) / F, -np.ones(_u.shape)], -1)


def camera(side):
    """(R, p) of the wrist camera in its link; it looks along -z with +y up."""
    s = np.array([1.0, 1.0 if side == "l" else -1.0, 1.0])
    p, a = EYE * s, AIM * s
    z = (p - a) / np.linalg.norm(p - a)
    x = np.cross((0, 0, 1.0), z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1), p


CAMERA = {s: camera(s) for s in "lr"}
PINCH = {"l": AIM, "r": AIM * (1, -1, 1)}


def _cells():
    """Where the 33 force cells sit: (link, place) for the left hand. Same order as the wire."""
    out, g = [], 0.0045
    for link in ("thumb_2", "middle_1", "index_1"):
        out += [(link, along, z) for along in (0.014, 0.023) for z in (-g, g)] + [(link, 0.040, z) for z in (-0.007, 0.0, 0.007)]
    cells = [(f"hand_{l}_link", (0.0, -a, z) if l == "thumb_2" else (a, 0.0, z)) for l, a, z in out]
    for cx, cz in ((0.105, 0.024), (0.105, -0.024), (0.075, 0.0)):
        cells += [("wrist_yaw_link", (cx + i, 0.0, cz + k)) for i in (-g, g) for k in (-g, g)]
    return cells


CELLS = {}
for _s, _n, _f in (("l", "left", 1.0), ("r", "right", -1.0)):
    CELLS[_s] = [kin.LINK[f"{_n}_{l}"] for l, _ in _cells()], np.array([p for _, p in _cells()]) * (1, _f, 1)
CAPS = {s: [(i, np.array(r["capsule"])) for i, r in enumerate(kin.ROWS) if r["name"].startswith(n + "_hand") or r["name"] == n + "_wrist_yaw_link"] for s, n in (("l", "left"), ("r", "right"))}


def read_picture(note):
    """-> depth in metres (h x w, 0 = unknown) of the frame file named in the state, or None if it is torn, gone or newer than the note."""
    try:
        with open(note["path"], "rb") as f:
            raw = f.read()
            f.seek(8)
            again = struct.unpack("<Q", f.read(8))[0]
    except (OSError, KeyError, struct.error):
        return None
    _, _, seq, tick, h, w, size = struct.unpack_from("<IIQQIII", raw)
    if seq != again or seq >> 63 or tick != note["tick"]:
        return None
    return np.frombuffer(raw, np.uint16, h * w, 64 + h * w * 3).reshape(h, w) * 1e-4


class Near:
    def __init__(self):
        self.q, self.note, self.cells, self.done = deque(maxlen=60), {}, None, {}
        self.short = {"l": 0.0, "r": 0.0}

    def tick(self, state):
        s, t = state.get("senses") or {}, state["tick"]
        self.q.append((t, state["motors"]["q"]))
        for side in "lr":
            if f"wrist_{side}" in s:
                self.note[side] = s[f"wrist_{side}"]
        self.cells = s.get("tactile")
        want, have = (state.get("applied") or {}).get("q"), state["motors"]["q"]
        if want is not None:
            for side in "lr":                              # how far the fingers stop short of where they were sent, slowly followed
                e = max(abs(want[i] - have[i]) for i in FINGERS[side][1:])
                self.short[side] += 0.02 * (e - self.short[side])

    def joints(self, tick):
        return next((q for t, q in reversed(self.q) if t <= tick), None)

    # ---- touch
    def touch(self, side, light=0.3):
        name = "left" if side == "l" else "right"
        if self.cells is None:                             # empty fingers end within 0.010 rad, the thinnest grip reads 0.021
            on = self.short[side] > 0.015
            return {"force": None, "parts": {}, "at": None, "grip": on, "hook": on, "any": on, "source": "joints"}
        f = np.array(self.cells[side])
        parts = {}
        for p, x in zip(PARTS, f):
            parts[p] = parts.get(p, 0.0) + float(x)
        total, at = float(f.sum()), None
        if total > light:
            R, p = kin.links(self.joints(self.cells["tick"]), True)
            i, c = CELLS[side]
            w = kin.LINK[f"{name}_wrist_yaw_link"]
            at = ((np.einsum("nij,nj->ni", R[i], c) + p[i] - p[w]) * f[:, None]).sum(0) / total @ R[w]
        fingers = max(parts["index"], parts["middle"])
        grip = parts["thumb"] > light and max(fingers, parts["palm"]) > light                # held from two sides
        hook = fingers > 1.0 and self.short[side] > 0.015                                    # fingers bent round something, thumb free
        return {"force": total, "parts": parts, "at": at, "grip": grip, "hook": hook, "any": total > light, "source": "cells"}

    # ---- sight
    def look(self, side):
        note = self.note.get(side)
        if note is None:
            return None
        if side in self.done and self.done[side][0] == note["seq"]:
            return self.done[side][1]
        z, q = read_picture(note), self.joints(note["tick"])
        if z is None or q is None:
            return None
        out = see(z, q, side)
        out["tick"], out["q"], out["side"] = note["tick"], q, side
        self.done[side] = note["seq"], out
        return out


def to_pelvis(view, point):
    R, p = kin.links(view["q"])
    w = kin.LINK[("left" if view["side"] == "l" else "right") + "_wrist_yaw_link"]
    return R[w] @ np.asarray(point) + p[w]


def see(depth, q, side):
    """One depth picture -> the broad surface and the thing that stands out from it."""
    z = depth[STRIDE // 2::STRIDE, STRIDE // 2::STRIDE]
    R, p = CAMERA[side]
    P = (RAYS * z[..., None]) @ R.T + p
    ok = (z > 0) & ~_own(P, q, side)
    out = {"wall": None, "thing": None, "seen": float(ok.mean())}
    if ok.sum() < 60:
        return out
    X = P[ok]
    plane = _plane(X, p)
    pinch = PINCH[side]
    if plane:
        n, d, share = plane
        out["wall"] = {"normal": n, "gap": float(n @ pinch - d), "share": share}
        up = P @ n - d
        sig = 0.0005 + 0.02 * z * z
        stand = ok & (up > np.maximum(0.007, 3.5 * sig))
    else:
        stand, up = ok, None
    best = None
    for k in _pieces(stand, z):
        if len(k[0]) < 8:
            continue
        Y = P[k]
        away = float(np.linalg.norm(Y - pinch, axis=1).min())
        if best is None or away < best[0]:
            best = away, Y, k
    if best is None:
        return out
    away, Y, k = best
    edge = bool((k[0] == 0).any() or (k[1] == 0).any() or (k[0] == z.shape[0] - 1).any() or (k[1] == z.shape[1] - 1).any())
    out["thing"] = _shape(Y, plane, away, edge, z[k], p)
    return out


def _own(P, q, side):
    """Pixels on the robot's own fingers."""
    R, p = kin.links(q, True)
    w = kin.LINK[("left" if side == "l" else "right") + "_wrist_yaw_link"]
    out = np.zeros(P.shape[:2], bool)
    for i, c in CAPS[side]:
        a, b = (R[w].T @ (R[i] @ c[j:j + 3] + p[i] - p[w]) for j in (0, 3))
        v = b - a
        t = np.clip(((P - a) @ v) / max(v @ v, 1e-9), 0, 1)
        out |= ((P - a - t[..., None] * v) ** 2).sum(-1) < (c[6] + 0.010) ** 2
    return out


def _plane(X, eye, tries=60):
    """The surface most of the picture lies on: (normal towards the camera, offset, share) or None."""
    r = np.random.default_rng(len(X))
    S = X[r.integers(0, len(X), 400)]
    A, B, C = (X[r.integers(0, len(X), tries)] for _ in range(3))
    n = np.cross(B - A, C - A)
    size = np.linalg.norm(n, axis=1)
    k = size > 2e-4                                        # three points far enough apart to say something
    if not k.any():
        return None
    n, A = n[k] / size[k, None], A[k]
    near = np.abs(S @ n.T - (n * A).sum(1)) < 0.006
    j = near.sum(0).argmax()
    n, d = n[j], float(n[j] @ A[j])
    for tol in (0.008, 0.006, 0.006):
        Y = X[np.abs(X @ n - d) < tol]
        if len(Y) < 40:
            return None
        m = Y.mean(0)
        n = np.linalg.eigh(np.cov((Y - m).T))[1][:, 0]
        d = float(n @ m)
    if n @ eye < d:
        n, d = -n, -d
    share = float((np.abs(X @ n - d) < 0.008).mean())
    return (n, d, share) if share > 0.2 else None


def _pieces(mask, z):
    """Connected patches of the picture; neighbours must agree in depth."""
    todo, (h, w) = mask.copy(), mask.shape
    zz = z.tolist()
    for i, j in zip(*np.nonzero(mask)):
        if not todo[i, j]:
            continue
        todo[i, j], stack, a, b = False, [(int(i), int(j))], [], []
        while stack:
            y, x = stack.pop()
            a.append(y)
            b.append(x)
            for c, e in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1), (y - 2, x), (y + 2, x), (y, x - 2), (y, x + 2)):
                if 0 <= c < h and 0 <= e < w and todo[c, e] and abs(zz[c][e] - zz[y][x]) < 0.025:
                    todo[c, e] = False
                    stack.append((c, e))
        yield np.array(a), np.array(b)


def _shape(Y, plane, away, edge, z, eye):
    """Middle, sizes and long direction. Over a surface the hidden lower part is filled in down to that surface."""
    cell = float(np.median(z)) * STRIDE / F                # a pixel's width at that distance: the outline is half of one short on each side
    if plane:
        n, d, _ = plane
        up = Y @ n - d
        flat = Y - up[:, None] * n
        high = float(np.percentile(up, 96))
    else:
        n = -Y.mean(0) / np.linalg.norm(Y.mean(0))
        flat, up, high, d = Y - (Y @ n)[:, None] * n, Y @ n, None, None
    m = flat.mean(0)
    a = np.cross(n, (1.0, 0, 0) if abs(n[0]) < 0.8 else (0, 1.0, 0))
    a /= np.linalg.norm(a)
    b = np.cross(n, a)
    U = np.stack([(flat - m) @ a, (flat - m) @ b], 1)
    vec = np.linalg.eigh(np.cov(U.T))[1]
    U = U @ vec                                            # second column: the long way
    lo, hi = np.percentile(U, 1.5, 0), np.percentile(U, 98.5, 0)
    c = (vec @ ((lo + hi) / 2))
    size = hi - lo + cell
    long = vec[0, 1] * a + vec[1, 1] * b
    mid = m + c[0] * a + c[1] * b
    low = float(np.percentile(up, 4))
    if plane:
        bar = bool(size[1] > 2.2 * size[0] and size[0] < 0.045 and 0.012 < high < 0.11)
        mid = mid + (high - min(size[0] / 2, high / 2) if bar else high / 2) * n
        view = m - eye                                     # one side is hidden: take the thing to be as deep as it is broad, within reason
        view -= (view @ n) * n
        if np.linalg.norm(view) > 1e-3:
            view /= np.linalg.norm(view)
            x, y = flat @ view, flat @ np.cross(n, view)
            deep, broad = np.ptp(np.percentile(x, (1.5, 98.5))) + cell, np.ptp(np.percentile(y, (1.5, 98.5))) + cell
            if bar:
                mid = mid + max(0.0, HIDE * size[0]) * (view - (view @ long) * long)
            else:
                mid = mid + min(max(0.0, broad - deep), 0.03) * SHARE * view
    else:
        bar = bool(size[1] > 3 * size[0] and size[0] < 0.045)
        mid = mid + float(np.median(up)) * n
    return {"mid": mid, "size": (float(size[0]), float(size[1]), high), "long": long, "bar": bar, "away": away, "cut": edge, "low": low, "pixels": len(Y)}
