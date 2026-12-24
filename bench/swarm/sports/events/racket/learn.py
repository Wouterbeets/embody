"""Learn the body's habit: how the ball really leaves the racket compared with what was asked. Ridge regression per stroke.

    python learn.py runs/dev1.json runs/dev2.json ...      # writes habit.json, which body.Player subtracts from its request
"""
import json
import sys
from pathlib import Path

import numpy as np

from body import HERE, STROKES, habits

rows = [x for f in sys.argv[1:] for r in json.loads(Path(f).read_text())["runs"] for x in r["rows"] if "ask" in x and "out" in x]
out = {}
for k in STROKES:
    R = [x for x in rows if x["stroke"] == k]
    X = np.array([habits(np.array(x["ball_in"]), np.array(x["out_plan"]), x["y"]) for x in R])
    Y = np.array([np.subtract(x["out"], x["ask"]) for x in R])
    L = np.diag(np.r_[1e-3, [2.0] * (X.shape[1] - 1)])
    w = np.ones(len(X))
    for _ in range(20):                          # framed shots and stumbles say nothing about a habit
        W = np.linalg.solve(X.T @ (w[:, None] * X) + L, X.T @ (w[:, None] * Y))
        w = 1 / np.maximum(1, np.linalg.norm(Y - X @ W, axis=1) / .4) ** 2
    out[k] = W.T.round(5).tolist()
    print(k, len(R), "median error before", np.median(np.linalg.norm(Y, axis=1)).round(3), "after", np.median(np.linalg.norm(Y - X @ W, axis=1)).round(3), "bias", W[0].round(2))
(HERE / "habit.json").write_text(json.dumps(out) + "\n")
