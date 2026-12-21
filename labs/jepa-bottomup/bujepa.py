import ctypes as C
import hashlib
import os
import subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SRC = HERE / "bujepa.c"
FP = C.POINTER(C.c_float)


class Metrics(C.Structure):
    _fields_ = [(n, C.c_float) for n in (
        "pred_mse", "persist_mse", "shuffled_mse", "disagree", "competence", "action_gain", "surprise", "lp",
        "ema_pred", "ema_persist", "ema_shuffled", "sigreg")] + [("n_learned", C.c_double), ("n_rejected", C.c_double)]

    def asdict(self):
        return {k: float(getattr(self, k)) for k, _ in self._fields_}


def _lib():
    tag = hashlib.sha256(SRC.read_bytes()).hexdigest()[:12]
    so = HERE / "build" / f"libbujepa-{tag}.so"
    if not so.exists():
        so.parent.mkdir(exist_ok=True)
        tmp = so.with_suffix(f".{os.getpid()}.tmp")
        subprocess.check_call(["gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC", str(SRC), "-lm", "-o", str(tmp)])
        os.replace(tmp, so)
    lib = C.CDLL(str(so))
    P = C.c_void_p
    sig = {
        "bj_create": (P, [C.c_int] * 8 + [C.c_uint64]),
        "bj_destroy": (None, [P]),
        "bj_encode": (None, [P, FP, FP]),
        "bj_ensemble": (None, [P, FP, FP, FP, FP]),
        "bj_learn": (Metrics, [P, FP, FP, FP, C.c_float, C.c_float, C.c_int]),
        "bj_push_elite": (None, [P, FP, FP, FP, C.c_float, C.c_float]),
        "bj_push_replay": (None, [P, FP, FP, FP, C.c_float, C.c_float]),
        "bj_clear_elite": (None, [P]),
        "bj_train_world": (C.c_float, [P, C.c_int, C.c_float, C.c_float, C.c_int, FP]),
        "bj_fit_value": (C.c_float, [P, C.c_int, C.c_float, C.c_float, C.c_int, FP]),
        "bj_value": (C.c_float, [P, FP]),
        "bj_reward_hat": (C.c_float, [P, FP]),
        "bj_act": (None, [P, FP, FP]),
        "bj_actor_size": (C.c_int, [P]),
        "bj_get_actor": (None, [P, FP]),
        "bj_set_actor": (None, [P, FP]),
        "bj_world_size": (C.c_int, [P]),
        "bj_get_world": (None, [P, FP]),
        "bj_set_world": (None, [P, FP]),
        "bj_counts": (C.c_int, [P, C.POINTER(C.c_int)]),
        "bj_train_actor": (C.c_float, [P, C.c_int, C.c_float, C.c_float, C.c_float, C.c_float, C.c_float, C.c_float, FP]),
        "bj_plan": (C.c_float, [P, FP, FP, FP, C.c_int, C.c_int, C.c_int, C.c_float, C.c_float, C.c_float, FP,
                                C.c_float, C.c_float, FP]),
    }
    for name, (res, args) in sig.items():
        f = getattr(lib, name)
        f.restype, f.argtypes = res, args
    return lib


LIB = _lib()


def _p(x):
    return x.ctypes.data_as(FP)


def f32(x):
    return np.ascontiguousarray(x, dtype=np.float32)


class Learner:
    def __init__(self, s_dim, a_dim, z_dim=16, hid=64, k=3, feats=64, cap=60000, ecap=12000, seed=1):
        self.S, self.A, self.D = s_dim, a_dim, z_dim
        self.h = LIB.bj_create(s_dim, a_dim, z_dim, hid, k, feats, cap, ecap, seed)
        if not self.h:
            raise RuntimeError("bj_create failed")
        self._z = np.zeros(z_dim, np.float32)
        self._a = np.zeros(a_dim, np.float32)
        self._info = np.zeros(4, np.float32)
        self._sig = np.zeros(1, np.float32)

    def __del__(self):
        if getattr(self, "h", None):
            LIB.bj_destroy(self.h)
            self.h = None

    def encode(self, s):
        LIB.bj_encode(self.h, _p(f32(s)), _p(self._z))
        return self._z.copy()

    def ensemble(self, s, a):
        mu, var = np.zeros(self.D, np.float32), np.zeros(self.D, np.float32)
        LIB.bj_ensemble(self.h, _p(f32(s)), _p(f32(a)), _p(mu), _p(var))
        return mu, var

    def learn(self, s, a, s2, r, done, valid=True):
        return LIB.bj_learn(self.h, _p(f32(s)), _p(f32(a)), _p(f32(s2)), float(r), float(done), int(valid)).asdict()

    def push_elite(self, s, a, s2, r, done):
        LIB.bj_push_elite(self.h, _p(f32(s)), _p(f32(a)), _p(f32(s2)), float(r), float(done))

    def push_replay(self, s, a, s2, r, done):
        LIB.bj_push_replay(self.h, _p(f32(s)), _p(f32(a)), _p(f32(s2)), float(r), float(done))

    def clear_elite(self):
        LIB.bj_clear_elite(self.h)

    def train_world(self, batch=64, lr=1e-3, lam=0.5, dirs=16):
        loss = LIB.bj_train_world(self.h, batch, lr, lam, dirs, _p(self._sig))
        return float(loss), float(self._sig[0])

    def fit_value(self, n=1024, gamma=0.98, ridge=1e-3, iters=8):
        rfit = np.zeros(1, np.float32)
        v = LIB.bj_fit_value(self.h, n, gamma, ridge, iters, _p(rfit))
        return float(v), float(rfit[0])

    def value(self, s):
        return float(LIB.bj_value(self.h, _p(f32(s))))

    def reward_hat(self, s):
        return float(LIB.bj_reward_hat(self.h, _p(f32(s))))

    def act(self, s):
        LIB.bj_act(self.h, _p(f32(s)), _p(self._a))
        return self._a.copy()

    def train_actor(self, batch=64, lr=1e-3, gamma=0.98, beta=1.0, qw=1.0, bcw=1.0, elite_frac=0.0):
        q = np.zeros(1, np.float32)
        loss = LIB.bj_train_actor(self.h, batch, lr, gamma, beta, qw, bcw, elite_frac, _p(q))
        return float(loss), float(q[0])

    def plan(self, s, prior, horizon=4, n=48, iters=3, gamma=0.98, beta=1.0, eta=0.0, goal=None, goal_w=0.0, sigma=0.35):
        out = np.zeros(self.A, np.float32)
        g = _p(f32(goal)) if goal is not None else None
        score = LIB.bj_plan(self.h, _p(f32(s)), _p(f32(prior)), _p(out), horizon, n, iters, gamma, beta, eta, g,
                            goal_w, sigma, _p(self._info))
        return out, {"score": float(score), "ret_mu": float(self._info[0]), "ret_sd": float(self._info[1]),
                     "disagree": float(self._info[2])}

    def get_actor(self):
        out = np.zeros(LIB.bj_actor_size(self.h), np.float32)
        LIB.bj_get_actor(self.h, _p(out))
        return out

    def set_actor(self, w):
        w = f32(w)
        assert w.size == LIB.bj_actor_size(self.h)
        LIB.bj_set_actor(self.h, _p(w))

    def get_world(self):
        out = np.zeros(LIB.bj_world_size(self.h), np.float32)
        LIB.bj_get_world(self.h, _p(out))
        return out

    def counts(self):
        c = (C.c_int * 2)()
        LIB.bj_counts(self.h, c)
        return int(c[0]), int(c[1])
