#!/usr/bin/env python3
"""Zero-dependency Python ctypes bridge for work/spectral_spinal.h.

Auto-compiles libspectral_spinal.so on first import with gcc -O3 -march=native -lm
so Python reflexes get full C99 L1-cache spinal MLP + Spectral RL speed (~15 us/step)
without requiring numpy or torch.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = HERE / "spectral_spinal.h"
SO_PATH = HERE / "libspectral_spinal.so"


def _load_lib() -> ctypes.CDLL:
    if not SO_PATH.exists() or (HEADER.exists() and HEADER.stat().st_mtime > SO_PATH.stat().st_mtime):
        tmp = SO_PATH.with_suffix(f".so.tmp.{os.getpid()}")
        cmd = [
            "gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC",
            "-DSP_BUILD_SHARED", "-x", "c", str(HEADER), "-lm", "-o", str(tmp),
        ]
        subprocess.run(cmd, check=True)
        os.replace(tmp, SO_PATH)
    lib = ctypes.CDLL(str(SO_PATH))
    f_p = ctypes.POINTER(ctypes.c_float)

    lib.sp_agent_create.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_float, ctypes.c_uint64,
    ]
    lib.sp_agent_create.restype = ctypes.c_void_p
    lib.sp_agent_destroy.argtypes = [ctypes.c_void_p]
    lib.sp_agent_size.argtypes = [ctypes.c_void_p]
    lib.sp_agent_size.restype = ctypes.c_int
    lib.sp_agent_push.argtypes = [ctypes.c_void_p, f_p, f_p, f_p, ctypes.c_float]
    lib.sp_agent_train_spectral.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float]
    lib.sp_agent_train_spectral.restype = ctypes.c_float
    lib.sp_agent_fit_q.argtypes = [ctypes.c_void_p, ctypes.c_float, ctypes.c_int]
    lib.sp_agent_fit_q.restype = ctypes.c_int
    lib.sp_agent_train_actor.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float]
    lib.sp_agent_train_actor.restype = ctypes.c_float
    lib.sp_agent_act.argtypes = [ctypes.c_void_p, f_p, ctypes.c_float, f_p]
    lib.sp_agent_act_cem.argtypes = [
        ctypes.c_void_p, f_p, f_p, ctypes.c_float, ctypes.c_float,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, f_p,
    ]
    lib.sp_agent_act_cem.restype = ctypes.c_float
    lib.sp_agent_q_and_novelty.argtypes = [ctypes.c_void_p, f_p, f_p, f_p]
    lib.sp_agent_q_and_novelty.restype = ctypes.c_float
    lib.sp_agent_save_actor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.sp_agent_save_actor.restype = ctypes.c_int
    lib.sp_agent_load_actor.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.sp_agent_load_actor.restype = ctypes.c_int
    return lib


class SpectralAgent:
    """Online Spectral Representation RL + Tiny L1-Cache Spinal Actor MLP."""

    def __init__(
        self,
        s_dim: int,
        a_dim: int,
        hid: int = 48,
        feat_dim: int = 32,
        cap: int = 4096,
        ridge: float = 1.0,
        seed: int = 42,
    ):
        self._lib = _load_lib()
        self.s_dim = int(s_dim)
        self.a_dim = int(a_dim)
        self._s_arr = (ctypes.c_float * self.s_dim)()
        self._sn_arr = (ctypes.c_float * self.s_dim)()
        self._a_arr = (ctypes.c_float * self.a_dim)()
        self._out_arr = (ctypes.c_float * self.a_dim)()
        self._h = self._lib.sp_agent_create(
            self.s_dim, self.a_dim, int(hid), int(feat_dim), int(cap), float(ridge), int(seed)
        )
        if not self._h:
            raise RuntimeError("sp_agent_create failed (check dims <= 256 / feat <= 128)")

    def __del__(self):
        h = getattr(self, "_h", None)
        lib = getattr(self, "_lib", None)
        if h and lib:
            lib.sp_agent_destroy(h)
            self._h = None

    def _fill(self, dst, vals, n: int):
        for i in range(n):
            dst[i] = float(vals[i]) if i < len(vals) else 0.0

    @property
    def size(self) -> int:
        return int(self._lib.sp_agent_size(self._h))

    def push(self, s, a, sn, r: float) -> None:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._a_arr, a, self.a_dim)
        self._fill(self._sn_arr, sn, self.s_dim)
        self._lib.sp_agent_push(self._h, self._s_arr, self._a_arr, self._sn_arr, float(r))

    def train_spectral(self, batch_size: int = 32, lr: float = 1e-3, reg: float = 1e-3) -> float:
        return float(self._lib.sp_agent_train_spectral(self._h, int(batch_size), float(lr), float(reg)))

    def fit_q(self, gamma: float = 0.92, max_samples: int = 512) -> int:
        return int(self._lib.sp_agent_fit_q(self._h, float(gamma), int(max_samples)))

    def train_actor(self, batch_size: int = 32, lr: float = 2e-3, beta_ucb: float = 0.2) -> float:
        return float(self._lib.sp_agent_train_actor(self._h, int(batch_size), float(lr), float(beta_ucb)))

    def act(self, s, noise_std: float = 0.0) -> list[float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._lib.sp_agent_act(self._h, self._s_arr, float(noise_std), self._out_arr)
        return [float(self._out_arr[i]) for i in range(self.a_dim)]

    def act_cem(
        self, s, a_init=None, init_std: float = 0.35, beta_ucb: float = 0.25,
        n_samples: int = 48, n_elites: int = 8, iters: int = 2,
    ) -> tuple[list[float], float]:
        self._fill(self._s_arr, s, self.s_dim)
        init_ptr = None
        if a_init is not None:
            self._fill(self._a_arr, a_init, self.a_dim)
            init_ptr = self._a_arr
        best = float(self._lib.sp_agent_act_cem(
            self._h, self._s_arr, init_ptr, float(init_std), float(beta_ucb),
            int(n_samples), int(n_elites), int(iters), self._out_arr,
        ))
        return [float(self._out_arr[i]) for i in range(self.a_dim)], best

    def q_and_novelty(self, s, a) -> tuple[float, float]:
        self._fill(self._s_arr, s, self.s_dim)
        self._fill(self._a_arr, a, self.a_dim)
        nov = ctypes.c_float(0.0)
        q = float(self._lib.sp_agent_q_and_novelty(self._h, self._s_arr, self._a_arr, ctypes.byref(nov)))
        return q, float(nov.value)

    def save_actor(self, path: str) -> bool:
        return int(self._lib.sp_agent_save_actor(self._h, str(path).encode())) == 0

    def load_actor(self, path: str) -> bool:
        return int(self._lib.sp_agent_load_actor(self._h, str(path).encode())) == 0
