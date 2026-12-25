"""eye.pt -> eye.npz: batch norms folded in, weights laid out for numpy, the robot's own shape beside them.  python export.py IN.pt OUT.npz [body.npz [WRIST.pt]]
With WRIST.pt the wrist cameras get their weights from there and the head keeps those of IN.pt."""
import sys

import numpy as np
import torch

from net import Net

src, dst = sys.argv[1:3]
net = Net()
ck = torch.load(src)
net.load_state_dict(ck["net"])
net.eval()
out = {}
for name, m in net.named_modules():
    if type(m).__name__ == "CB":
        W = {k: m[0].weight * (g := m[1].weight / torch.sqrt((b := getattr(m[1], k)).running_var + b.eps)).view(-1, 1, 1, 1) for k in ("head", "wrist")}
        bias = {k: m[1].bias - (b := getattr(m[1], k)).running_mean * m[1].weight / torch.sqrt(b.running_var + b.eps) for k in ("head", "wrist")}
    elif isinstance(m, torch.nn.Conv2d) and name in ("heat", "reg"):
        W, bias = dict.fromkeys(("head", "wrist"), m.weight), dict.fromkeys(("head", "wrist"), m.bias)
    else:
        continue
    for k in W:                                                            # one set of weights per camera: only the folded norms differ
        out[f"{k}.{name}.w"] = W[k].permute(2, 3, 1, 0).reshape(-1, W[k].shape[0]).detach().numpy().astype(np.float32)      # (row, column, in) by out
        out[f"{k}.{name}.b"] = bias[k].detach().numpy().astype(np.float32)
if len(sys.argv) > 4:
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable, __file__, sys.argv[4], d + "/w.npz", sys.argv[3]], check=True)
        z = np.load(d + "/w.npz")
        out |= {k: z[k] for k in z.files if k.startswith("wrist.")}
body = np.load(sys.argv[3] if len(sys.argv) > 3 else "body.npz")
out |= {"body." + k: body[k] for k in body.files}
np.savez(dst, **out)
print(dst, sum(v.size for v in out.values()), "numbers; trained", round(ck["minutes"]), "min on", ck["images"], "pictures")
