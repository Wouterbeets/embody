"""python export.py checkpoint.pt walk.npz"""
import sys, numpy as np, torch
c = torch.load(sys.argv[1], weights_only=True); a = c.get("slow", c["actor"]); f = lambda k: a[k].float().numpy()
d = {"mean": f("norm.mean"), "std": np.sqrt(f("norm.var")), "w3": f("net.9.weight")[:21], "b3": f("net.9.bias")[:21]}
for i in range(3): d.update({f"w{i}": f(f"net.{3*i}.weight"), f"b{i}": f(f"net.{3*i}.bias"), f"g{i}": f(f"net.{3*i+1}.weight"), f"c{i}": f(f"net.{3*i+1}.bias")})
np.savez(sys.argv[2], **d)
