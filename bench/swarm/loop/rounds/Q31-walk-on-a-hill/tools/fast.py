"""The fast loop from Python: builds fast.c once, prepares trials exactly as the kit does, runs them on all cores."""
import ctypes
import hashlib
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
LOOP = HERE.parents[2]
sys.path[:0] = [str(LOOP.parents[1] / "robo"), str(LOOP / "kit")]
from model import HUMANOID_XML  # noqa: E402

spec = importlib.util.spec_from_file_location("rough", LOOP / "kit/robo12rough/play.py")
rough = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rough)
FAMILIES = rough.FAMILIES
TICKS = 20000
KINDS = dict(knee_derate=0, shove=1, payload=2, ice=3, imu_bias=4, firmware=5, side_load=6, dry_joint=7)
KEYS = dict(knee_derate=("leg", "gain"), shove=("fx", "fy"), payload=("mult",), ice=("fric",), imu_bias=("roll", "pitch"), firmware=("version",), dry_joint=("joint", "nm"))
# delays: None for the drawn ones, one pair for all trials, or a list with a pair per trial
SCORE, PROGRESS, UPTIME, FALLS, REACHED, EFFORT, SLIDE, SKATED, STEPS, SLOWEST, FALL_T = range(11)      # columns of a result


class Trial(ctypes.Structure):
    _fields_ = [("seed", ctypes.c_int64), ("family", ctypes.c_int), ("nev", ctypes.c_int), ("ev_t", ctypes.c_int * 6), ("ev_kind", ctypes.c_int * 6), ("motor", ctypes.c_double),
                ("ev", ctypes.c_double * 8 * 6), ("route", ctypes.c_double * 2 * 401), ("model", ctypes.c_void_p), ("z", ctypes.c_void_p), ("nx", ctypes.c_int), ("ny", ctypes.c_int),
                ("low", ctypes.c_double * 2), ("age", ctypes.c_int8 * TICKS)]


LOOK = ["-DLOOK", "-include", "stdio.h"] if os.environ.get("LOOK") else []
FLAGS = "-O3 -march=native -ffp-contract=off -fno-math-errno -fcx-limited-range".split()      # the body is built with the same ones


