"""The second G1 floor on every core at once, all seven families: scenarios from the kit's own world, played by late.c with the Q24 controller.

    late.py check BODY [JSON [EACH]]       the same trials here and in the kit
"""
from __future__ import annotations

import copy
import ctypes as C
import importlib.util
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("g1floor2", HERE.parents[2] / "kit/g1floor2/world.py")
floor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(floor)
v1 = floor.v1
N, NB, MAXGOALS, NOISE, DT = 43, 29, 10, 48, floor.DT
FAMILIES, WORKERS = floor.FAMILIES, os.cpu_count() or 1
Dbl, PD, PF = C.c_double, C.POINTER(C.c_double), C.POINTER(C.c_float)
P = dict(up_z=.5, up_c=.83, feet=200., again_z=.62, again_c=.9, lost_z=.42, lost_c=.5, fade=1., k_waist=14., tau_max=60., inertia=.14, k_ankle=30., ankle_max=14., k_roll=20.,
         roll_max=8., kv=.5, slips=.15, cap=.88, cap_by=.6, cap_min=.55, hurry=.3, hurry_s=.6, wait=.08, ahead=0., relax_at=99., relax_s=.7, relax_kp=.1)
SWAP = list(range(6, 12)) + list(range(6)) + [12, 13, 14] + list(range(22, 29)) + list(range(15, 22))
SIGN = [1, -1, -1, 1, 1, -1] * 2 + [-1, -1, 1] + [1, -1, -1, 1, -1, 1, -1] * 2


class Robot(C.Structure):
    _fields_ = [("qa", C.c_int * N), ("va", C.c_int * N), ("aa", C.c_int * N), ("swap", C.c_int * NB), ("torso", C.c_int), ("foot", C.c_int * 2),
                ("lo", Dbl * N), ("hi", Dbl * N), ("jlo", Dbl * NB), ("jhi", Dbl * NB), ("tmax", Dbl * N), ("sign", Dbl * NB),
                ("base_mass", PD), ("base_inertia", PD), ("base_friction", PD)]


class CNet(C.Structure):
    _fields_ = [("w", PF), ("dims", C.c_int * 5), ("pad", C.c_int), ("q0", Dbl * NB), ("scale", Dbl * NB), ("kp", Dbl * N), ("kd", Dbl * N)]


class Params(C.Structure):
    _fields_ = [(k, Dbl) for k in P]


class CEpisode(C.Structure):
    _fields_ = [("ticks", C.c_int), ("ngoals", C.c_int), ("push_at", C.c_int), ("late", C.c_int), ("spots", C.c_int), ("arms_at", C.c_int), ("full", C.c_int), ("from_", C.c_int), ("save_at", C.c_int), ("goal_at", C.c_int * MAXGOALS), ("goals", (Dbl * 3) * MAXGOALS),
                ("push", Dbl * 2), ("strength", Dbl * N), ("payload", Dbl), ("friction", Dbl), ("keep", Dbl), ("tilt_bias", Dbl * 2), ("size", Dbl * NOISE),
                ("qpos", PD), ("qvel", PD), ("warm", PD), ("noise", PD)]


class CResult(C.Structure):
    _fields_ = [("score", Dbl), ("effort", Dbl), ("sway", Dbl)] + [(k, C.c_int) for k in ("falls", "stood_at", "up_ticks", "switches", "at_6", "at_end", "falls_early")]


def _build():
    root = Path(mujoco.__file__).parent
    so = Path(tempfile.gettempdir()) / f"late-{os.getuid()}-{os.getpid()}.so"
    subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", f"-I{root / 'include'}", "-o", str(so), str(HERE / "late.c"),
                    str(HERE.parents[2] / "kit/g1floor/champion/loco_net.c"), f"-L{root}", f"-l:libmujoco.so.{mujoco.__version__}", f"-Wl,-rpath,{root}", "-lm"], check=True)
    lib = C.CDLL(str(so))
    so.unlink()
    lib.episode.argtypes, lib.episode.restype = [C.c_void_p] * 10, None
    return lib


LIB = _build()
BASE = v1.load_model()
v1.load_model = lambda: copy.copy(BASE)         # the kit parses XML for every episode; a copy is the same model


