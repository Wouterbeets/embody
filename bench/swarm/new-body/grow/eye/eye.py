"""The eye: finds kitchen things in the head camera and the wrist cameras. Numpy only; weights in eye.npz.

    eye = Eye()                      # threaded: tick() only hands work over and collects results
    things = eye.tick(state)         # every 2 ms tick. pose=(position, quaternion wxyz) may replace the pelvis pose in the state, e.g. from where.py

`things` is what the eye believes is there now, most certain first. Each Thing has
    kind    one of KINDS
    pos     metres in the pelvis frame of tick `eye.tick_seen` (the tick the last picture was taken, not now)
    room    the same place in the frame of the pelvis pose fed in; stays put while the robot walks
    doubt   metres, about one standard deviation along its worst direction, never under 8 mm
    normal  outward, for handles, buttons, doors, sink and faucet (towards the user); up, for objects. Pelvis frame, as is `long`
    long    half the longest axis: of the handle bar, lever, door, basin, or object (horizontally). Its sign means nothing
    half    half the height of a door or object, half the depth of a basin opening
    votes, score, last (tick last seen), views (places it was seen from)
`eye.seen` holds the raw finds of the last picture of each camera (dict head, l, r).

Points: a handle's is the middle of its bar, 6 mm behind the front; a button's is its face; a lever's the middle of the stick; a spout's the outlet;
a sink's the middle of the opening at rim height, with sink_corner at the corners; an object's the middle of its box; a door's the middle of its front.

Depth is measured, not guessed: a second of lidar hits (or the wrist camera's own depth) goes into the network beside the colours, and the network
says where the part lies relative to them. Without either it falls back to guessing from the picture, and says so in `doubt`.
A sink's middle is worked out from the corners seen around it, since nothing in the picture marks it.
"""
import math
import mmap
import queue
import struct
import threading
from pathlib import Path

import numpy as np

KINDS = ("drawer_handle", "door_handle", "appliance_handle", "mw_handle", "mw_start", "mw_stop", "coffee_button",
         "lever", "spout", "sink", "sink_corner", "object", "door")
FOCAL = {"head": 120 / math.tan(math.radians(89.24112750655473) / 2), "wrist": 60 / math.tan(math.radians(58.0) / 2)}
PRIOR = {"head": 1 / 1.3, "wrist": 1 / 0.3}        # inverse depth assumed where nothing was measured
SIZE = {"head": (240, 320), "wrist": (128, 224)}   # a wrist picture is 120 x 212; grey is put round it
GATHER = 500                                       # ticks of lidar kept
SAME_VIEW, SAME_ANGLE = 0.04, 0.08                 # m, and per metre of distance: views closer together than this share their errors
SHARED = 0.7                                       # part of the squared error that pictures from one place have in common
MERGE = 4.0                                        # squared doubts apart at which two tracks of one part become one
ALIKE = 0.6                                        # part that even views from different places have in common
FLOOR = 0.008                                      # m: doubt never claims better


# ------------------------------------------------------------------ geometry
def quat_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def look(pos, aim):
    z = np.subtract(pos, aim).astype(float)
    z /= np.linalg.norm(z)
    x = np.cross((0.0, 0.0, 1.0), z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1)


def rpy_mat(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])


HEAD_P, HEAD_R = np.array([0.0576235, 0.01753, 0.42987]), quat_mat((0.65925249, 0.25570717, -0.25570717, -0.65925249))      # in the torso
LIDAR_P, LIDAR_R = np.array([0.0002835, 0.00003, 0.428434]), rpy_mat(math.pi, 0.05112069379091391, 0.0)
WRIST = {s: (np.array([0.02, -0.02 * k, 0.075]), look((0.02, -0.02 * k, 0.075), (0.165, -0.03 * k, 0.0))) for s, k in (("l", 1), ("r", -1))}


