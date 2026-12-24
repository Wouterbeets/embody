"""The running policy with two silent outputs for the swinging leg:  python start.py out.npz"""
import sys

import numpy as np

import pitch  # noqa: F401
import g1

z = {k: v for k, v in g1.RUN.items()}
z["w3"], z["b3"] = np.vstack([z["w3"], np.zeros((2, z["w3"].shape[1]), z["w3"].dtype)]), np.r_[z["b3"], np.zeros(2, z["b3"].dtype)]
np.savez(sys.argv[1], **z)
