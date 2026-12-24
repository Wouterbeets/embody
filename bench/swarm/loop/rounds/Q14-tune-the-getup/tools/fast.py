"""g1-floor episodes on every core at once: the kit's own worlds, run by fastg1.c. Q06's loop, plus get-up episodes and handover rules.

    fast.py check          full 22 s episodes here against the kit, same seeds
    fast.py speed          episodes per minute, short and full

A scenario is built by the kit's G1Floor (so families and commands are the kit's), then played in C.
"""
from __future__ import annotations

import copy
import ctypes as C
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[2] / "kit" / "g1floor"
CHAMPION = KIT / "champion"
sys.path[:0] = [str(KIT), str(CHAMPION)]
import robot_core as rc  # noqa: E402
import world  # noqa: E402

N, NB, NOBS, MAXGOALS = 43, 29, 105, 8
FAMILIES, DT = world.FAMILIES, world.DT
WORKERS = os.cpu_count() or 1
Dbl, PD, PF = C.c_double, C.POINTER(C.c_double), C.POINTER(C.c_float)


class Robot(C.Structure):
    _fields_ = [("qa", C.c_int * N), ("va", C.c_int * N), ("aa", C.c_int * N), ("swap", C.c_int * N), ("torso", C.c_int),
                ("foot", C.c_int * 2), ("pad", C.c_int), ("lo", Dbl * N), ("hi", Dbl * N), ("tmax", Dbl * N), ("rated", Dbl * N),
                ("sign", Dbl * N), ("cos_min", Dbl), ("z_fall", Dbl), ("z_crouch", Dbl), ("limit_pad", Dbl),
                ("base_mass", PD), ("base_inertia", PD), ("base_friction", PD)]


class CNet(C.Structure):
    _fields_ = [("w", PF), ("dims", C.c_int * 5), ("pad", C.c_int), ("q0", Dbl * NB), ("scale", Dbl * NB), ("kp", Dbl * N), ("kd", Dbl * N)]


class Rules(C.Structure):
    """When walking takes over and how the get-up pushes; see fastg1.c. The default is the champion."""
    _fields_ = [("early", C.c_int), ("catch_ticks", C.c_int), ("push_at", C.c_int), ("stuck_max", C.c_int), ("wait", C.c_int), ("pad", C.c_int), ("up_z", Dbl), ("up_cos", Dbl),
                ("slip_on", Dbl), ("push", Dbl), ("push_max", Dbl), ("drop", Dbl)]


class CEpisode(C.Structure):
    _fields_ = [("ticks", C.c_int), ("floor_ticks", C.c_int), ("seg_ticks", C.c_int), ("ngoals", C.c_int), ("push_at", C.c_int),
                ("start_down", C.c_int), ("stop_at_handover", C.c_int), ("hold", C.c_int), ("goals", (Dbl * 3) * MAXGOALS),
                ("push", Dbl * 2), ("strength", Dbl * N), ("payload", Dbl), ("friction", Dbl), ("qpos", PD), ("qvel", PD), ("warm", PD)]


class CResult(C.Structure):
    _fields_ = [("score_sum", Dbl), ("effort_sum", Dbl), ("goal_score", Dbl * MAXGOALS), ("late_err", (Dbl * 3) * MAXGOALS),
                ("late_sq", (Dbl * 3) * MAXGOALS), ("t", C.c_int), ("falls", C.c_int),
                ("stood_at", C.c_int), ("up_ticks", C.c_int), ("down_at_end", C.c_int), ("down_ticks", C.c_int),
                ("handover", C.c_int), ("late_n", C.c_int * MAXGOALS), ("falls_floor", C.c_int),
                ("stand_end", C.c_int), ("early_n", C.c_int)]


def _build():
    root = Path(mujoco.__file__).parent
    so = Path(tempfile.gettempdir()) / f"fastg1-{os.getuid()}-{os.getpid()}.so"
    subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", f"-I{root / 'include'}", "-o", str(so),
                    str(HERE / "fastg1.c"), str(CHAMPION / "loco_net.c"), f"-L{root}", f"-l:libmujoco.so.{mujoco.__version__}",
                    f"-Wl,-rpath,{root}", "-lm"], check=True)
    lib = C.CDLL(str(so))
    so.unlink()
    lib.episode.argtypes = [C.c_void_p] * 8
    lib.episode.restype = None
    return lib