class Body:
    """Where torso, arms and wrists are in the pelvis frame."""
    def __init__(self, table):
        self.parent, self.motor = table["parent"].astype(int), table["motor"].astype(int)
        self.p, self.R0 = table["pos"], np.stack([quat_mat(q) for q in table["quat"]])
        x, y, z = table["axis"].T
        o = np.zeros_like(x)
        K = np.stack([np.stack([o, -z, y], -1), np.stack([z, o, -x], -1), np.stack([-y, x, o], -1)], 1)
        self.A, self.B = self.R0 @ K, self.R0 @ K @ K
        self.torso, self.wrist = 2, {"l": 9, "r": 16}

    def links(self, q, upto=17):
        a = np.array([q[m] for m in self.motor[:upto]])
        L = self.R0[:upto] + np.sin(a)[:, None, None] * self.A[:upto] + (1 - np.cos(a))[:, None, None] * self.B[:upto]
        R, p = np.zeros((upto, 3, 3)), np.zeros((upto, 3))
        for i in range(upto):
            k = self.parent[i]
            R[i], p[i] = (L[i], self.p[i]) if k < 0 else (R[k] @ L[i], p[k] + R[k] @ self.p[i])
        return R, p


# ------------------------------------------------------------------ the network
class Net:
    """The trained U-Net, batch norms folded in. Pictures are height x width x channels, float32."""

    def __init__(self, w, kind):
        self.w = {k[len(kind) + 1:]: np.ascontiguousarray(w[k], np.float32) for k in w.files if k.startswith(kind + ".")}

    def conv(self, x, name, stride=1, dil=1):
        W, b = self.w[name + ".w"], self.w[name + ".b"]                    # W: (k*k*in, out)
        H, wd, c = x.shape
        k = int(round(math.sqrt(W.shape[0] / c)))
        if k == 1:
            y = x.reshape(-1, c) @ W
            y += b
            return y.reshape(H, wd, -1)
        pad = 1 if k == 4 else dil
        P = np.zeros((H + 2 * pad, wd + 2 * pad, c), np.float32)
        P[pad:-pad, pad:-pad] = x
        h2, w2 = (H + 2 * pad - dil * (k - 1) - 1) // stride + 1, (wd + 2 * pad - dil * (k - 1) - 1) // stride + 1
        X = np.empty((h2, w2, k * k, c), np.float32)
        for i in range(k):
            for j in range(k):
                X[:, :, i * k + j] = P[i * dil:i * dil + (h2 - 1) * stride + 1:stride, j * dil:j * dil + (w2 - 1) * stride + 1:stride]
        y = X.reshape(h2 * w2, -1) @ W
        y += b
        return y.reshape(h2, w2, -1)

    def block(self, x, name, dil=1):
        y = self.conv(relu(self.conv(x, name + ".a", 1, dil)), name + ".b")
        y += x
        return relu(y)

    def __call__(self, rgb, ex):
        c, r, B = self.conv, relu, self.block
        x = r(c(r(c(rgb, "s1", 2)), "s2", 2))
        x += c(ex, "ex")
        x4 = B(r(x), "b4.0")
        x8 = B(B(r(c(x4, "d8", 2)), "b8.0"), "b8.1")
        y = r(c(x8, "d16", 2))
        for i, d in enumerate((1, 2, 3, 1)):
            y = B(y, f"b16.{i}", d)
        y = twice(c(y, "u8"))
        y += c(x8, "l8")
        y = twice(c(B(r(y), "c8"), "u4"))
        y += c(x4, "l4")
        y = B(B(r(y), "c4.0"), "c4.1")
        return c(r(c(y, "h1")), "heat"), c(r(c(y, "r1")), "reg")


def relu(x):
    return np.maximum(x, 0, out=x)


def twice(x):
    return x.repeat(2, 0).repeat(2, 1)


def box(x, r):
    """Sum over a (2r+1) square, zeros outside."""
    P = np.zeros((x.shape[0] + 2 * r + 1, x.shape[1] + 2 * r + 1))
    P[r + 1:r + 1 + x.shape[0], r + 1:r + 1 + x.shape[1]] = x
    S = P.cumsum(0).cumsum(1)
    k = 2 * r + 1
    T = np.zeros((x.shape[0] + 2 * r + 1 + r, x.shape[1] + 2 * r + 1 + r))
    T[:S.shape[0], :S.shape[1]] = S
    T[S.shape[0]:, :S.shape[1]] = S[-1]
    T[:, S.shape[1]:] = T[:, S.shape[1] - 1:S.shape[1]]
    return (T[k:, k:] - T[:-k, k:] - T[k:, :-k] + T[:-k, :-k])[:x.shape[0], :x.shape[1]]


