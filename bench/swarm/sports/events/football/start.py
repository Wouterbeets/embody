"""The running policy with silent extra outputs (2 swing a leg for kick.py, 7 throw the body for keep.py):  python start.py out.npz 7"""
import sys

import numpy as np

import pitch  # noqa: F401
import g1

n = int(sys.argv[2])
z = {k: v for k, v in g1.RUN.items()}
z["w3"], z["b3"] = np.vstack([z["w3"], np.zeros((n, z["w3"].shape[1]), z["w3"].dtype)]), np.r_[z["b3"], np.zeros(n, z["b3"].dtype)]
np.savez(sys.argv[1], **z)