LIB = _build()
BASE = world.load_model()
world.load_model = lambda: copy.copy(BASE)      # the kit parses XML for every episode; a copy is the same model


def _pd(a):
    return a.ctypes.data_as(PD)


def _robot():
    w = world.G1Floor(0, "plain")
    r = Robot(torso=w.torso, cos_min=rc.UPRIGHT_COS, z_fall=rc.FALL_Z, z_crouch=rc.CROUCH_Z, limit_pad=rc.LIMIT_PAD)
    r.foot[:] = w.feet
    for name, v in dict(qa=w.qa, va=w.va, aa=w.aa, swap=rc._SWAP).items():
        getattr(r, name)[:] = [int(x) for x in v]
    for name, v in dict(lo=w.lo, hi=w.hi, tmax=w.tmax, rated=rc.RATED, sign=rc._SIGN).items():
        getattr(r, name)[:] = [float(x) for x in v]
    keep = [np.array(x, float) for x in (BASE.body_mass, BASE.body_inertia, BASE.geom_friction)]
    r.base_mass, r.base_inertia, r.base_friction = map(_pd, keep)
    r._keep = keep
    return r


ROBOT = _robot()


class Net:
    """A policy as arrays. `layers()` gives writable views into the flat weight vector."""

    def __init__(self, folder=CHAMPION, name="loco_policy"):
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
        s.w = self.w.ctypes.data_as(PF)
        s.dims[:] = m["dims"]
        for k in ("q0", "scale", "kp", "kd"):
            getattr(s, k)[:] = m[k]
        s._keep = self.w
        return s

    def save(self, folder, name="loco_policy"):
        self.w.astype(np.float32).tofile(Path(folder) / f"{name}.bin")
        (Path(folder) / f"{name}.json").write_text(json.dumps(self.meta))


UP = Net(os.environ.get("GETUP", CHAMPION), "getup_policy").struct()       # GETUP: folder of another get-up network
WALK_FOLDER = HERE.parents[1] / "Q06-g1-tune-the-net" / "candidate"
WALK = Net(WALK_FOLDER).struct()
CHAMPION_RULES = Rules(up_z=.5, up_cos=.75)
Q05_RULES = Rules(early=1, catch_ticks=500, push_at=300, up_z=.5, up_cos=.75, push=.5, push_max=.5)


class Scenario:
    """What the kit would do for (family, seed), with the settled start state."""

    def __init__(self, family, seed):
        w = world.G1Floor(seed, family)
        self.family, self.seed, self.goals = family, seed, w.goals
        self.strength, self.push_at, self.push = w.strength, w.push_at, w.push
        self.payload = float(w.m.body_mass[w.torso] - BASE.body_mass[w.torso])
        self.friction = float(w.m.geom_friction[0, 0] / BASE.geom_friction[0, 0])
        self.start = [np.array(x) for x in (w.d.qpos, w.d.qvel, w.d.qacc_warmstart)]
        self.start_down = 1

    def episode(self, ticks=11000, floor=3500, seg=1500):
        e = CEpisode(ticks=ticks, floor_ticks=floor, seg_ticks=seg, ngoals=len(self.goals), push_at=self.push_at,
                     start_down=self.start_down, payload=self.payload, friction=self.friction)
        for i, g in enumerate(self.goals):
            e.goals[i][:] = g
        e.push[:], e.strength[:] = self.push, self.strength
        e.qpos, e.qvel, e.warm = map(_pd, self.start)
        return e


class Pool:
    """One MuJoCo model and data per thread; ctypes lets go of the interpreter while C runs."""

    def __init__(self, workers=WORKERS):
        self.ex = ThreadPoolExecutor(workers)
        self.free = [(m, mujoco.MjData(m)) for m in (copy.copy(BASE) for _ in range(workers))]

    def one(self, net, ep, keep_state=False, up=UP, rules=CHAMPION_RULES):
        m, d = slot = self.free.pop()
        try:
            r = CResult()
            LIB.episode(m._address, d._address, C.addressof(ROBOT), C.addressof(up), C.addressof(net), C.addressof(rules), C.addressof(ep), C.addressof(r))
            return (r, [np.array(x) for x in (d.qpos, d.qvel, d.qacc_warmstart)]) if keep_state else r
        finally:
            self.free.append(slot)

    def map(self, jobs):
        return list(self.ex.map(lambda j: self.one(*j), jobs))


