"""Run one version on one world and seed, print one JSON row. Usage: one.py TREE LABEL WORLD SEED [--live]"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

tree, label, world, seed, *flags = sys.argv[1:]
sys.path.insert(0, tree)
from hh.runner import RunConfig, run_harness  # noqa: E402

here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(WORLD=world, SEED=seed, OUT=f"{tmp}/score.json")
    opts = {"live": True} if "--live" in flags else {}
    t0 = time.monotonic()
    row = {"version": label, "world": world, "seed": int(seed)}
    try:
        s = run_harness(RunConfig(
            world=here / "worlds.py", mind_cmd=[sys.executable, str(here / "minds.py")], run_dir=Path(tmp) / "run",
            max_wakes=int(os.environ.get("BUDGET", 30)), use_bwrap=False, quiet=True,
            mind_timeout_s=30, reflex_timeout_s=5, **opts))
        row |= {k: s[k] for k in ("steps", "wakes", "promotions", "rejections", "kept", "missed")}
        row |= json.loads(Path(f"{tmp}/score.json").read_text())
    except Exception as exc:
        row |= {"score": 0.0, "crash": repr(exc)}
    row["secs"] = round(time.monotonic() - t0, 2)
print(json.dumps(row))
