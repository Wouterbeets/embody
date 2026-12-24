#!/usr/bin/env python3
"""Run causality_ablation against any hh checkout.

  run_bench.py --hh PATH [--reflex NAME] [--params JSON] [--seeds 0-29] --out FILE.json
  --reflex breaker-A runs the published arm A (no harness). --fast drives the checkout's Loop
  in this process instead of the real runner (same routes; used for calibration).
"""
import argparse
import hashlib
import importlib.util
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "bench"))
import cb
import referee
import sim

A_CFG = {"alpha": 0.35, "theta": 0.45, "cooldown": 100, "backoff": 2.0, "max_cooldown": 400,
         "canaries": 1, "canary_timeout": 8, "min_samples": 3, "prior": 0.02}
DRIVER = """
import json, sys
from pathlib import Path
from hh.runner import RunConfig, run_harness
c = json.loads(sys.argv[1])
print(json.dumps(run_harness(RunConfig(world=Path(c["world"]), mind_cmd=[], run_dir=Path(c["dir"]), quiet=True,
                                       world_env=(("BENCH_SEED", str(c["seed"])),)))))
"""


class Drive:
    """Both ends of sim.run's pipes: the state it writes is answered on its next read."""

    def __init__(self, answer):
        self.answer, self.line = answer, None

    def write(self, line):
        self.line = line

    def flush(self):
        pass

    def readline(self):
        return json.dumps(self.answer(json.loads(self.line)) or {"acts": []}) + "\n"


def simulate(seed, answer):
    with tempfile.NamedTemporaryFile("r", suffix=".json") as f:
        d = Drive(answer)
        sim.run(seed, f.name, out=d, inp=d)
        return json.load(open(f.name))


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def make_body(dest, reflex, params):
    dest.mkdir(parents=True)
    shutil.copy(HERE / "reflexes" / f"{reflex}.py", dest / "propose.py")
    shutil.copy(HERE / "reflexes" / "common.py", dest)
    shutil.copy(HERE / "bench" / "cb.py", dest)
    (dest / "params.json").write_text(json.dumps(params))


def ledger(steps, scores):
    kept = missed = miss_wakes = empty_wakes = errors = silent = 0
    for s in steps:
        for r in s.get("results") or [s["result"]]:
            if r:
                kept, missed = kept + r["kept"], missed + (not r["kept"])
        miss_wakes += s["wake"] == "miss"
        empty_wakes += s["wake"] == "empty"
        errors += s["wake"] == "error"
        silent += s["bet"] is None
    return {"kept": kept, "missed": missed, "wakes_miss": miss_wakes, "wakes_empty": empty_wakes,
            "wakes_error": errors, "silent_ticks": silent, "ids": len(scores)}


def run(spec):
    seed, t0, extra = spec["seed"], time.time(), {}
    if spec["reflex"] == "breaker-A":
        b = cb.Breaker(**A_CFG)

        def answer(s):
            b.observe(s)
            return {"acts": [{"a": "route", "job": s["job"], "impl": b.route(s["format"], s["job"], s["tick"])}]}
        private = simulate(seed, answer)
    else:
        tmp = Path(tempfile.mkdtemp(prefix="hhcaus_"))
        try:
            make_body(tmp / "body", spec["reflex"], spec["params"])
            if spec["fast"]:
                loop = module("bench_embody", Path(spec["hh"]) / "hh" / "embody.py").Loop()
                sys.path.insert(0, str(tmp / "body"))
                for m in ("common", "propose"):
                    sys.modules.pop(m, None)
                propose = module("propose", tmp / "body" / "propose.py").propose
                sys.path.pop(0)
                steps = []

                def answer(s):
                    step = loop.tick(s, propose)
                    steps.append({k: step.get(k) for k in ("result", "results", "wake", "bet", "steer")})
                    return step["bet"]["act"] if step["bet"] else step.get("steer")
                private = simulate(seed, answer)
                extra = ledger(steps, loop.score)
            else:
                cfg = {"world": str(HERE / "bench" / "world.py"), "dir": str(tmp), "seed": seed}
                p = subprocess.run([sys.executable, "-c", DRIVER, json.dumps(cfg)], capture_output=True, text=True,
                                   cwd=tmp, env={**os.environ, "PYTHONPATH": spec["hh"]})
                if p.returncode:
                    raise RuntimeError(p.stderr[-2000:])
                summary = json.loads(p.stdout.splitlines()[-1])
                steps = [e["payload"] for e in map(json.loads, open(tmp / "state" / "events.jsonl"))
                         if e["name"] in ("embody.step", "embody.wake")]
                if summary["world_rc"] or len(steps) != sim.N_JOBS:
                    raise RuntimeError(f"seed {seed}: {len(steps)} steps, {summary}")
                acts = iter(steps)
                # Score by replaying the logged acts into the unchanged sim: the referee's private log stays out of the jail
                private = simulate(seed, lambda s: (lambda e: e["bet"]["act"] if e["bet"] else e.get("steer"))(next(acts)))
                extra = ledger(steps, summary["scores"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    routes = "".join({"fast": "f", "safe": "s", None: "-"}[j["impl"]] for j in private["jobs"])
    sc = referee.score(private, 25)
    return {"seed": seed, "condition": sim.condition(seed), "U": sc["U"], "score": sc, **extra,
            "routes_sha": hashlib.sha256(routes.encode()).hexdigest()[:16], "wall_s": round(time.time() - t0, 2)}


def seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


def bench(hh, reflex, params, seed_list, fast=False, ex=None):
    specs = [{"hh": str(Path(hh).resolve()), "reflex": reflex, "params": params, "seed": s, "fast": fast} for s in seed_list]
    return list((ex.map if ex else map)(run, specs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hh", required=True)
    ap.add_argument("--reflex", default="visit")
    ap.add_argument("--params", default=None, help="JSON; default: this reflex's frozen parameters")
    ap.add_argument("--seeds", type=seeds, default=seeds("0-29"))
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    frozen = HERE / "frozen.json"
    params = json.loads(a.params) if a.params else (
        json.loads(frozen.read_text())["defaults"].get(a.reflex, {}) if frozen.exists() else {})
    with ProcessPoolExecutor(a.workers) as ex:
        runs = bench(a.hh, a.reflex, params, a.seeds, a.fast, ex)
    out = {"bench": "causality_ablation", "hh": a.hh, "reflex": a.reflex, "params": params,
           "mean_U": statistics.mean(r["U"] for r in runs), "runs": runs}
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(f"{a.reflex} {params} mean U = {out['mean_U']:.1f}")


if __name__ == "__main__":
    main()
