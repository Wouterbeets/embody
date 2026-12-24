"""Freeze one real wake per seed, then one folder per trial with the long (main) or short prompt."""
import json, shutil, subprocess, sys, random
from pathlib import Path
S = Path("/home/user/swarm"); H = S / "trials/drift"; sys.path.insert(0, str(S / "versions/main"))
from hh.runner import RunConfig, run_harness
R = H / "run"; shutil.rmtree(R, ignore_errors=True); names = []
for seed in (1, 2, 3, 4):
    rd = Path(f"/tmp/drift_wake_{seed}"); shutil.rmtree(rd, ignore_errors=True); shutil.copytree(H / "body", rd / "body")
    run_harness(RunConfig(world=H / "world.py", mind_cmd=["false"], run_dir=rd, max_wakes=1, max_steps=80, quiet=True, world_env=(("DRIFT_SEED", str(seed)),)))
    w = json.load(open(rd / "history/wake_0001.json")); print("seed", seed, "step", w["step"], w["reason"], len(w["recent"]))
    for rep in (0, 1):
        for ver in ("main", "short"):
            names.append((seed, rep, ver))
random.Random(7).shuffle(names); key = {}
for i, (seed, rep, ver) in enumerate(names):
    d = R / f"t{i:02d}"; shutil.copytree(f"/tmp/drift_wake_{seed}/body", d / "try", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(f"/tmp/drift_wake_{seed}/history/wake_0001.json", d / "wake_0001.json")
    code = "import json,sys;sys.path.insert(0,%r);from hh.runner import _build_wake_prompt as b;print(b(1,json.load(open(%r)),%r,%r))" % (str(S / "versions" / ver), str(d / "wake_0001.json"), str(d / "try"), str(d / "wake_0001.json"))
    (d / "letter").write_text(subprocess.check_output([sys.executable, "-c", code], text=True))
    key[d.name] = dict(seed=seed, prompt="long" if ver == "main" else "short", bytes=(d / "letter").stat().st_size)
Path("/tmp/drift_key.json").write_text(json.dumps(key)); print(key)
