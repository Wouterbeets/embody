"""Sealed part: the two trained networks. Net("getup") and Net("walk") map 105 numbers to 29. INTERFACE.md says which numbers."""
import ctypes
import json
import subprocess
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
NOBS, NACT = 105, 29


class Net:
    """q0, scale (29 each) turn outputs into joint targets; kp, kd (43 each) are the motor gains it was trained with."""
    _lib = None

    def __init__(self, name):
        meta = json.loads((HERE / f"{name}.json").read_text())
        self.q0, self.scale, self.kp, self.kd = (meta[k] for k in ("q0", "scale", "kp", "kd"))
        dims = meta["dims"]
        self.w = array("f")
        self.w.frombytes((HERE / f"{name}.bin").read_bytes())
        self.wp = (ctypes.c_float * len(self.w)).from_buffer(self.w)
        self.dims, self.layers = (ctypes.c_int * len(dims))(*dims), len(dims) - 1
        self.x, self.y = (ctypes.c_float * NOBS)(), (ctypes.c_float * NACT)()
        if Net._lib is None:
            so = HERE / "mlp.so"
            if not so.exists():
                subprocess.run(["cc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(so), str(HERE / "mlp.c"), "-lm"],
                               check=True)
            Net._lib = ctypes.CDLL(str(so))

    def __call__(self, obs):
        if len(obs) != NOBS:
            raise ValueError(f"{len(obs)} inputs, expected {NOBS}")
        self.x[:] = obs
        if Net._lib.loco_mlp(self.wp, self.dims, self.layers, self.x, self.y):
            raise RuntimeError("the network's shape was rejected")
        return list(self.y)