def full_result(r):
    """The kit's own score and guards."""
    return {"score": r.score_sum / (r.t - 3500), "falls": r.falls, "effort": r.effort_sum / r.t,
            "stand_s": (r.stood_at if r.stood_at >= 0 else r.t) * DT}


def scenarios(families, seeds):
    """Built in worker processes: settling is Python and would hold the interpreter lock."""
    from multiprocessing import get_context
    todo = [(f, s) for f in families for s in seeds]
    with get_context("fork").Pool(WORKERS) as p:
        return p.starmap(Scenario, todo, chunksize=4)


def short_bank(families, seeds, pool, seconds=7., quiet=1.):
    """Short episodes that begin the moment the get-up hands over: stand for `quiet` s, then two 3 s commands.

    The push comes at a random moment of the two commands. Commands are drawn by the kit's own generator.
    """
    bank, walk = scenarios(families, seeds), Net().struct()
    eps = [s.episode(ticks=5000) for s in bank]
    for e in eps:
        e.stop_at_handover = 1
    out = []
    for s, (r, state) in zip(bank, pool.ex.map(lambda e: pool.one(walk, e, True), eps)):
        if r.handover < 0:
            continue                                    # never stood up within 10 s: not a walking trial
        rng = random.Random(f"short:{s.family}:{s.seed}")
        s.start, s.start_down = state, 0
        s.goals = [world.G1Floor._goal(rng) for _ in range(math.ceil((seconds - quiet) / 3.))]
        if s.family == "push":
            s.push_at = int(rng.uniform(quiet, seconds - 1.) / DT)
        s.short = s.episode(int(seconds / DT), int(quiet / DT), 1500)
        out.append(s)
    return out


def getup(s, hold=750):
    """The first 7 s of the track: get up and stand. Ends early once walking has held the body for `hold` ticks."""
    e = s.episode(ticks=3500)
    e.hold = hold
    return e


def getup_cost(r, fall=1.):
    """Seconds: time not standing, `fall` per fall, 2 if not standing at the end, 5 x summed effort."""
    return (r.t - r.up_ticks) * DT + fall * r.falls + 2. * (not r.stand_end) + 5. * r.effort_sum * DT


def bank(families, seeds, cache=Path(tempfile.gettempdir()) / "q14-banks"):
    """Scenarios, kept on disk because settling them is the slow part."""
    import pickle
    cache.mkdir(exist_ok=True)
    f = cache / f"{'-'.join(families)}-{seeds[0]}-{len(seeds)}.pkl"
    if not f.exists():
        f.write_bytes(pickle.dumps(scenarios(families, seeds)))
    return pickle.loads(f.read_bytes())


def check(n=2):
    pool, walk = Pool(), Net().struct()
    trials = [(f, 1000 * i + s) for i, f in enumerate(FAMILIES, 1) for s in range(n)]
    with ThreadPoolExecutor(WORKERS) as ex:
        kit = list(ex.map(lambda t: json.loads(subprocess.run([sys.executable, str(KIT / "world.py"), str(CHAMPION), t[0], str(t[1])],
                                                              capture_output=True, text=True, check=True).stdout), trials))
    for (f, s), k in zip(trials, kit):
        r = full_result(pool.one(walk, Scenario(f, s).episode()))
        print(f"{f:9s}{s:6d}  kit {k['score']:.4f} falls {k['guards']['falls']} effort {k['guards']['effort']:.5f} up {k['guards']['stand_s']}"
              f"   here {r['score']:.4f} falls {r['falls']} effort {r['effort']:.5f} up {r['stand_s']:.3f}")


def speed():
    pool, walk = Pool(), Net().struct()
    t = time.time()
    bank = short_bank(FAMILIES, range(100000, 100020), pool)
    print(f"bank of {len(bank)} in {time.time() - t:.1f} s")
    for name, eps in (("short 7 s", [s.short for s in bank] * 2), ("full 22 s", [s.episode() for s in bank[::3]])):
        t = time.time()
        pool.map([(walk, e) for e in eps])
        print(f"{name}: {60 * len(eps) / (time.time() - t):.0f} episodes per minute on {WORKERS} cores")


if __name__ == "__main__":
    {"check": check, "speed": speed}[sys.argv[1]]()