def _pd(a):
    return a.ctypes.data_as(PD)


def _robot():
    w = floor.G1Floor2(0, "plain")
    r, J = Robot(torso=w.torso), w.spec()["joints"]
    r.foot[:] = w.feet
    for name, v in dict(qa=w.qa, va=w.va, aa=w.aa, swap=SWAP).items():
        getattr(r, name)[:] = [int(x) for x in v]
    for name, v in dict(lo=w.lo, hi=w.hi, tmax=w.tmax, sign=SIGN, jlo=[j["q_min"] for j in J[:NB]], jhi=[j["q_max"] for j in J[:NB]]).items():
        getattr(r, name)[:] = [float(x) for x in v]
    r._keep = [np.array(x, float) for x in (BASE.body_mass, BASE.body_inertia, BASE.geom_friction)]
    r.base_mass, r.base_inertia, r.base_friction = map(_pd, r._keep)
    return r


def _loaded():
    """The same robot with 1 kg in each hand, as the kit loads it."""
    m = copy.copy(BASE)
    for side in ("left", "right"):
        m.body_mass[m.body(f"{side}_wrist_yaw_link").id] += floor.HAND_KG
    mujoco.mj_setConst(m, mujoco.MjData(m))
    return m


ROBOT, LOADED = _robot(), _loaded()
SAVED = 32 * 1024               # bytes, more than late.c's Saved (17 KB)


class Net:
    """A network as arrays: Net(folder, "getup") or Net(folder, "walk")."""

    def __init__(self, folder, name):
        self.meta = json.loads((Path(folder) / f"{name}.json").read_text())
        self.w = np.fromfile(Path(folder) / f"{name}.bin", np.float32)

    def copy(self):
        n = object.__new__(Net)
        n.meta, n.w = copy.deepcopy(self.meta), self.w.copy()
        return n

    def layers(self):
        d, k, out = self.meta["dims"], 2 * self.meta["dims"][0], []
        for a, b in zip(d, d[1:]):
            out.append((self.w[k:k + a * b].reshape(b, a), self.w[k + a * b:k + a * b + b]))
            k += (a + 1) * b
        return out

    def struct(self):
        s, m = CNet(), self.meta
        s.w, s.dims[:] = self.w.ctypes.data_as(PF), m["dims"]
        for k in ("q0", "scale", "kp", "kd"):
            getattr(s, k)[:] = m[k]
        s._keep = self.w
        return s

    def save(self, folder, name):
        self.w.astype(np.float32).tofile(Path(folder) / f"{name}.bin")
        (Path(folder) / f"{name}.json").write_text(json.dumps(self.meta))


class Scenario:
    """What the kit would do for (family, seed). The noise is drawn again for every episode: it is large."""

    def __init__(self, family, seed):
        w = floor.G1Floor2(seed, family)
        r = random.Random(f"2:{family}:{seed}")         # the kit's draws up to its noise seed, in its order
        t = int(r.uniform(*floor.FIRST_S) / DT)
        while t < w.ticks:
            if family == "spot":
                for a, b in ((.1, .5), (-math.pi, math.pi), (-.5, .5)):
                    r.uniform(a, b)
            else:
                w._goal(r)
            t += int(r.uniform(*(floor.SPOT_S if family == "spot" else floor.LENGTH_S)) / DT)
        r.uniform(.3, 1.)
        self.family, self.seed, self.noise_seed = family, seed, r.getrandbits(64)
        e = self.fixed = dict(spots=family == "spot", arms_at=w.arms_at if family == "hands" else -1, full=w.ticks, push_at=w.push_at, late=w.late, payload=float(w.m.body_mass[w.torso] - BASE.body_mass[w.torso]),
                              friction=float(w.m.geom_friction[0, 0] / BASE.geom_friction[0, 0]), keep=w.keep)
        assert len(w.plan) <= MAXGOALS and w.late < 16
        self.plan, self.saved = [(t, g or to) for t, g, to in w.plan], None
        self.arrays = dict(push=list(w.push), strength=w.strength.tolist(), tilt_bias=w.tilt_bias.tolist(), size=w.noise_size.tolist())
        self.start = [np.array(x) for x in (w.d.qpos, w.d.qvel, w.d.qacc_warmstart)]
        self.late_ms = round(e["late"] * DT * 1000)

    def episode(self, seconds, part=False):
        """part: only `seconds` from 0.2 s before the first command, from the state that Pool.save left here."""
        start = self.plan[0][0] - 100
        ticks = int(round(seconds / DT)) + (start if part else 0)
        e = CEpisode(ticks=min(ticks, self.fixed["full"]), from_=start if part else 0, ngoals=len(self.plan), **self.fixed)
        for i, (t, g) in enumerate(self.plan):
            e.goal_at[i], e.goals[i][:] = t, g
        for k, v in self.arrays.items():
            getattr(e, k)[:] = v
        rng = np.random.default_rng(self.noise_seed)
        rng.uniform(-1, 1, 2)                           # the tilt bias
        e._keep = noise = rng.standard_normal((e.ticks + 1, NOISE))
        e.qpos, e.qvel, e.warm, e.noise = map(_pd, (*self.start, noise))
        return e


