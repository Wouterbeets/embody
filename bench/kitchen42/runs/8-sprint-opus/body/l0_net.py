"""L0: learned-movement kernel shared by every learned skill - dense policy, nearest stored frame, left/right mirror."""
import array
import ctypes
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = ctypes.CDLL(str(HERE / "librun_policy.so"))
DEC = 10             # servo ticks per policy step
MIRROR = [*range(6, 12), *range(6), 12, 13, 14, *range(22, 29), *range(15, 22)]      # left <-> right joint
FLIP = [-1.0 if i in (1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28) else 1.0 for i in range(29)]


def mirrored(v):
    return [FLIP[i] * v[MIRROR[i]] for i in range(29)]


def floats(name):
    raw = array.array("f")
    raw.frombytes((HERE / name).read_bytes())
    return (ctypes.c_float * len(raw)).from_buffer(raw)


class Policy:
    """NAME_policy.json (shape, rest pose, gains, action scale) + NAME_policy.bin (weights)."""

    def __init__(self, name):
        self.meta = m = json.loads((HERE / f"{name}_policy.json").read_text(encoding="utf-8"))
        self.w, self.layers = floats(f"{name}_policy.bin"), len(m["dims"]) - 1
        self.dims, self.x, self.y = (ctypes.c_int * len(m["dims"]))(*m["dims"]), (ctypes.c_float * m["dims"][0])(), (ctypes.c_float * m["dims"][-1])()
        self.q0, self.scale = m["q0"], m["scale"]
        self.kp, self.kd = m["kp"] + [1.5] * 14, m["kd"] + [0.15] * 14      # the hands stay relaxed

    def __call__(self, values):
        for i, v in enumerate(values):
            self.x[i] = v
        LIB.policy(self.w, self.dims, self.layers, self.x, self.y)
        return self.y


class Library:
    """Stored sequences as rows of (cost still to go, features), 20 ms apart; row + 1 is what comes next unless it is a last row."""

    def __init__(self, name):
        m = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
        self.rows, self.k, self.names, self.start = floats(f"{name}.bin"), len(m["weights"]), m["names"], m["start"]
        self.n, self.weights, self.last = len(self.rows) // (self.k + 1), m["weights"], frozenset(s - 1 for s in (*m["start"][1:], len(self.rows) // (self.k + 1)))
        self.x, self.best = (ctypes.c_float * self.k)(), ctypes.c_float()

    def nearest(self, features):
        """(row, cost) of the closest point of any sequence; also loads the features that cost() compares."""
        for i, v in enumerate(features):
            self.x[i] = self.weights[i] * v
        return LIB.nearest(self.rows, self.n, self.k, self.x, ctypes.byref(self.best)), self.best.value

    def cost(self, row):
        o = row * (self.k + 1)
        return self.rows[o] + sum((self.x[i] - self.rows[o + 1 + i]) ** 2 for i in range(self.k))

    def frame(self, row):
        o = row * (self.k + 1) + 1
        return [self.rows[o + i] / self.weights[i] for i in range(self.k)]

    def begin(self, row):
        return max(s for s in self.start if s <= row)

    def name(self, row):
        return self.names[self.start.index(self.begin(row))]
