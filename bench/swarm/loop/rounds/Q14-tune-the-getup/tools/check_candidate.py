"""Does the fast loop play the candidate like the kit does? One kit trial and one fast trial per seed.   check_candidate.py [COUNT]"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import fast
from fast import FAMILIES, KIT, Net, Pool, Rules, Scenario

body, n = fast.HERE.parent / "candidate", int(sys.argv[1]) if sys.argv[1:] else 2
up, walk, pool = Net(body, "getup_policy").struct(), Net(body).struct(), Pool()
rules = Rules(early=4, wait=150, up_z=.5, up_cos=.75, catch_ticks=500)
trials = [(f, 5000 + 100 * i + s) for i, f in enumerate(FAMILIES) for s in range(n)]
with ThreadPoolExecutor(fast.WORKERS) as ex:
    kit = list(ex.map(lambda t: json.loads(subprocess.run([sys.executable, str(KIT / "world.py"), str(body), t[0], str(t[1])],
                                                          capture_output=True, text=True, check=True).stdout), trials))
for (f, s), k in zip(trials, kit):
    r = pool.one(walk, Scenario(f, s).episode(), up=up, rules=rules)
    h = fast.full_result(r)
    print(f"{f:9s}{s:6d}  kit {k['score']:.4f} falls {k['guards']['falls']} up {k['guards']['stand_s']}   here {h['score']:.4f} falls {h['falls']} up {h['stand_s']:.3f}"
          f"  early handovers {r.early_n}")
