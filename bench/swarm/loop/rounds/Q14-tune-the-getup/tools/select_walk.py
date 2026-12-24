"""Full 22 s episodes, tuned get-up everywhere, walking networks compared.   select_walk.py GETUP FIRST COUNT NAME=FOLDER|SPACE:RUN:GEN[:START] ...

The first is the reference. SPACE:RUN:GEN rebuilds a point of a search (GEN "tailN" averages the last N centres). SAVE=FOLDER:NAME writes one out.
"""
import sys
from pathlib import Path

import numpy as np

import fast
from fast import FAMILIES, Net, Pool
from select_getup import table

sys.path.append(str(fast.HERE.parents[1] / "Q06-g1-tune-the-net" / "tools"))
from es import SPACES  # noqa: E402

up, pool, nets = Net(sys.argv[1], "getup_policy").struct(), Pool(), {}
for a in sys.argv[4:]:
    k, v = a.split("=", 1)
    if k == "SAVE":
        folder, name = v.rsplit(":", 1)
        Path(folder).mkdir(parents=True, exist_ok=True)
        nets[name].save(folder)
    elif ":" in v:
        space, run, gen, *start = v.split(":")
        z = np.load(Path(run) / "theta.npz")
        th = z["path"][-int(gen[4:]):].mean(0) if gen.startswith("tail") else z["path"][int(gen)]
        nets[k] = SPACES[space](Net(start[0] if start else fast.WALK_FOLDER), pool).net(th * z["sigma"])
    else:
        nets[k] = Net(v)
if int(sys.argv[3]):
    table(pool, fast.bank(FAMILIES, range(int(sys.argv[2]), int(sys.argv[2]) + int(sys.argv[3]))),
          {k: (up, n.struct(), fast.CHAMPION_RULES) for k, n in nets.items()}, full=True)
