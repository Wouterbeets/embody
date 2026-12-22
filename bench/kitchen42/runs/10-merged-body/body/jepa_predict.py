"""Minimal zero-dependency Python binding for jepa_predict.h (libjepa_predict.so).

Four verbs, zero opinions:
    m = Predictor(obs_dim=24, act_dim=6, z_dim=16, hid=32)
    z = m.encode(obs)
    z_hat = m.predict(z, act)
    metrics = m.learn(obs, executed_act, next_obs, valid=True)
    m.save("weights.bin") / m.load("weights.bin")
"""
import ctypes
import os
import subprocess
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))


class _JPMetrics(ctypes.Structure):
    _fields_ = [
        ("surprise", ctypes.c_float),
        ("pred_mse", ctypes.c_float),
        ("persist_mse", ctypes.c_float),
        ("shuffled_mse", ctypes.c_float),
        ("competence", ctypes.c_float),
        ("action_gain", ctypes.c_float),
        ("sigreg_loss", ctypes.c_float),
        ("iters", ctypes.c_uint64),
        ("transitions", ctypes.c_uint64),
        ("valid_accepted", ctypes.c_int),
    ]

    def to_dict(self):
        return {
            "surprise": round(float(self.surprise), 4),
            "pred_mse": round(float(self.pred_mse), 6),
            "persist_mse": round(float(self.persist_mse), 6),
            "shuffled_mse": round(float(self.shuffled_mse), 6),
            "competence": round(float(self.competence), 4),
            "action_gain": round(float(self.action_gain), 4),
            "sigreg_loss": round(float(self.sigreg_loss), 5),
            "iters": int(self.iters),
            "transitions": int(self.transitions),
            "valid_accepted": bool(self.valid_accepted),
        }


def _load_lib():
    so_path = os.path.join(_HERE, "libjepa_predict.so")
    h_path = os.path.join(_HERE, "jepa_predict.h")
    if not os.path.exists(so_path):
        if not os.path.exists(h_path):
            raise FileNotFoundError(f"Missing {h_path}")
        with tempfile.NamedTemporaryFile(suffix=".c", mode="w", delete=False) as tf:
            tf.write('#define JEPAP_IMPLEMENTATION\n#include "jepa_predict.h"\n')
            c_src = tf.name
        try:
            subprocess.run(
                ["cc", "-std=c99", "-O3", "-march=native", "-pthread", "-shared", "-fPIC",
                 "-I", _HERE, c_src, "-lm", "-o", so_path],
                check=True,
            )
        finally:
            try:
                os.unlink(c_src)
            except OSError:
                pass
    lib = ctypes.CDLL(so_path)
    fp = ctypes.POINTER(ctypes.c_float)
    vp = ctypes.c_void_p

    lib.jp_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint64]
    lib.jp_create.restype = vp
    lib.jp_destroy.argtypes = [vp]
    lib.jp_destroy.restype = None
    lib.jp_encode.argtypes = [vp, fp, fp]
    lib.jp_encode.restype = None
    lib.jp_predict.argtypes = [vp, fp, fp, fp]
    lib.jp_predict.restype = None
    lib.jp_learn.argtypes = [vp, fp, fp, fp, ctypes.c_int]
    lib.jp_learn.restype = _JPMetrics
    lib.jp_train_step.argtypes = [vp, ctypes.c_int, ctypes.c_float, ctypes.c_float]
    lib.jp_train_step.restype = ctypes.c_float
    lib.jp_stats.argtypes = [vp]
    lib.jp_stats.restype = _JPMetrics
    lib.jp_start_async.argtypes = [vp, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int]
    lib.jp_start_async.restype = ctypes.c_int
    lib.jp_stop_async.argtypes = [vp]
    lib.jp_stop_async.restype = None
    lib.jp_save.argtypes = [vp, ctypes.c_char_p]
    lib.jp_save.restype = ctypes.c_int
    lib.jp_load.argtypes = [vp, ctypes.c_char_p]
    lib.jp_load.restype = ctypes.c_int
    return lib


_LIB = None


def _lib():
    global _LIB
    if _LIB is None:
        _LIB = _load_lib()
    return _LIB


class Predictor:
    """Domain-agnostic SIGReg latent predictor with prequential honesty metrics."""

    def __init__(self, obs_dim, act_dim, z_dim=16, hid=32, cap=4096, seed=42):
        self.obs_dim = int(obs_dim)
        self.act_dim = int(act_dim)
        self.z_dim = int(z_dim)
        self.hid = int(hid)
        self._lib = _lib()
        self._ptr = self._lib.jp_create(self.obs_dim, self.act_dim, self.z_dim, self.hid, int(cap), int(seed))
        if not self._ptr:
            raise ValueError("jp_create failed (check dimensions)")
        self._obs_t = ctypes.c_float * self.obs_dim
        self._act_t = ctypes.c_float * self.act_dim
        self._z_t = ctypes.c_float * self.z_dim

    def _to_obs(self, v):
        arr = self._obs_t()
        n = min(len(v), self.obs_dim)
        for i in range(n):
            arr[i] = float(v[i])
        return arr

    def _to_act(self, v):
        arr = self._act_t()
        n = min(len(v), self.act_dim)
        for i in range(n):
            arr[i] = float(v[i])
        return arr

    def _to_z(self, v):
        arr = self._z_t()
        n = min(len(v), self.z_dim)
        for i in range(n):
            arr[i] = float(v[i])
        return arr

    def encode(self, obs):
        z = self._z_t()
        self._lib.jp_encode(self._ptr, self._to_obs(obs), z)
        return [float(z[i]) for i in range(self.z_dim)]

    def predict(self, z, act):
        zn = self._z_t()
        self._lib.jp_predict(self._ptr, self._to_z(z), self._to_act(act), zn)
        return [float(zn[i]) for i in range(self.z_dim)]

    def learn(self, obs, executed_act, next_obs, valid=True):
        m = self._lib.jp_learn(
            self._ptr, self._to_obs(obs), self._to_act(executed_act), self._to_obs(next_obs),
            1 if valid else 0,
        )
        return m.to_dict()

    def train_step(self, batch_size=32, lr=2e-3, sigreg_lambda=0.05):
        return float(self._lib.jp_train_step(self._ptr, int(batch_size), float(lr), float(sigreg_lambda)))

    def start_async(self, batch_size=32, lr=2e-3, sigreg_lambda=0.05, sleep_us=2000):
        return self._lib.jp_start_async(self._ptr, int(batch_size), float(lr), float(sigreg_lambda), int(sleep_us)) == 0

    def stop_async(self):
        if self._ptr:
            self._lib.jp_stop_async(self._ptr)

    def stats(self):
        return self._lib.jp_stats(self._ptr).to_dict()

    def save(self, path):
        return self._lib.jp_save(self._ptr, str(path).encode("utf-8")) == 0

    def load(self, path):
        return self._lib.jp_load(self._ptr, str(path).encode("utf-8")) == 0

    def close(self):
        if self._ptr:
            self._lib.jp_destroy(self._ptr)
            self._ptr = None

    def __del__(self):
        self.close()
