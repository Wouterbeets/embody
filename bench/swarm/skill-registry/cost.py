"""What a body with everything on board costs: seconds to start, memory, disk. `python cost.py`"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if len(sys.argv) == 3:
    from lean import Gait, Policy, g1, load
    rss = lambda: int(next(x for x in open("/proc/self/status") if x.startswith("VmRSS")).split()[1]) / 1024
    a, t0, keep = rss(), time.perf_counter(), []
    for n in json.loads(sys.argv[2]):
        here = Path(sys.argv[1]) / "skills" / n
        keep.append(load(here, n).Skill(here, None))
    print(json.dumps({"skills": len(keep), "load_ms": round(1e3 * (time.perf_counter() - t0), 1), "memory_mb": round(rss() - a, 1),
                      "disk_mb": round(sum(f.stat().st_size for f in (Path(sys.argv[1]) / "skills").rglob("*") if f.is_file()) / 1e6, 2)}))
else:
    import install
    from lean import HERE
    from picker import cards
    out = []
    for names in ([], ["penalty-kick"], ["penalty-kick", "sprint", "get-up"]):
        body = install.new_body(tempfile.mkdtemp())
        for n in names:
            assert install.add(body, n, cards()[n])["ok"]
        runs = [json.loads(subprocess.run([sys.executable, __file__, str(body), json.dumps(names)], capture_output=True, text=True, check=True).stdout) for _ in range(5)]
        out.append({k: sorted(r[k] for r in runs)[2] for k in runs[0]})
        print(names, out[-1])
    (HERE / "results/cost.json").write_text(json.dumps(out) + "\n")
