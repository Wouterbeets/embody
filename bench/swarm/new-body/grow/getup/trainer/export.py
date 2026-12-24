"""Checkpoint to runtime weights.  python export.py runs/a/last.pt ../body/getup.npz"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kit/rig"))
import numpy as np, torch
from common import *  # noqa
c = torch.load(sys.argv[1], weights_only=False)
L = c["plain"]
d = {f"W{i}": w.astype(np.float32) for i, (w, _) in enumerate(L)} | {f"b{i}": b.astype(np.float32) for i, (_, b) in enumerate(L)}
n = d["W0"].shape[1]
np.savez(sys.argv[2], layers=len(L), mean=c["mean"][:n], std=np.sqrt(c["var"][:n] + 1e-5), nom=NOM, scale=SCALE, lo=LO, hi=HI, kp=KP, kd=KD, **d)
Path(sys.argv[2]).with_suffix(".train.json").write_text(json.dumps({k: c[k] for k in ("args", "reward", "samples", "minutes", "assist")}, indent=1))
print("samples %.1fM minutes %.0f" % (c["samples"] / 1e6, c["minutes"]))
