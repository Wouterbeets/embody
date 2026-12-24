"""Checkpoint to runtime weights.  python export.py runs/a/last.pt ../body/getup.npz"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kit/rig"))
import numpy as np, torch
from common import *  # noqa
c = torch.load(sys.argv[1], weights_only=False)
L = c["plain"]
if "--posture" in sys.argv: L = [(L[0][0][:, :NOBS], L[0][1]), *L[1:]]   # leave the senses out: a dead sense reads zero, so this is the same policy with them off
d = {f"W{i}": w.astype(np.float32) for i, (w, _) in enumerate(L)} | {f"b{i}": b.astype(np.float32) for i, (_, b) in enumerate(L)}
n = d["W0"].shape[1]
I = np.r_[:NOBS, NOBS + 6:NOBS + 6 + n - NOBS]   # skip the critic's own inputs
np.savez(sys.argv[2], layers=len(L), mean=c["mean"][I], std=np.sqrt(c["var"][I] + 1e-5), sense=n > NOBS, nom=NOM, scale=SCALE, lo=LO, hi=HI, kp=KP, kd=KD, rated=RATED, tau=TAU[:29], **d)
Path(sys.argv[2]).with_suffix(".train.json").write_text(json.dumps({k: c[k] for k in ("args", "reward", "samples", "minutes", "assist")}, indent=1))
print("samples %.1fM minutes %.0f" % (c["samples"] / 1e6, c["minutes"]))
