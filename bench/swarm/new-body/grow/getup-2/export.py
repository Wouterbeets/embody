"""python export.py runs/a/last.pt ../body  ->  getup.npz and getup.json"""
import json, sys
import numpy as np, torch
from train_getup import HI, KP0, LO, NOMINAL, SCALE
from g1_world import KD0
k = torch.load(sys.argv[1], weights_only=False); sd = k["pi"]; ws = [n for n in sd if n.endswith("weight")]
z = {}
for i, n in enumerate(ws): z[f"w{i}"], z[f"b{i}"] = sd[n].numpy(), sd[n.replace("weight", "bias")].numpy()
np.savez(f"{sys.argv[2]}/getup.npz", **z, mean=k["no"]["m"], inv_std=1 / np.sqrt(k["no"]["v"] + 1e-4), nominal=NOMINAL, scale=SCALE, lo=LO, hi=HI, kp=KP0, kd=KD0)
json.dump({"checkpoint": sys.argv[1], "samples": k["samples"], "minutes_this_run": round(k["minutes"], 1), "assist_n": k["assist"], "config": k["cfg"]}, open(f"{sys.argv[2]}/getup.json", "w"), indent=1)
