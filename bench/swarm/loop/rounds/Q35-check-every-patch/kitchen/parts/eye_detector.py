"""The keypoint net behind a thread: camera frames in, detections out.

Contract
  Inputs   The retina file (path) and eye_net.bin; the library libeye_net.so, built from eye_net.c, both beside this file.
  Outputs  get(after): (sequence number, [(class index, score, u, v in px, depth in m, normal in the camera frame, on own body)], own-body mask of
           80 x 60 cells) or None when there is nothing newer.
  When     Loads on its own thread; get never blocks. Called on every valid tick by `vision.py`.
  Failure  self.error holds the reason and get stays None; `vision.py` then makes a new Net after 1000 ticks.
  Used by  `vision.py`; CLASSES gives the names of the class indices, in the order the net was trained with.
  Numbers  MAXK detections of REC floats: the layout shared with eye_net.c.
"""
import ctypes
import os
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
CLASSES = ("drawer", "door", "appliance", "mw_handle", "mw_start", "mw_stop", "coffee", "faucet", "spout", "sink", "object")
MAXK, REC = 48, 9


class Net:
    """ctypes handle on the detector thread; loads off the control thread so the first tick is never late."""

    def __init__(self, path, weights=os.path.join(HERE, "eye_net.bin")):
        self.h, self.error = None, ""
        self.n, self.ms = ctypes.c_int(0), ctypes.c_float(0)
        self.rec, self.own = (ctypes.c_float * (MAXK * REC))(), (ctypes.c_uint8 * 4800)()
        threading.Thread(target=self._open, args=(path, weights), name="eye-open", daemon=True).start()

    def _open(self, path, weights):
        try:
            L = ctypes.CDLL(os.path.join(HERE, "libeye_net.so"))
            L.eye_create.restype, L.eye_create.argtypes = ctypes.c_void_p, [ctypes.c_char_p, ctypes.c_char_p]
            L.eye_get.restype = ctypes.c_uint64
            L.eye_get.argtypes = [ctypes.c_void_p, ctypes.c_uint64] + [ctypes.c_void_p] * 4
            L.eye_destroy.argtypes = [ctypes.c_void_p]
            h = L.eye_create(weights.encode(), path.encode())
            if h:
                self.L, self.h = L, h
            else:
                self.error = "eye_create failed"
        except (OSError, AttributeError) as err:
            self.error = str(err)

    def get(self, after):
        """-> (seq, [(cls, score, u, v, depth, n_cam, on_body)], own) or None"""
        if not self.h:
            return None
        s = self.L.eye_get(self.h, after, ctypes.byref(self.n), self.rec, self.own, ctypes.byref(self.ms))
        if not s:
            return None
        r = self.rec[:self.n.value * REC]
        return s, [(int(r[i]), r[i + 1], r[i + 2], r[i + 3], r[i + 4], (r[i + 5], r[i + 6], r[i + 7]), r[i + 8] > 0) for i in range(0, len(r), REC)], bytes(self.own)

    def close(self):
        h, self.h = self.h, None
        if h:
            self.L.eye_destroy(h)
