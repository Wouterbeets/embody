"""Q24's 62 motor numbers, for the last layer of either network."""
import numpy as np

from late import NB, SIGN, SWAP

LEFT, MID, SIGNS, SWAPS = [*range(6), *range(15, 22)], [12, 13, 14], np.array(SIGN), np.array(SWAP)
SIGMA = np.r_[np.full(14, .10), np.full(16, .08), np.full(32, .10)]


def symmetric(left, mid, signed):
    v = np.zeros(NB)
    v[LEFT], v[SWAPS[LEFT]], v[MID] = left, left * (SIGNS[LEFT] if signed else 1), mid
    return v


def moved(base, th):
    n = base.copy()
    W, b = n.layers()[-1]
    scale, kp, kd = (np.exp(symmetric(t[:13], t[13:], False)) for t in (th[14:30], th[30:46], th[46:62]))
    W *= scale[:, None].astype(np.float32)
    b[:] = b * scale + symmetric(th[:13], [0, 0, th[13]], True)
    for key, f in (("kp", kp), ("kd", kd)):
        n.meta[key][:NB] = [round(float(a * g), 4) for a, g in zip(n.meta[key], f)]
    return n
