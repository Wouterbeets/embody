"""The G1 walking simulator used on both sides of the wall: the learner's own, and (with other numbers) the hidden reality.

    sim.py speed      walking trials per minute
"""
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
LOOP = HERE.parents[1] / "loop"
KIT, START = LOOP / "kit" / "g1floor", LOOP / "rounds" / "Q06-g1-tune-the-net" / "candidate"
sys.path[:0] = [str(KIT)]
import world as kit  # noqa: E402

NB, NLOG, NRES, DT = 29, 103, 67, .002
QUIET, SEG, GOALS = 500, 1500, 2                # stand for 1 s, then two commands of 3 s
TICKS = QUIET + SEG * GOALS
RATED = [32., 20., 32., 20., 30., 30.] * 2 + [32., 30., 30.] + [37., 37., 37., 37., 37., 22., 22.] * 2
Dbl, PD, PF = C.c_double, C.POINTER(C.c_double), C.POINTER(C.c_float)
WORKERS = os.cpu_count() or 1


class Robot(C.Structure):
    _fields_ = [("qa", C.c_int * NB), ("va", C.c_int * NB), ("aa", C.c_int * NB), ("torso", C.c_int), ("foot", C.c_int * 2),
                ("lo", Dbl * NB), ("hi", Dbl * NB), ("tmax", Dbl * NB), ("rated", Dbl * NB)] + [
                    (k, PD) for k in ("mass", "inertia", "ipos", "friction", "solref", "damping", "frictionloss")]


class CNet(C.Structure):
    _fields_ = [("w", PF), ("dims", C.c_int * 5), ("pad", C.c_int), ("q0", Dbl * NB), ("scale", Dbl * NB), ("kp", Dbl * NB), ("kd", Dbl * NB)]


class World(C.Structure):
    """Defaults are the simulator as it came. The learner may only ever set KNOBS."""
    KNOBS = ("strength", "delay", "payload", "pay_x", "pay_y", "grip", "stick", "damping")
    QUIRKS = ("lag", "heat", "soft", "backlash", "droop", "slope_x", "slope_y", "late_senses", "encoder")
    _fields_ = [("strength", Dbl * NB)] + [(k, Dbl) for k in KNOBS[1:] + QUIRKS[:-1]] + [("encoder", Dbl * NB)]

    def __init__(self, **kw):
        super().__init__()
        self.strength[:], self.grip = [1.] * NB, 1.
        for k, v in kw.items():
            if k in ("strength", "encoder"):
                getattr(self, k)[:] = [float(x) for x in v]
            else:
                setattr(self, k, float(v))


class CTrial(C.Structure):
    _fields_ = [("ticks", C.c_int), ("quiet", C.c_int), ("seg", C.c_int), ("ngoals", C.c_int), ("push_at", C.c_int), ("seed", C.c_int),
                ("goals", (Dbl * 3) * 4), ("push", Dbl * 2), ("q", Dbl * NB), ("noise", Dbl)]


class Result(C.Structure):
    _fields_ = [("score", Dbl), ("sensed_score", Dbl), ("effort", Dbl), ("t", C.c_int), ("fell", C.c_int)]


def load_model():
    """The kit's G1 with its fingers fixed in place: 14 joints fewer, same mass."""
    spec = mujoco.MjSpec.from_file(str(kit.model_path()))
    for a in list(spec.actuators):
        if "hand" in a.name:
            spec.delete(a)
    for j in list(spec.joints):
        if "hand" in j.name:
            spec.delete(j)
    for k in list(spec.keys):
        spec.delete(k)
    m = spec.compile()
    m.opt.timestep = DT
    for i in range(m.nu):
        m.actuator_gainprm[i] = 0
        m.actuator_gainprm[i, 0] = 1
        m.actuator_biasprm[i] = 0
        m.actuator_ctrlrange[i] = m.actuator_forcerange[i]
    for i in range(m.ngeom):
        if "hand" in m.body(m.geom_bodyid[i]).name:
            m.geom_contype[i] = m.geom_conaffinity[i] = 0
    return m


BASE = load_model()


def _pd(a):
    return a.ctypes.data_as(PD)


def _robot():
    m, r = BASE, Robot()
    names = [m.joint(i).name for i in range(1, m.njnt)]
    act = [m.actuator(i).name for i in range(m.nu)]
    assert len(names) == NB
    r.qa[:] = [int(m.joint(n).qposadr[0]) for n in names]
    r.va[:] = [int(m.joint(n).dofadr[0]) for n in names]
    r.aa[:] = [act.index(n) for n in names]
    r.torso, r.foot[:] = m.body("torso_link").id, [m.body(f"{s}_ankle_roll_link").id for s in ("left", "right")]
    lo, hi = m.jnt_range[1:].T
    r.lo[:], r.hi[:], r.rated[:] = lo, hi, RATED
    r.tmax[:] = [m.actuator_forcerange[a, 1] for a in r.aa]
    r._keep = [np.array(x, float).ravel() for x in (m.body_mass, m.body_inertia, m.body_ipos, m.geom_friction, m.geom_solref, m.dof_damping,
                                                    m.dof_frictionloss)]
    r.mass, r.inertia, r.ipos, r.friction, r.solref, r.damping, r.frictionloss = map(_pd, r._keep)
    return r, names


ROBOT, JOINTS = _robot()


