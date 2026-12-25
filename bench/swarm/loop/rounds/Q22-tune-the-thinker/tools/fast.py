"""The fast loop from Python: builds fast.c once, prepares trials exactly as the kit does, runs them on all cores."""
import ctypes
import hashlib
import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LOOP = HERE.parents[2]
sys.path[:0] = [str(LOOP.parents[1] / "robo"), str(LOOP / "kit")]
from model import HUMANOID_XML  # noqa: E402

spec = importlib.util.spec_from_file_location("late", LOOP / "kit/robo12late/play.py")
late = importlib.util.module_from_spec(spec)
spec.loader.exec_module(late)
play = late.play
FAMILIES = play.FAMILIES
# delays: None for the drawn ones, one pair for all trials, or a list with a pair per trial
SCORE, PROGRESS, UPTIME, FALLS, REACHED, EFFORT, SLIDE, SKATED, STEPS, SLOWEST, FALL_T = range(11)      # columns of a result


class Trial(ctypes.Structure):
    _fields_ = [("seed", ctypes.c_int64), ("family", ctypes.c_int), ("nev", ctypes.c_int), ("ev_t", ctypes.c_int * 3), ("late", ctypes.c_int), ("motor", ctypes.c_double),
                ("ev", ctypes.c_double * 4 * 3), ("route", ctypes.c_double * 2 * 401)]


FLAGS = "-O3 -march=native -ffp-contract=off -fno-math-errno -fcx-limited-range".split()      # the body is built with the same ones


def build():
    mj = Path(importlib.util.find_spec("mujoco").origin).parent
    lib = next(p for p in mj.glob("libmujoco.so.*"))
    key = hashlib.sha256(b"".join((HERE / f).read_bytes() for f in ("fast.c", "think.h", "foresee.h", "hear.h", "wbc.h"))).hexdigest()[:12]
    out = Path(tempfile.gettempdir()) / f"q22-fast-{key}.so"
    if not out.exists():
        tmp = out.with_suffix(f".{os.getpid()}")
        subprocess.run(["gcc", *FLAGS, "-shared", "-fPIC", "-o", tmp, HERE / "fast.c", f"-I{mj}/include",
                        lib, f"-Wl,-rpath,{mj}", "-lm", "-lpthread"], check=True)
        tmp.replace(out)
    return ctypes.CDLL(str(out))


LIB = build()
LIB.fast_load.restype = ctypes.c_void_p
NP = LIB.fast_np()
P0, STEP = np.zeros(NP), np.zeros(NP)
LIB.fast_p0(P0.ctypes.data_as(ctypes.c_void_p), STEP.ctypes.data_as(ctypes.c_void_p))
LIB.fast_name.restype = ctypes.c_char_p
NAMES = [LIB.fast_name(i).decode() for i in range(NP)]


@lru_cache(None)
def model(mode):
    with tempfile.NamedTemporaryFile("w", suffix=".xml") as f:
        f.write(HUMANOID_XML)
        f.flush()
        return ctypes.c_void_p(LIB.fast_load(f.name.encode(), mode))


@lru_cache(20000)
def trial(family, seed, squeeze=1., delays=None):
    """Route and faults as world.py and play.py draw them; squeeze < 1 brings the faults forward for shorter search trials.
    delays: (time constant of the motors in ms, age of the senses in ticks) instead of the drawn ones."""
    import math
    t = Trial(seed=seed, family=FAMILIES.index(family))
    t.motor, t.late = delays or late.draw(family, seed)
    rng = random.Random(seed * 7919 + 3)
    x = y = h = 0.
    for i in range(400):
        h = max(-.8, min(.8, h + rng.uniform(-.5, .5)))
        d = rng.uniform(3., 6.)
        x, y = round(x + d * math.cos(h), 2), round(y + d * math.sin(h), 2)
        t.route[i + 1][0], t.route[i + 1][1] = x, y
    events = late.plan(family, random.Random(f"{family}:{seed}"))
    t.nev = len(events)
    keys = {"weak_knee": ("leg", "gain"), "shove": ("fx", "fy"), "payload": ("mult",), "ice": ("fric",), "imu_bias": ("roll", "pitch"), "new_firmware": ("version",)}[family]
    for i, e in enumerate(events):
        t.ev_t[i] = int(e["t"] * squeeze)
        for j, k in enumerate(keys):
            t.ev[i][j] = e[k]
    return t


def load(path):
    """A search's result as a row of numbers, matched by name, so that files outlive changes of the table."""
    d = json.load(open(path))
    p = P0.copy()
    for n, v in zip(d["names"], d["p"]):
        p[NAMES.index(n)] = v
    return p


def run(params, trials, mode=0, threads=os.cpu_count(), trace=False, seconds=40, maxfalls=0, delays=None):
    """Every row of params on every (family, seed): array [params, trials, 14], and the traces if asked."""
    params = np.ascontiguousarray(np.atleast_2d(params), float)
    k, n = len(params), len(trials)
    ts = (Trial * n)(*[trial(*t, seconds / 40, d) for t, d in zip(trials, delays if isinstance(delays, list) else [delays] * n)])
    ti, pi = np.tile(np.arange(n, dtype=np.int32), k), np.repeat(np.arange(k, dtype=np.int32), n)
    out, tr = np.zeros((k * n, 14)), np.zeros((k * n, 400, 12)) if trace else None
    ptr = lambda a: None if a is None else a.ctypes.data_as(ctypes.c_void_p)
    LIB.fast_run(model(mode), mode, int(seconds * 500), maxfalls, k * n, ts, ptr(ti), ptr(params), ptr(pi), ptr(out), ptr(tr), threads)
    out = out.reshape(k, n, 14)
    return (out, tr.reshape(k, n, 400, 12)) if trace else out


def table(r, trials):
    """Mean score per family, overall, falls per trial."""
    fam = np.array([t[0] for t in trials])
    cells = " ".join(f"{f[:7]} {r[fam == f, SCORE].mean():.3f}/{r[fam == f, FALLS].mean():.2f}" for f in FAMILIES if (fam == f).any())
    return f"{r[:, SCORE].mean():.4f} falls {r[:, FALLS].mean():.2f} go {r[:, PROGRESS].mean():.1f} slide {r[:, SLIDE].mean():.3f} effort {r[:, EFFORT].mean():.3f} steps/s {r[:, STEPS].mean():.2f} skated {r[:, SKATED].mean():.1f} | {cells}"


def standard(n):
    return [(f, 1000 * i + s) for i, f in enumerate(FAMILIES, 1) for s in range(n)]
