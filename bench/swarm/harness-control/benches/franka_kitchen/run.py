#!/usr/bin/env python3
"""run.py --hh <harness dir> --seeds 1 2 3 --out results/x.json [--mode two|tick|bet|act ...]   (one hh run per cell)"""
import argparse, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
H = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--hh", default="/home/user/hypothesis-harness"); ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5, 6])
ap.add_argument("--noise", type=int, nargs="+", default=[0, 1]); ap.add_argument("--steps", type=int, nargs="+", default=[280, 1500])
ap.add_argument("--mode", default="two", choices=["two", "tick", "bet"]); ap.add_argument("--config", default="{}", help="body config.json overrides")
ap.add_argument("--chain", action="store_true", help="one run dir for all seeds: scores carry over by log replay")
ap.add_argument("--realtime", action="store_true", help="wall clock; take flock /tmp/rt.lock yourself")
ap.add_argument("--mind", nargs="+", default=["true"], help="default: a mind that changes nothing"); ap.add_argument("--env", nargs="*", default=[])
ap.add_argument("--mind-sh", default="", help="mind as one shell line, run in /work"); ap.add_argument("--hh-args", nargs="*", default=[]); ap.add_argument("--body", default=str(H / "body")); ap.add_argument("--keep", default=""); ap.add_argument("--out", required=True)
a = ap.parse_args()
if a.mind_sh: a.mind = ["sh", "-c", a.mind_sh]
PY = "/home/user/venv/bin/python"; rows = []
base = Path(a.keep or tempfile.mkdtemp(prefix="fk_")); base.mkdir(parents=True, exist_ok=True)
for steps in a.steps:
    for noise in a.noise:
        chain = None
        for seed in a.seeds:
            d = chain or base / f"{a.mode}_{steps}_{noise}_{seed}"
            if not chain:
                shutil.rmtree(d, ignore_errors=True); (d / "body").mkdir(parents=True)
                for f in Path(a.body).glob("*.py"): shutil.copy(f, d / "body")
                for f in ("embody.py", "self.py"): shutil.copy(Path(a.hh) / "hh" / f, d / "body")
                (d / "body/config.json").write_text(json.dumps({"style": a.mode, **json.loads(a.config)}))
            if a.chain: chain = d
            env = dict(SEED=seed, STEPS=steps, MOTOR_NOISE=noise, SUBJECTS=2 if a.mode == "two" else 1, LOCKSTEP=0 if a.realtime else 1)
            cmd = [PY, "-m", "hh", "run", str(H / "world.py"), "--world-python", PY, "--world-ro", "/home/user/embody:/home/user/embody", "--dir", str(d), "--json", "--timeout", "3000"]
            for k, v in list(env.items()) + [e.split("=", 1) for e in a.env]: cmd += ["--world-env", f"{k}={v}"]
            r = subprocess.run(cmd + a.hh_args + ["--"] + a.mind, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": a.hh, "OPENBLAS_NUM_THREADS": "1"})
            w = next((json.loads(l[8:]) for l in r.stderr.splitlines() if l.startswith("SUMMARY ")), None)
            try: h = json.loads(r.stdout[r.stdout.index("{"):])
            except ValueError: h = {}
            if w is None or not h: print(r.stderr[-1500:], file=sys.stderr)
            row = dict(mode=a.mode, steps=steps, noise=noise, seed=seed, hh={k: h.get(k) for k in ("steps", "wakes", "promotions", "rejections", "kept", "missed", "scores")}, world=w)
            rows.append(row)
            print(steps, "noise" if noise else "clean", "seed", seed, "| now", w and w["current_score"], "best", w and w["best_episode_score"], "ever", w and w["ever_score"], "| wakes", h.get("wakes"), "kept", h.get("kept"), "missed", h.get("missed"),
                  "|", w and w["done_step"], "stale", w and w["stale_ticks"], {k: v for k, v in (h.get("scores") or {}).items() if k != "arm"}, flush=True)
Path(a.out).write_text(json.dumps(dict(hh=a.hh, args=vars(a), rows=rows), indent=1))