def _build():
    root = Path(mujoco.__file__).parent
    so = Path(tempfile.gettempdir()) / f"hidden-{os.getuid()}-{os.getpid()}.so"
    subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-fno-finite-math-only", "-shared", "-fPIC", f"-I{root / 'include'}",
                    "-o", str(so), str(HERE / "sim.c"), str(KIT / "champion" / "loco_net.c"), f"-L{root}", f"-l:libmujoco.so.{mujoco.__version__}",
                    f"-Wl,-rpath,{root}", "-lm"], check=True)
    lib = C.CDLL(str(so))
    so.unlink()
    lib.trial.argtypes = [C.c_void_p] * 10
    lib.replay.argtypes = [C.c_void_p] * 7 + [C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_void_p, C.c_void_p]
    lib.trial.restype = lib.replay.restype = None
    return lib


LIB = _build()


class Net:
    def __init__(self, folder=START, name="loco_policy"):
        self.meta = json.loads((Path(folder) / f"{name}.json").read_text())
        self.w = np.fromfile(Path(folder) / f"{name}.bin", np.float32)
        d = self.meta["dims"]
        self.last = 2 * d[0] + sum((a + 1) * b for a, b in zip(d[:-2], d[1:-1]))    # where the last layer starts
        self.width = d[-2]

    def changed(self, bias, scale, kp, kd):
        """A copy with per-joint output offsets, and factors on output scale, kp and kd."""
        n = object.__new__(Net)
        n.meta, n.w, n.last, n.width = dict(self.meta), self.w.copy(), self.last, self.width
        W = n.w[n.last:n.last + NB * n.width].reshape(NB, n.width)
        b = n.w[n.last + NB * n.width:]
        W *= np.asarray(scale, np.float32)[:, None]
        b[:] = b * scale + bias
        n.meta["kp"] = [float(a * f) for a, f in zip(self.meta["kp"], kp)]
        n.meta["kd"] = [float(a * f) for a, f in zip(self.meta["kd"], kd)]
        return n

    def struct(self):
        s, m = CNet(), self.meta
        s.w, s.dims[:] = self.w.ctypes.data_as(PF), m["dims"]
        for k in ("q0", "scale", "kp", "kd"):
            getattr(s, k)[:] = m[k][:NB]
        s._keep = self.w
        return s


def sensed_score(log):
    """The score as the robot itself can tell: from its own sensors, zero after a fall. Same formula as track() in sim.c."""
    l = log[QUIET:]
    w, x, y, z = l[:, :4].T
    yaw = np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    c, s = np.cos(yaw), np.sin(yaw)
    ex, ey, ew = c * l[:, 4] + s * l[:, 5] - l[:, 100], c * l[:, 5] - s * l[:, 4] - l[:, 101], .5 * (l[:, 9] - l[:, 102])
    return float(np.exp(-(ex ** 2 + ey ** 2 + ew ** 2) / .09).sum() / (TICKS - QUIET))


def make_trial(seed, push=0.):
    """What happens in one try: commands from the kit's generator, start pose, sensor noise; maybe a shove."""
    r = random.Random(f"try:{seed}")
    e = CTrial(ticks=TICKS, quiet=QUIET, seg=SEG, ngoals=GOALS, push_at=-1, seed=r.randrange(1 << 30), noise=1.)
    for i in range(GOALS):
        g = (0., 0., 0.)
        while not any(g):                       # standing still teaches little and is easy: always ask for movement
            g = kit.G1Floor._goal(r)
        e.goals[i][:] = g
    if r.random() < push:
        a, f = r.uniform(0, 2 * math.pi), r.uniform(100., 200.)
        e.push_at, e.push[:] = int(r.uniform(QUIET, TICKS - 700)), (f * math.cos(a), f * math.sin(a))
    return e


class Pool:
    def __init__(self, workers=WORKERS):
        self.ex = ThreadPoolExecutor(workers)
        self.free = [(m, mujoco.MjData(m), np.empty((TICKS + 1) * NB), mujoco.MjData(m)) for m in (copy.copy(BASE) for _ in range(workers))]

    def trial(self, net, world, e, log=False):
        """net: CNet. Returns Result, or (Result, log array)."""
        for i in range(NB):
            e.q[i] = net.q0[i]
        m, d, scratch, legs = slot = self.free.pop()
        try:
            r, out = Result(), np.empty((TICKS, NLOG)) if log else None
            LIB.trial(m._address, d._address, legs._address, C.addressof(ROBOT), C.addressof(world), C.addressof(net), C.addressof(e), scratch.ctypes.data,
                      out.ctypes.data if log else None, C.addressof(r))
            return (r, out[:r.t].copy()) if log else r
        finally:
            self.free.append(slot)

    def replay(self, world, kp, kd, log, starts, h, scale):
        m, d, _, _ = slot = self.free.pop()
        try:
            out = np.empty((len(starts), NRES))
            starts, kp, kd = np.asarray(starts, np.int32), np.asarray(kp, float), np.asarray(kd, float)
            LIB.replay(m._address, d._address, C.addressof(ROBOT), C.addressof(world), kp.ctypes.data, kd.ctypes.data, log.ctypes.data, len(log),
                       starts.ctypes.data, len(starts), h, scale.ctypes.data, out.ctypes.data)
            return out
        finally:
            self.free.append(slot)

    def map(self, fn, jobs):
        return list(self.ex.map(lambda j: fn(*j), jobs))


if __name__ == "__main__":
    pool, net = Pool(), Net().struct()
    t = time.time()
    rs = pool.map(pool.trial, [(net, World(), make_trial(s)) for s in range(200)])
    print(f"{60 * len(rs) / (time.time() - t):.0f} tries a minute on {WORKERS} cores; score {np.mean([r.score for r in rs]):.3f}, "
          f"sensed {np.mean([r.sensed_score for r in rs]):.3f}, falls {sum(r.fell for r in rs)}")
