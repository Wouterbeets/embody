#!/usr/bin/env python3
"""Zero-dependency Python ctypes bridge for work/lejepa_world.h.

Auto-compiles liblejepa_world.so on first import with gcc -O3 -march=native -lm
so Python reflexes get full C99 LeJEPA (SIGReg) + LeWorldModel + tiny spinal actor
speed (~4 us actor, ~13 us surprise, ~0.9 ms world step) without numpy or torch.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = HERE / "lejepa_world.h"
SO_PATH = HERE / "liblejepa_world.so"


def _load_lib() -> ctypes.CDLL:
    if not SO_PATH.exists() or (HEADER.exists() and HEADER.stat().st_mtime > SO_PATH.stat().st_mtime):
        tmp = SO_PATH.with_suffix(f".so.tmp.{os.getpid()}")
        cmd = [
            "gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC",
            "-DLEWM_BUILD_SHARED", "-x", "c", str(HEADER), "-lm", "-o", str(tmp),
        ]
        subprocess.run(cmd, check=True)
        os.replace(tmp, SO_PATH)
    lib = ctypes.CDLL(str(SO_PATH))
    f_p = ctypes.POINTER(ctypes.c_float)

    lib.lewm_agent_create.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_float, ctypes.c_uint64,
    ]
    lib.lewm_agent_create.restype = ctypes.c_void_p
    lib.lewm_agent_destroy.argtypes = [ctypes.c_void_p]
    lib.lewm_agent_size.argtypes = [ctypes.c_void_p]
    lib.lewm_agent_size.restype = ctypes.c_int
    lib.lewm_agent_push.argtypes = [ctypes.c_void_p, f_p, f_p, f_p, ctypes.c_float]
    lib.lewm_agent_encode.argtypes = [ctypes.c_void_p, f_p, f_p]
    lib.lewm_agent_predict.argtypes = [ctypes.c_void_p, f_p, f_p, f_p]
    lib.lewm_agent_train_world.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int,
    ]
    lib.lewm_agent_train_world.restype = ctypes.c_float
    lib.lewm_agent_fit_value.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int]
    lib.lewm_agent_fit_value.restype = ctypes.c_int
    lib.lewm_agent_surprise.argtypes = [
        ctypes.c_void_p, f_p, f_p, f_p, ctypes.c_int, f_p,
    ]
    lib.lewm_agent_surprise.restype = ctypes.c_float
    lib.lewm_agent_plan_goal_cem.argtypes = [
        ctypes.c_void_p, f_p, f_p, f_p,
        ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_int, ctypes.c_int, f_p,
    ]
    lib.lewm_agent_plan_goal_cem.restype = ctypes.c_float
    lib.lewm_agent_plan_reward_cem.argtypes = [
        ctypes.c_void_p, f_p, f_p,
        ctypes.c_int, ctypes.c_float, ctypes.c_float,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, f_p,
    ]
    lib.lewm_agent_plan_reward_cem.restype = ctypes.c_float
    lib.lewm_agent_act.argtypes = [ctypes.c_void_p, f_p, ctypes.c_float, f_p]
    lib.lewm_agent_train_actor.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float,
    ]
    lib.lewm_agent_train_actor.restype = ctypes.c_float
    lib.lewm_agent_imitate_step.argtypes = [ctypes.c_void_p, f_p, f_p, ctypes.c_float]
    lib.lewm_agent_imitate_step.restype = ctypes.c_float
    lib.lewm_agent_save_actor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.lewm_agent_save_actor.restype = ctypes.c_int
    lib.lewm_agent_load_actor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.lewm_agent_load_actor.restype = ctypes.c_int
    lib.lewm_agent_save_world.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.lewm_agent_save_world.restype = ctypes.c_int
    lib.lewm_agent_load_world.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.lewm_agent_load_world.restype = ctypes.c_int
    lib.lewm_agent_last_pred_loss.argtypes = [ctypes.c_void_p]
    lib.lewm_agent_last_pred_loss.restype = ctypes.c_float
    lib.lewm_agent_last_sigreg_loss.argtypes = [ctypes.c_void_p]
    lib.lewm_agent_last_sigreg_loss.restype = ctypes.c_float
    lib.lewm_agent_value.argtypes = [ctypes.c_void_p, f_p]
    lib.lewm_agent_value.restype = ctypes.c_float
    lib.lewm_fit_linear_probe.argtypes = [
        f_p, f_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_float, f_p,
    ]
    lib.lewm_fit_linear_probe.restype = ctypes.c_int
    return lib


class LeWorldAgent:
    """Online LeJEPA (SIGReg) + LeWorldModel + Tiny L1-Cache Spinal Actor."""

    def __init__(
        self,
        s_dim: int,
        a_dim: int,
        hid: int = 48,
        z_dim: int = 32,
        cap: int = 4096,
        ridge: float = 1.0,
        seed: int = 42,
    ):
        self._lib = _load_lib()
        self.s_dim = int(s_dim)
        self.a_dim = int(a_dim)
        self.z_dim = int(z_dim)
        self._s_arr = (ctypes.c_float * self.s_dim)()
        self._sn_arr = (ctypes.c_float * self.s_dim)()
        self._sg_arr = (ctypes.c_float * self.s_dim)()
        self._a_arr = (ctypes.c_float * self.a_dim)()
        self._out_arr = (ctypes.c_float * self.a_dim)()
        self._z_arr = (ctypes.c_float * self.z_dim)()
        self._zn_arr = (ctypes.c_float * self.z_dim)()
        self._h = self._lib.lewm_agent_create(
            self.s_dim, self.a_dim, int(hid), self.z_dim, int(cap), float(ridge), int(seed)
        )
        if not self._h:
            raise RuntimeError("lewm_agent_create failed (check s_dim,a_dim<=256 / z_dim<=128 / z_dim+a_dim<=256)")

    def __del__(self):
        h = getattr(self, "_h", None)
        lib = getattr(self, "_lib", None)
        if h and lib:
            lib.lewm_agent_destroy(h)
            self._h = None

    def _fill(self, dst, vals, n: int) -> None:
        for i in range(n):
            dst[i] = float(vals[i]) if i < len(vals) else 0.0

    @property
    def size(self) -> int:
        return int(self._lib.lewm_agent_size(self._h))

    def push(self, s, a, sn, r: float) -> None:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._a_arr, a, self.a_dim)
        self._fill(self._sn_arr, sn, self.s_dim)
        self._lib.lewm_agent_push(self._h, self._s_arr, self._a_arr, self._sn_arr, float(r))

    def encode(self, s) -> list[float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._lib.lewm_agent_encode(self._h, self._s_arr, self._z_arr)
        return [float(self._z_arr[i]) for i in range(self.z_dim)]

    def predict(self, z, a) -> list[float]:
        self._fill(self._z_arr, z, self.z_dim)
        self._fill(self._a_arr, a, self.a_dim)
        self._lib.lewm_agent_predict(self._h, self._z_arr, self._a_arr, self._zn_arr)
        return [float(self._zn_arr[i]) for i in range(self.z_dim)]

    def train_world(
        self, batch_size: int = 32, lr: float = 1.5e-3, sigreg_lambda: float = 0.05, n_proj: int = 64
    ) -> tuple[float, float, float]:
        tot = float(self._lib.lewm_agent_train_world(
            self._h, int(batch_size), float(lr), float(sigreg_lambda), int(n_proj)
        ))
        pred = float(self._lib.lewm_agent_last_pred_loss(self._h))
        sig = float(self._lib.lewm_agent_last_sigreg_loss(self._h))
        return tot, pred, sig

    def fit_value(self, gamma: float = 0.92, max_samples: int = 512) -> int:
        return int(self._lib.lewm_agent_fit_value(self._h, float(gamma), int(max_samples)))

    def surprise(self, s, a, sn, update_stats: bool = True) -> tuple[float, float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._a_arr, a, self.a_dim)
        self._fill(self._sn_arr, sn, self.s_dim)
        zs = ctypes.c_float(0.0)
        mse = float(self._lib.lewm_agent_surprise(
            self._h, self._s_arr, self._a_arr, self._sn_arr,
            1 if update_stats else 0, ctypes.byref(zs),
        ))
        return mse, float(zs.value)

    def plan_goal_cem(
        self, s, s_goal, a_init=None, horizon: int = 5, init_std: float = 0.45,
        n_samples: int = 48, n_elites: int = 8, iters: int = 3,
    ) -> tuple[list[float], float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._sg_arr, s_goal, self.s_dim)
        init_ptr = None
        if a_init is not None:
            self._fill(self._a_arr, a_init, self.a_dim)
            init_ptr = self._a_arr
        dist = float(self._lib.lewm_agent_plan_goal_cem(
            self._h, self._s_arr, self._sg_arr, init_ptr,
            int(horizon), float(init_std), int(n_samples), int(n_elites), int(iters),
            self._out_arr,
        ))
        return [float(self._out_arr[i]) for i in range(self.a_dim)], dist

    def plan_reward_cem(
        self, s, a_init=None, horizon: int = 4, gamma: float = 0.92, init_std: float = 0.40,
        n_samples: int = 48, n_elites: int = 8, iters: int = 2,
    ) -> tuple[list[float], float]:
        self._fill(self._s_arr, s, self.s_dim)
        init_ptr = None
        if a_init is not None:
            self._fill(self._a_arr, a_init, self.a_dim)
            init_ptr = self._a_arr
        score = float(self._lib.lewm_agent_plan_reward_cem(
            self._h, self._s_arr, init_ptr,
            int(horizon), float(gamma), float(init_std),
            int(n_samples), int(n_elites), int(iters), self._out_arr,
        ))
        return [float(self._out_arr[i]) for i in range(self.a_dim)], score

    def act(self, s, noise_std: float = 0.0) -> list[float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._lib.lewm_agent_act(self._h, self._s_arr, float(noise_std), self._out_arr)
        return [float(self._out_arr[i]) for i in range(self.a_dim)]

    def train_actor(self, batch_size: int = 32, lr: float = 2e-3, gamma: float = 0.92) -> float:
        return float(self._lib.lewm_agent_train_actor(self._h, int(batch_size), float(lr), float(gamma)))

    def imitate_step(self, s, a_target, lr: float = 3e-3) -> float:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._a_arr, a_target, self.a_dim)
        return float(self._lib.lewm_agent_imitate_step(self._h, self._s_arr, self._a_arr, float(lr)))

    def value(self, s) -> float:
        self._fill(self._s_arr, s, self.s_dim)
        return float(self._lib.lewm_agent_value(self._h, self._s_arr))

    def save_actor(self, path: str) -> bool:
        return int(self._lib.lewm_agent_save_actor(self._h, str(path).encode())) == 0

    def load_actor(self, path: str) -> bool:
        return int(self._lib.lewm_agent_load_actor(self._h, str(path).encode())) == 0

    def save_world(self, path: str) -> bool:
        return int(self._lib.lewm_agent_save_world(self._h, str(path).encode())) == 0

    def load_world(self, path: str) -> bool:
        return int(self._lib.lewm_agent_load_world(self._h, str(path).encode())) == 0