class Pool:
    def __init__(self, workers=WORKERS):
        self.ex = ThreadPoolExecutor(workers)
        self.free = [(m, copy.copy(LOADED), mujoco.MjData(m)) for m in (copy.copy(BASE) for _ in range(workers))]

    def save(self, up, walk, params, scenario):
        """Play until 0.2 s before the first command and keep that state in the scenario."""
        scenario.saved = C.create_string_buffer(SAVED)
        self.one(up, walk, params, scenario, floor.EPISODE_S, save=True)

    def one(self, up, walk, params, scenario, seconds, part=False, save=False):
        """up, walk: Net.struct(). params: changes to P. Returns the result with the get-up's own numbers."""
        ep, r, p = scenario.episode(seconds, part), CResult(), Params(**{**P, **params})
        saved = scenario.saved if part or save else C.create_string_buffer(8)
        if save:
            ep.save_at = scenario.plan[0][0] - 100
        m, loaded, d = slot = self.free.pop()
        try:
            LIB.episode(m._address, loaded._address, d._address, C.addressof(ROBOT), C.addressof(up), C.addressof(walk), C.addressof(p), C.addressof(ep), C.addressof(r), C.addressof(saved))
        finally:
            self.free.append(slot)
        r.down_s = seconds - r.up_ticks * DT
        r.failed = not r.at_6 or not r.at_end or r.falls_early > 0
        return r

    def map(self, jobs):
        return list(self.ex.map(lambda j: self.one(*j), jobs))


def scenarios(todo):
    """Built in worker processes: settling is Python and would hold the interpreter lock."""
    with get_context("fork").Pool(WORKERS) as p:
        return p.starmap(Scenario, todo, chunksize=4)


def check(body, params="{}", each=3):
    pool, todo = Pool(), [(f, s) for f in FAMILIES for s in range(11, 11 + int(each))]
    nets = [Net(Path(body) / "nets", n).struct() for n in ("getup", "walk")]
    with ThreadPoolExecutor(WORKERS) as ex:
        kit = list(ex.map(lambda t: json.loads(subprocess.run([sys.executable, floor.__file__, str(body), t[0], str(t[1])], capture_output=True, text=True, check=True).stdout), todo))
    start = time.time()
    here = pool.map([(*nets, json.loads(params), s, 22.) for s in scenarios(todo)])
    took = time.time() - start
    for (f, s), k, r in zip(todo, kit, here):
        g = k["guards"]
        print(f"{f:9s}{s:4d}  kit {k['score']:.5f} falls {g['falls']} effort {g['effort']:.5f} up {g['stand_s']:.3f} sway {g['sway']:.4f}"
              f"   here {r.score:.5f} falls {r.falls} effort {r.effort:.5f} up {r.stood_at * DT:.3f} sway {r.sway:.4f}")
    print(f"{60 * len(todo) / took:.0f} full episodes per minute")


if __name__ == "__main__":
    {"check": check}[sys.argv[1]](*sys.argv[2:])
