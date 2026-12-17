#!/usr/bin/env python3
"""Zero-dependency Python ctypes bridge for work/gap_tissue.h.

Auto-compiles libgap_tissue.so on first import with gcc -O3 -march=native -pthread -lm
so Python reflexes get the full C99 SIGReg Gap-Junction Bioelectric Tissue
(~11.6 us live multi-cell step, ~125 async plasticity cycles/sec on a background pthread)
with zero numpy/torch dependencies.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADER = HERE / "gap_tissue.h"
SO_PATH = HERE / "libgap_tissue.so"


def _load_lib() -> ctypes.CDLL:
    if not SO_PATH.exists() or (HEADER.exists() and HEADER.stat().st_mtime > SO_PATH.stat().st_mtime):
        tmp = SO_PATH.with_suffix(f".so.tmp.{os.getpid()}")
        cmd = [
            "gcc", "-std=c99", "-O3", "-march=native", "-pthread", "-shared", "-fPIC",
            "-DGT_BUILD_SHARED", "-x", "c", str(HEADER), "-lm", "-o", str(tmp),
        ]
        subprocess.run(cmd, check=True)
        os.replace(tmp, SO_PATH)
    lib = ctypes.CDLL(str(SO_PATH))
    f_p = ctypes.POINTER(ctypes.c_float)
    u64_p = ctypes.POINTER(ctypes.c_uint64)
    i_p = ctypes.POINTER(ctypes.c_int)

    lib.gt_tissue_create.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
    ]
    lib.gt_tissue_create.restype = ctypes.c_void_p
    lib.gt_tissue_destroy.argtypes = [ctypes.c_void_p]
    lib.gt_tissue_step.argtypes = [ctypes.c_void_p, f_p, ctypes.c_float, ctypes.c_float, f_p]
    lib.gt_tissue_step.restype = ctypes.c_float
    lib.gt_tissue_plasticity_step.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
    ]
    lib.gt_tissue_plasticity_step.restype = ctypes.c_float
    lib.gt_tissue_start_plasticity.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
    ]
    lib.gt_tissue_start_plasticity.restype = ctypes.c_int
    lib.gt_tissue_stop_plasticity.argtypes = [ctypes.c_void_p]
    lib.gt_tissue_save.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.gt_tissue_save.restype = ctypes.c_int
    lib.gt_tissue_load.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.gt_tissue_load.restype = ctypes.c_int
    lib.gt_tissue_stats.argtypes = [ctypes.c_void_p, f_p, f_p, f_p, f_p, u64_p, i_p]
    lib.gt_tissue_stats.restype = ctypes.c_int
    return lib


class GapTissue:
    """SIGReg Gap-Junction Bioelectric Tissue (one uniform cell across natural timescales)."""

    def __init__(
        self,
        s_dim: int,
        a_dim: int,
        n_cells: int = 4,
        z_dim: int = 16,
        hid: int = 32,
        cap: int = 4096,
        seed: int = 42,
    ):
        self._lib = _load_lib()
        self.s_dim = int(s_dim)
        self.a_dim = int(a_dim)
        self._s_arr = (ctypes.c_float * self.s_dim)()
        self._a_arr = (ctypes.c_float * self.a_dim)()
        self._h = self._lib.gt_tissue_create(
            self.s_dim, self.a_dim, int(n_cells), int(z_dim), int(hid), int(cap), int(seed)
        )
        if not self._h:
            raise RuntimeError("gt_tissue_create failed (check s_dim+z_dim<=192, z_dim<=64, a_dim<=64)")

    def __del__(self):
        h = getattr(self, "_h", None)
        lib = getattr(self, "_lib", None)
        if h and lib:
            lib.gt_tissue_destroy(h)
            self._h = None

    def step(self, s, valence: float, noise_std: float = 0.05) -> tuple[list[float], float]:
        """Non-blocking ~12 us bioelectric tick -> (action[a_dim], mean_stress_z)."""
        for i in range(self.s_dim):
            self._s_arr[i] = float(s[i]) if i < len(s) else 0.0
        stress = float(self._lib.gt_tissue_step(self._h, self._s_arr, float(valence), float(noise_std), self._a_arr))
        return [float(self._a_arr[i]) for i in range(self.a_dim)], stress

    def start_plasticity(
        self, batch_size: int = 24, lr: float = 1.5e-3, sigreg_lambda: float = 0.05,
        imag_horizon: int = 4, sleep_us: int = 2000,
    ) -> bool:
        """Start dedicated background pthread crunching SIGReg + Platonic R_ij + H-step BPTT."""
        return int(self._lib.gt_tissue_start_plasticity(
            self._h, int(batch_size), float(lr), float(sigreg_lambda), int(imag_horizon), int(sleep_us)
        )) == 0

    def stop_plasticity(self) -> None:
        self._lib.gt_tissue_stop_plasticity(self._h)

    def plasticity_step(
        self, batch_size: int = 24, lr: float = 1.5e-3, sigreg_lambda: float = 0.05,
        imag_horizon: int = 4, fit_probes: bool = True,
    ) -> float:
        return float(self._lib.gt_tissue_plasticity_step(
            self._h, int(batch_size), float(lr), float(sigreg_lambda),
            int(imag_horizon), 1 if fit_probes else 0,
        ))

    def stats(self) -> dict:
        st, cd, pr, sg = ctypes.c_float(0), ctypes.c_float(0), ctypes.c_float(0), ctypes.c_float(0)
        it, bf = ctypes.c_uint64(0), ctypes.c_int(0)
        self._lib.gt_tissue_stats(
            self._h, ctypes.byref(st), ctypes.byref(cd), ctypes.byref(pr),
            ctypes.byref(sg), ctypes.byref(it), ctypes.byref(bf),
        )
        return {
            "stress_z": round(float(st.value), 3),
            "conductance": round(float(cd.value), 3),
            "pred_loss": round(float(pr.value), 4),
            "sigreg": round(float(sg.value), 3),
            "iters": int(it.value),
            "buf": int(bf.value),
        }

    def save(self, path: str) -> bool:
        return int(self._lib.gt_tissue_save(self._h, str(path).encode())) == 0

    def load(self, path: str) -> bool:
        return int(self._lib.gt_tissue_load(self._h, str(path).encode())) == 0