def build():
    mj = Path(importlib.util.find_spec("mujoco").origin).parent
    lib = next(p for p in mj.glob("libmujoco.so.*"))
    key = hashlib.sha256(b"".join((HERE / f).read_bytes() for f in ("fast.c", "think.h", "foresee.h", "hear.h", "wbc.h")) + bytes(LOOK != [])).hexdigest()[:12]
    out = Path(tempfile.gettempdir()) / f"q22-fast-{key}.so"
    if not out.exists():
        tmp = out.with_suffix(f".{os.getpid()}")
        subprocess.run(["gcc", *FLAGS, *LOOK, "-shared", "-fPIC", "-o", tmp, HERE / "fast.c", f"-I{mj}/include",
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


def route(seed):
    rng, x, y, h, out = random.Random(seed * 7919 + 3), 0., 0., 0., [(0., 0.)]
    for _ in range(400):
        h = max(-.8, min(.8, h + rng.uniform(-.5, .5)))
        d = rng.uniform(3., 6.)
        x, y = round(x + d * math.cos(h), 2), round(y + d * math.sin(h), 2)
        out.append((x, y))
    return out


@lru_cache(130)          # 17 MB each
def floor(seed, relief=None):
    """The floor of a seed and the robot's model on it, built by the kit's own code."""
    g = rough.ground.Ground(seed, route(seed), *(relief or ()))
    m = mujoco.MjModel.from_xml_string(g.xml(HUMANOID_XML))
    g.fill(m)
    g.z = np.ascontiguousarray(g.z)
    return g, m


def ages(seed, sense, jitter, stutter, ticks):
    """How old each reading is, tick by tick. stutter: (first tick, length) or None"""
    clock, age, extra, held, out = random.Random(f"jitter:{seed}").random, 0, 0, 0, []
    for k in range(ticks):
        if jitter and clock() < 1 / jitter:
            extra = 1 - extra
        if stutter and k > stutter[0] and not held and clock() < 2 / 500:
            held = stutter[1]
        if held:
            held, age = held - 1, age + 1
        else:
            age = min(age + 1, sense + extra)
        out.append(age)
    return out


@lru_cache(130)
def trial(family, seed, squeeze=1., delays=None, relief=None, events=None):
    """A trial as the kit draws it; squeeze < 1 brings the faults forward for shorter search trials.
    delays: (time constant of the motors in ms, age of the senses in ticks) instead of the drawn ones, without jitter if a third number is 0.
    relief: strengths of the ground, or False for the level plane. events: () for no trouble at all."""
    if seed >= rough.EXAM:
        raise ValueError("not a practice seed")
    t = Trial(seed=seed, family=FAMILIES.index(family))
    drawn = delays or rough.draw(family, seed)
    t.motor = drawn[0]
    for i, p in enumerate(route(seed)):
        t.route[i][0], t.route[i][1] = p
    if relief is not False:
        g, m = floor(seed, relief)
        t.keep = g, m          # the numbers below point into these two
        t.model, t.z, t.nx, t.ny, t.low[0], t.low[1] = m._address, g.z.ctypes.data, *g.n, *g.low
    stutter, n = None, 0
    for e in rough.troubles(family, seed) if events is None else events:
        at = int(e["t"] * squeeze)
        if e["kind"] == "stutter":
            stutter = at, e["ticks"]
            continue
        t.ev_t[n], t.ev_kind[n] = at, KINDS[e["kind"]]
        t.ev[n][:] = (bag(e) if e["kind"] == "side_load" else [e[k] for k in KEYS[e["kind"]]]) + [0.] * (1 if e["kind"] == "side_load" else 8 - len(KEYS[e["kind"]]))
        n += 1
    t.nev = n
    t.age[:] = ages(seed, drawn[1], drawn[2] if len(drawn) > 2 else rough.JITTER, stutter, TICKS)
    return t


def bag(e):
    """Mass, centre and inertia of a trunk with a bag on one side, as the kit works them out."""
    m = LEVEL
    b, kg = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "torso"), e["kg"]
    base, box, frame = float(m.body_mass[b]), m.body_ipos[b], np.zeros(9)
    mujoco.mju_quat2Mat(frame, m.body_iquat[b])
    across = 1 - frame.reshape(3, 3)[1] ** 2
    return [base + kg, *((base * box + kg * np.array([0., e["y"], box[2]])) / (base + kg)), *(m.body_inertia[b] + base * kg / (base + kg) * (e["y"] - box[1]) ** 2 * across)]


LEVEL = mujoco.MjModel.from_xml_string(HUMANOID_XML)


def load(path):
    """A search's result as a row of numbers, matched by name, so that files outlive changes of the table."""
    d = json.load(open(path))
    p = P0.copy()
    for n, v in zip(d["names"], d["p"]):
        p[NAMES.index(n)] = v
    return p


def run(params, trials, mode=0, threads=os.cpu_count(), trace=False, seconds=40, maxfalls=0, delays=None, relief=None, events=None):
    """Every row of params on every (family, seed): array [params, trials, 14], and the traces if asked."""
    params = np.ascontiguousarray(np.atleast_2d(params), float)
    k, n = len(params), len(trials)
    each = [trial(*t, seconds / 40, d, relief, events) for t, d in zip(trials, delays if isinstance(delays, list) else [delays] * n)]          # keeps the floors alive while they are walked on
    ts = (Trial * n)(*each)
    ti, pi = np.tile(np.arange(n, dtype=np.int32), k), np.repeat(np.arange(k, dtype=np.int32), n)
    out, tr = np.zeros((k * n, 14)), np.zeros((k * n, 400, 12)) if trace else None
    ptr = lambda a: None if a is None else a.ctypes.data_as(ctypes.c_void_p)
    LIB.fast_run(model(mode), mode, int(seconds * 500), maxfalls, k * n, ts, ptr(ti), ptr(params), ptr(pi), ptr(out), ptr(tr), threads)
    out = out.reshape(k, n, 14)
    return (out, tr.reshape(k, n, 400, 12)) if trace else out


def table(r, trials, hills=True):
    """Mean score per family, overall, falls per trial."""
    fam = np.array([t[0] for t in trials])
    cells = " ".join(f"{f[:7]} {r[fam == f, SCORE].mean():.3f}/{r[fam == f, FALLS].mean():.2f}" for f in FAMILIES if (fam == f).any())
    if hills:
        s = np.array([floor(t[1])[0].slope for t in trials])
        cells += " | slope " + " ".join(f"{n} {r[k, SCORE].mean():.3f}/{r[k, FALLS].mean():.2f}" for n, k in (("<1", s < 1), ("1-4", (s >= 1) & (s <= 4)), (">4", s > 4)) if k.any())
        s = np.array([floor(t[1])[0].edge != 0 and floor(t[1])[0].edge_x < 40 for t in trials])
        cells += f" | edge {r[s, SCORE].mean():.3f} none {r[~s, SCORE].mean():.3f}" if s.any() else ""
    return f"{r[:, SCORE].mean():.4f} falls {r[:, FALLS].mean():.2f} go {r[:, PROGRESS].mean():.1f} slide {r[:, SLIDE].mean():.3f} effort {r[:, EFFORT].mean():.3f} steps/s {r[:, STEPS].mean():.2f} skated {r[:, SKATED].mean():.1f} | {cells}"


def standard(n):
    return [(f, 1000 * i + s) for i, f in enumerate(FAMILIES, 1) for s in range(n)]