def extras(sw, n, up, high, kind):
    """What the network is told besides colour. sw, n: sum of inverse depth and number of depth points per 4x4-pixel cell."""
    h, w = n.shape
    n1, n3 = np.maximum(box(n, 1), 0), np.maximum(box(n, 4), 0)
    total = n.sum()
    w1, w3 = box(sw, 1) / np.maximum(n1, 1e-6), box(sw, 4) / np.maximum(n3, 1e-6)
    w3 = np.where(n3 >= 2.5, w3, sw.sum() / total if total > 20 else PRIOR[kind])
    ref = np.where(n1 >= 3.5, w1, w3)
    w0 = np.where(n > 0, sw / np.maximum(n, 1e-6), ref)
    f = FOCAL[kind] / 4
    x, y = np.meshgrid((np.arange(w) + 0.5 - w / 2) / f, -(np.arange(h) + 0.5 - h / 2) / f)
    ex = np.stack([np.log(ref), np.log1p(n1) / 3, np.clip(w0 / ref - 1, -1, 1) * 3, np.log1p(n), np.clip(w3 / ref - 1, -1, 1) * 3,
                   up[0] * x + up[1] * y - up[2], np.full_like(ref, high), x, y, np.full_like(ref, float(kind == "wrist"))], -1)
    return ex.astype(np.float32), ref


def peaks(heat, reg, ref, thr):
    """-> [(class, score, u, v, depth, spread in pixels, spread of log depth, normal, long, half)] in padded-picture pixels."""
    h, w, k = heat.shape
    P = np.full((h + 2, w + 2, k), -99.0, np.float32)
    P[1:-1, 1:-1] = heat
    ys, xs, cs = np.nonzero(heat > math.log(thr / (1 - thr)))
    out = []
    for y, x, c in zip(ys, xs, cs):
        if P[y + 1, x + 1, c] < P[y:y + 3, x:x + 3, c].max():
            continue
        r = reg[y, x].astype(float)
        z = 1 / (ref[y, x] * math.exp(min(2.0, max(-2.0, r[3]))))
        out.append((int(c), 1 / (1 + math.exp(-float(heat[y, x, c]))), (x + 0.5 + r[0]) * 4, (y + 0.5 + r[1]) * 4, z,
                    math.exp(min(2.0, max(-5.0, r[2]))) * 4, math.exp(min(1.0, max(-6.0, r[4]))), r[5:8] / max(1e-6, np.linalg.norm(r[5:8])), r[8:11] / 5, max(0.0, r[11] / 5)))
    return sorted(out, key=lambda o: -o[1])


# ------------------------------------------------------------------ things
class Thing:
    __slots__ = ("kind", "pos", "room", "doubt", "normal", "long", "half", "votes", "score", "last", "views", "cam", "cov", "front")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, kw.get(k))

    def __repr__(self):
        return f"{self.kind} at {np.round(self.pos, 3).tolist()} +-{self.doubt:.3f} ({self.votes:.1f} votes)"


class Track:
    """One part, gathered over views. Pictures from about the same place make the same mistake, so they are averaged, not counted as new knowledge."""

    def __init__(self, kind):
        self.kind, self.views, self.at = kind, [], None                    # views: [camera, its place, pictures, sum of weights, sum of weight @ place]
        self.votes, self.score, self.last, self.missed = 0.0, 0.0, 0, 0
        self.normal, self.long, self.half, self.w = np.zeros(3), np.zeros(3), 0.0, 0.0

    def add(self, s, eye, tick, Rp):
        """s: a sighting, whose directions are in the pelvis frame of its picture (Rp turns them into the room, where they are kept)."""
        same = max(SAME_VIEW, SAME_ANGLE * np.linalg.norm(s.room - eye))
        v = next((v for v in self.views if v[0] == s.cam and np.linalg.norm(v[1] - eye) < same), None)
        if v is None:
            v = [s.cam, eye, 0, np.zeros((3, 3)), np.zeros(3)]
            self.views = self.views[-11:] + [v]
        L = np.linalg.inv(s.cov)
        v[2], v[3], v[4] = v[2] + 1, v[3] + L, v[4] + L @ s.room
        self.at = None
        long = Rp @ s.long
        long = long if long @ self.long >= 0 else -long
        for name, new in (("normal", Rp @ s.normal), ("long", long), ("half", s.half)):
            setattr(self, name, (getattr(self, name) * self.w + new * s.score) / (self.w + s.score))
        self.w = min(self.w + s.score, 6.0)
        self.votes, self.score, self.last, self.missed = self.votes + s.score, max(0.9 * self.score, s.score), tick, 0

    def place(self):
        if self.at is None:
            k = [1 / (v[2] * (SHARED + (1 - SHARED) / v[2])) for v in self.views]
            C = np.linalg.inv(sum(a * v[3] for a, v in zip(k, self.views)) + 1e-6 * np.eye(3))
            g = np.array([a * np.linalg.eigvalsh(v[3])[0] for a, v in zip(k, self.views)])       # what each place knows along its worst direction
            self.at = C @ sum(a * v[4] for a, v in zip(k, self.views)), C * (1 + ALIKE * (g.sum() ** 2 / (g @ g) - 1))
        return self.at

    def join(self, o):
        """Take in a second track of the same part."""
        self.views = (o.views + self.views)[-12:]
        self.votes, self.score, self.last, self.missed, self.at = self.votes + o.votes, max(self.score, o.score), max(self.last, o.last), min(self.missed, o.missed), None


