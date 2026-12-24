"""Clearances: known geometry, mirror symmetry, and heading on the back, face down and upright."""
import sys; sys.path.insert(0, "../kit/rig")
import numpy as np; from common import *; from starts import HALF
R = np.sqrt(.5); n = lambda *q: np.array([q], float)
assert np.allclose(heading(n(1, 0, 0, 0)), [1, 0]); assert np.allclose(heading(n(R, 0, -R, 0)), [1, 0], atol=1e-6); assert np.allclose(heading(n(R, 0, R, 0)), [1, 0], atol=1e-6)
B = np.array([[[0, .75, .45], [50, 0, 0], [1.06, 0, .45]]]); d = rays(np.zeros((1, 2)), np.array([[1., 0]]), B, HALF)[0]
assert np.isclose(d[3], .45) and np.isclose(d[0], .76) and np.isinf(d[6]) and np.isinf(d[9])
r = np.random.default_rng(0); q = r.normal(size=(50, 4)); q /= np.linalg.norm(q, axis=1)[:, None]; xy = r.normal(0, .05, (50, 2)); b = r.uniform(-2, 2, (50, 3, 3)); b[:, :, 1] += np.sign(b[:, :, 1]) * 1.3
a = around(rays(xy, heading(q), b, HALF), np.ones(50), np.c_[np.ones(50), np.zeros(50)], np.ones(50))
m = around(rays(xy * [1, -1], heading(q * [1, -1, 1, -1]), b * [1, -1, 1], HALF), np.ones(50), np.c_[np.zeros(50), np.ones(50)], np.ones(50))
assert np.allclose(a[:, EP], m), abs(a[:, EP] - m).max(); print("senses ok")