class Eye:
    def __init__(self, weights=None, threaded=True, lidar=True, wrists=5.0, threshold=0.3):
        """lidar=False ignores it. wrists: pictures a second read from each wrist camera (0: none)."""
        z = np.load(weights or Path(__file__).with_name("eye.npz"))
        self.net, self.body = {k: Net(z, k) for k in SIZE}, Body({k: z["body." + k] for k in ("parent", "motor", "pos", "quat", "axis")})
        self.fix = z["doubt"] if "doubt" in z.files else np.ones((2, 2, len(KINDS), 2))      # measured spread over claimed: camera, depth sensed, class, across/along
        self.threshold = np.full(len(KINDS), float(threshold))
        if "threshold" in z.files:
            self.threshold = z["threshold"]                                # a row each for head and wrists; one row serves both
        self.use_lidar, self.wrist_gap = lidar, (500 / wrists if wrists else None)
        self.past, self.maps = [None] * 256, {}
        self.seqs, self.wrist_due = {}, {"l": 0, "r": 0}
        self.scene()
        self.jobs, self.threaded, self.lock = queue.Queue(), threaded, threading.Lock()
        self.busy = 0
        if threaded:
            threading.Thread(target=self._work, daemon=True).start()

    def scene(self):
        """Forget everything: a new kitchen, or the robot was put somewhere else."""
        self.tracks, self.cloud, self.seen, self.things, self.tick_seen, self.era = [], [], {}, [], -1, getattr(self, "era", 0) + 1

    def forget(self, *kinds):
        """Drop what is known of these kinds, e.g. objects after they were pushed."""
        with self.lock:
            self.tracks = [t for t in self.tracks if t.kind not in kinds]
            self.things = [t for t in self.things if t.kind not in kinds]

    def find(self, kind, votes=1.5):
        """-> [(place in the room, doubt, votes, tick last seen)], best first."""
        return [(t.room, t.doubt, t.votes, t.last) for t in self.things if t.kind == kind and t.votes >= votes]

    # ------------------------------------------------------------ every tick
    def tick(self, state, pose=None):
        t, b = state["tick"], state["body"]
        pos, quat = pose or (b["pelvis_pos"], b["pelvis_quat"])
        self.past[t & 255] = (t, pos, quat, state["motors"]["q"])
        r = state.get("retina")
        if r and r.get("seq") != self.seqs.get("head"):
            first, self.seqs["head"] = "head" not in self.seqs, r["seq"]
            if not first and self.busy < 4:                                # the first number may be old: its tick is unknown
                got = self._head(r)
                if got is not None:
                    self._hand("head", t, got)
        senses = state.get("senses") or {}
        if self.use_lidar and "lidar" in senses:
            s = senses["lidar"]
            if s["seq"] != self.seqs.get("lidar"):
                self.seqs["lidar"] = s["seq"]
                got = self._frame(s["path"])
                if got:
                    self._hand("lidar", got[0], np.frombuffer(got[3], np.float32).reshape(-1, 4))
        if self.wrist_gap:
            for side in "lr":
                s = senses.get("wrist_" + side)
                if s and s["seq"] != self.seqs.get(side) and t >= self.wrist_due[side] and self.busy < 2:
                    self.seqs[side], self.wrist_due[side] = s["seq"], t + self.wrist_gap
                    got = self._frame(s["path"])
                    if got:
                        self._hand(side, *got)
        return self.things

    def _hand(self, name, tick, *load):
        """Give a piece of work, with the poses it needs, to the thread; or do it now."""
        if name == "lidar":
            need = {int(k): self.past[(tick - k) & 255] for k in range(0, 50, 5)}
        else:
            need = {0: self.past[tick & 255]}
        need = {k: v for k, v in need.items() if v and v[0] == tick - k}
        if 0 not in need:
            return
        job = (name, tick, need, load, self.era)
        if self.threaded:
            self.busy += 1
            self.jobs.put(job)
        else:
            self._do(job)

    def _work(self):
        while True:
            job = self.jobs.get()
            try:
                self._do(job)
            except Exception as e:                                         # one bad picture must not blind the robot for good
                self.fault = e
            self.busy -= 1

    def _map(self, path):
        if path not in self.maps:
            seen = Path("/live/senses") / Path(path).name                  # the runner names the file by its place outside the body's jail
            with open(seen if seen.exists() else path, "rb") as f:
                self.maps[path] = mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ)
        return self.maps[path]

    def _head(self, r):
        try:
            m = self._map(r["path"])
        except (OSError, ValueError):
            return None
        magic, _, seq, w, h, c = struct.unpack_from("<IIQIII", m, 0)
        if magic != 0x41544552 or seq >> 63:
            return None
        img = np.frombuffer(m, np.uint8, h * w * c, 64).reshape(h, w, c)[:, :320].copy()
        return img if struct.unpack_from("<Q", m, 8)[0] == seq else None

    def _frame(self, path):
        try:
            m = self._map(path)
        except (OSError, ValueError):
            return None
        _, _, seq, tick, rows, cols, n = struct.unpack_from("<IIQQIII", m, 0)
        if seq >> 63 or not seq:
            return None
        raw = m[64:64 + n]
        return (tick, rows, cols, raw) if struct.unpack_from("<Q", m, 8)[0] == seq else None

    # ------------------------------------------------------------ on the thread
    def _do(self, job):
        name, tick, need, load, era = job
        if era != self.era:
            return
        if name == "lidar":
            return self._lidar(tick, need, load[0])
        _, pos, quat, q = need[0]
        Rp, pp = quat_mat(np.asarray(quat, float) / np.linalg.norm(quat)), np.asarray(pos, float)
        R, p = self.body.links(q)
        if name == "head":
            kind, img = "head", load[0]
            Rc, pc = R[self.body.torso] @ HEAD_R, p[self.body.torso] + R[self.body.torso] @ HEAD_P
        else:
            rows, cols, raw = load
            k = rows * cols
            kind, img = "wrist", np.frombuffer(raw, np.uint8, k * 3).reshape(rows, cols, 3)
            depth = np.frombuffer(raw, np.uint16, k, k * 3).reshape(rows, cols) * 1e-4
            i = self.body.wrist[name]
            Rc, pc = R[i] @ WRIST[name][1], p[i] + R[i] @ WRIST[name][0]
        Rw, pw = Rp @ Rc, pp + Rp @ pc                                     # the camera in the room
        H, W = SIZE[kind]
        if kind == "head":
            sw, n = self._raster(tick, Rw, pw)
        else:
            sw, n = np.zeros((H, W)), np.zeros((H, W))
            y0, x0 = (H - rows) // 2, (W - cols) // 2
            n[y0:y0 + rows, x0:x0 + cols] = depth > 0
            sw[y0:y0 + rows, x0:x0 + cols] = np.where(depth > 0, 1 / np.maximum(depth, 0.03), 0)
            sw, n = (a.reshape(H // 4, 4, W // 4, 4).sum((1, 3)) / 4 for a in (sw, n))           # by 4: the network learned from depth of half the size
            full = np.full((H, W, 3), 127, np.uint8)
            full[y0:y0 + rows, x0:x0 + cols] = img
            img = full
        ex, ref = extras(sw, n, Rw[2], pw[2], kind)
        heat, reg = self.net[kind]((img.astype(np.float32) / 255 - 0.45) / 0.27, ex)
        least = np.atleast_2d(self.threshold)[-1 if kind == "wrist" else 0]
        found = peaks(heat, reg, ref, float(least.min()))
        sensed = int(n.sum() > 200)
        f, seen = FOCAL[kind], []
        for c, score, u, v, z, su, sz, nrm, long, half in found:
            if score < least[c] or not 0.03 < z < 4:
                continue
            ray = np.array([(u - W / 2) / f, (H / 2 - v) / f, -1.0])
            a, b = self.fix[int(kind == "wrist"), sensed, c]
            across, along = a * su * z / f + 0.002, b * sz * z + 0.002
            d = Rw @ ray
            d /= np.linalg.norm(d)
            C = across ** 2 * np.eye(3) + max(along ** 2 - across ** 2, 0) * np.outer(d, d)
            local = pc + Rc @ (ray * z)
            seen.append(Thing(kind=KINDS[c], pos=local, room=pp + Rp @ local, doubt=max(FLOOR, across, along), normal=Rc @ nrm, long=Rc @ long, half=half,
                              votes=score, score=score, last=tick, views=1, cam=name, cov=C))
        with self.lock:
            if era != self.era:
                return
            self._gather(seen, name, tick, Rw, pw, Rp, pp, kind, ref, n, p)
            basins(seen, Rp, pp)
            self.seen[name] = seen

    def _lidar(self, tick, need, P):
        out = []
        for k in range(0, 50, 5):
            ps = need.get(k)
            part = P[np.abs(P[:, 3] - 2 * k) < 1]                          # age in ms, 2 ms a tick
            if ps is None or not len(part):
                continue
            R, p = self.body.links(ps[3])
            t, Rp = self.body.torso, quat_mat(np.asarray(ps[2], float) / np.linalg.norm(ps[2]))
            q = p[t] + (LIDAR_P + part[:, :3].astype(float) @ LIDAR_R.T) @ R[t].T
            arm = np.min(((q[:, None] - p[None, 5:]) ** 2).sum(-1), 1) < 0.14 ** 2           # own forearms and hands: true only for this moment
            out.append(np.concatenate([np.asarray(ps[1]) + q @ Rp.T, arm[:, None]], 1))
        if out:
            self.cloud = [c for c in self.cloud if tick - c[0] < GATHER] + [(tick, np.concatenate(out))]

    def _raster(self, tick, R, p):
        sw, n = np.zeros(4800), np.zeros(4800)
        cloud = [c for c in self.cloud if -60 < tick - c[0] < GATHER]
        if cloud:
            new = max(c[0] for c in cloud)
            P = np.concatenate([c[1][:, :3] if c[0] == new else c[1][c[1][:, 3] == 0, :3] for c in cloud])
            q = (P - p) @ R
            q = q[q[:, 2] < -0.08]
            z, f = -q[:, 2], FOCAL["head"] / 4
            x, y = np.floor(40 + f * q[:, 0] / z).astype(int), np.floor(30 - f * q[:, 1] / z).astype(int)
            ok = (x >= 0) & (x < 80) & (y >= 0) & (y < 60)
            i = y[ok] * 80 + x[ok]
            sw, n = np.bincount(i, 1 / z[ok], 4800), np.bincount(i, None, 4800).astype(float)
        return sw.reshape(60, 80), n.reshape(60, 80)

    def _gather(self, seen, cam, tick, Rw, pw, Rp, pp, kind, ref, n, links):
        pairs, places = [], [t.place() for t in self.tracks]
        for i, s in enumerate(seen):
            for k, t in enumerate(self.tracks):
                if t.kind == s.kind:
                    e = s.room - places[k][0]
                    if e @ e < 0.35 ** 2:
                        pairs.append((float(e @ np.linalg.solve(places[k][1] + s.cov + 6e-5 * np.eye(3), e)), i, k))
        ui, uk = set(), set()
        for d, i, k in sorted(pairs):
            if d < 14 and i not in ui and k not in uk:
                ui.add(i), uk.add(k)
                self.tracks[k].add(seen[i], pw, tick, Rp)
        H, W = SIZE[kind]
        f, arms = FOCAL[kind], (pp + links[5:] @ Rp.T - pw) @ Rw
        arms = arms[arms[:, 2] < -0.05]
        arms = arms[:, :2] / -arms[:, 2:]
        for k, t in enumerate(self.tracks):                                # should have been seen, and was not
            if k in uk:
                continue
            q = (places[k][0] - pw) @ Rw
            z = -q[2]
            if not 0.15 < z < 1.6 or cam != "head" and z > 0.5:
                continue
            x, y = q[0] / z, q[1] / z
            if abs(x) * f > W / 2 - 16 or abs(y) * f > H / 2 - 16:
                continue
            cell = int((H / 2 - y * f) / 4), int((W / 2 + x * f) / 4)
            if n[cell] and 1 / ref[cell] < z - 0.12 or len(arms) and np.min((arms[:, 0] - x) ** 2 + (arms[:, 1] - y) ** 2) < 0.2 ** 2:
                continue                                                   # something stands before it
            t.missed += 1
        for i, s in enumerate(seen):
            if i not in ui:
                t = Track(s.kind)
                t.add(s, pw, tick, Rp)
                self.tracks.append(t)
        self.tracks = [t for t in self.tracks if t.missed < 5 + min(t.votes, 5) and (t.votes > 2 or tick - t.last < 500)]
        for k in range(len(self.tracks) - 1, 0, -1):                       # two tracks of one part: never seen in the same picture, and as close as their doubts
            t = self.tracks[k]
            for u in self.tracks[:k]:
                if u.kind == t.kind and u.last != t.last:
                    (a, A), (b, B) = u.place(), t.place()
                    if np.sum((a - b) ** 2) < 0.2 ** 2 and (a - b) @ np.linalg.solve(A + B, a - b) < MERGE:
                        u.join(t)
                        del self.tracks[k]
                        break
        out = []
        for t in self.tracks:
            m, C = t.place()
            out.append(Thing(kind=t.kind, pos=Rp.T @ (m - pp), room=m, doubt=max(FLOOR, math.sqrt(np.linalg.eigvalsh(C)[-1])), normal=Rp.T @ unit(t.normal), long=Rp.T @ t.long,
                             half=t.half, votes=t.votes, score=t.score, last=t.last, views=len(t.views), cam=cam, cov=C, front=unit(t.normal)))
        basins(out, Rp, pp)
        out.sort(key=lambda o: -o.votes)
        self.things, self.tick_seen = out, tick


def basins(things, Rp, pp):
    """Nothing marks the middle of a sink, but its corners are sharp: each sink is moved to where the rectangle through the corners found has its middle."""
    corners = [t for t in things if t.kind == "sink_corner"]
    for t in things:
        if t.kind == "sink" and corners:
            long = Rp @ t.long
            x, C = basin(t.room, t.cov, long, t.half, corners)
            t.room, t.cov, t.pos, t.half = x[:3], C[:3, :3], Rp.T @ (x[:3] - pp), float(x[5])
            t.long = Rp.T @ (x[4] * np.array([math.cos(x[3]), math.sin(x[3]), 0.0]))
            t.doubt = max(FLOOR, math.sqrt(np.linalg.eigvalsh(t.cov)[-1]))


def basin(room, cov, long, half, corners):
    """-> (middle, heading, half length, half depth) of a level rectangle, and its covariance. Starts from the network's own answer, held loosely."""
    x = np.array([*room, math.atan2(long[1], long[0]), max(math.hypot(long[0], long[1]), 0.08), max(half, 0.08)])
    x0, W = x.copy(), np.zeros((6, 6))
    W[:3, :3] = np.linalg.inv(1.5 * cov)
    W[3, 3], W[4, 4], W[5, 5] = 1 / 0.15 ** 2, 1 / 0.06 ** 2, 1 / 0.06 ** 2          # rad and metres it is trusted to
    P = np.linalg.inv(W)
    know = [np.linalg.inv(c.cov + 2.5e-5 * np.eye(3)) for c in corners]
    for _ in range(6):
        e1, e2 = np.array([math.cos(x[3]), math.sin(x[3]), 0.0]), np.array([-math.sin(x[3]), math.cos(x[3]), 0.0])
        pairs = []
        for i, j in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            J = np.column_stack([np.eye(3), i * x[4] * e2 - j * x[5] * e1, i * e1, j * e2])
            m, S = x[:3] + i * x[4] * e1 + j * x[5] * e2, J @ P @ J.T + 1e-4 * np.eye(3)
            for k, c in enumerate(corners):
                e = c.room - m
                d = float(e @ np.linalg.solve(S + c.cov, e))
                if d < 16:
                    pairs.append((d, k, (i, j), J, e))
        A, g, used = W.copy(), W @ (x0 - x), set()
        for d, k, at, J, e in sorted(pairs, key=lambda o: o[0]):
            if k not in used and at not in used:
                used |= {k, at}
                A += J.T @ know[k] @ J
                g += J.T @ know[k] @ e
        step = np.linalg.solve(A, g)
        x = x + step
        if np.abs(step).max() < 1e-4:
            break
    return x, np.linalg.inv(A)


def unit(v):
    return v / max(1e-9, np.linalg.norm(v))
