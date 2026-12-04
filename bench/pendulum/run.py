#!/usr/bin/env python3
import argparse
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
EMBODY = BENCH.parent.parent / "embody"
PY = os.environ.get("EMBODY_BENCH_PY", "/home/wouter/self-autonomous-agent/examples/mujoco-bench/.venv/bin/python")
UNSEEN = [101, 102, 103, 104, 105]

MAX_F = {2: 45.0, 3: 65.0, 4: 85.0, 5: 110.0, 6: 135.0, 7: 160.0, 8: 185.0, 9: 210.0, 10: 235.0}
LINKS = {
    2: "Link 1: L=0.45m, m=0.35kg; Link 2: L=0.45m, m=0.30kg (total height 0.90m)",
    3: "Link 1: L=0.42m, m=0.34kg; Link 2: L=0.40m, m=0.28kg; Link 3: L=0.38m, m=0.22kg (total height 1.20m)",
    4: "Link 1: L=0.38m, m=0.32kg; Link 2: L=0.36m, m=0.26kg; Link 3: L=0.34m, m=0.20kg; Link 4: L=0.32m, m=0.16kg (total height 1.40m)",
    5: "Link 1: L=0.34m, m=0.30kg; Link 2: L=0.32m, m=0.25kg; Link 3: L=0.30m, m=0.20kg; Link 4: L=0.28m, m=0.16kg; Link 5: L=0.26m, m=0.12kg (total height 1.50m)",
}

GOAL = """You control a {links}-link inverted pendulum on a cart, simulated in MuJoCo at 500 Hz (dt = 0.002 s, {steps} ticks = {dur:.1f} s).

Every tick the world sends one state:
  {{"t":int, "links":{links}, "x":float, "vx":float, "q":[{links} relative angles, rad], "abs_q":[{links} absolute angles from vertical-up, 0 = UP, +-pi = DOWN], "dq":[{links} relative angular velocities], "tip_x":float, "tip_z":float, "upright":bool, "upright_ticks":int, "oob":bool, "done":bool}}
and takes one action back: {{"u": <float in -1..1>}}.

Physics:
- The cart slides on x in [-2.4, 2.4] m. Leaving it ends the episode with a penalty.
- Cart mass 1.0 kg, slider damping 0.05, maximum force {max_f} N (u scales to that).
- {link_desc}. Joint damping 0.004. Gravity 9.81.
- Every link starts hanging straight down, with a small perturbation that depends on the seed.
- Regime `{regime}`: {regime_desc}.

Victory: swing every link up to the inverted equilibrium and hold it there for at least 1.5 s, without leaving the rail, on seeds you have not seen (101..105). You can train on seeds 1..6.

What the body needs: one resident reflex named `ctrl`, guarded `!done`, compiled from C, that answers every tick. It must also predict: with every few replies, say what `vx` and `tip_z` will be 10 ticks later and with what tolerance, so that a fault in the world is noticed. Calibrate the tolerance from your own prediction error on nominal runs: no false alarms on a nominal seed, at least one miss when the cart force is silently reversed.

To evaluate a controller binary in this folder against the world, without installing anything:
  {py} {bench}/train_eval.py --links {links} --regime {regime} --steps {steps} --seed <1..6> --cmd ./ctrl
  {py} {bench}/train_eval.py --links {links} --regime {regime} --steps {steps} --all --cmd ./ctrl

The gate that decides whether your change is installed runs the packed reflex on the training seeds and requires at least {min_solved} solved, plus the prediction calibration above.

Do not read world.py, gate.py, train_eval.py or run.py: the world is to be learned from what it does. You may build any model of it you like in this folder.

Hints that have worked on this family of problems: fit the physical parameters from a few probing runs; compute LQR gains for the upright equilibrium offline; for the swing-up use energy shaping with an LQR catch, or a precomputed trajectory with time-varying LQR tracking; embed tables as C arrays; flush stdout after every line.
"""


def script(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def world_script(a, seed: int) -> str:
    return f"#!/bin/sh\nexec {PY} {BENCH}/world.py --links {a.links} --plant ladder --regime {a.regime} --seed {seed} --steps {a.steps}\n"


def make_agent(a, out: Path, mind: str) -> Path:
    agent = out / "agent"
    script(agent / "world", world_script(a, 1))
    script(agent / "mind", mind)
    gate = f"{PY} {BENCH}/gate.py --links {a.links} --plant ladder --regime {a.regime} --steps {a.steps} --min-solved {a.min_solved}"
    if a.hard_margin:
        gate += " --hard-margin"
    if a.check_guard:
        gate += " --check-guard"
    script(agent / "gate" / "regress", f"#!/bin/sh\n[ \"$EMBODY_REFLEX\" = ctrl ] || exit 0\nexec {gate}\n")
    (agent / "limits.json").write_text(json.dumps({"mind_timeout": f"{a.timeout}s", "gate_timeout": "20m", "retries": a.retries}))
    return agent


def log_events(home: Path, *names: str) -> list:
    out = []
    path = home / "events.jsonl"
    if path.is_file():
        for line in path.read_text(errors="replace").splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if e.get("name") in names:
                out.append(e)
    return out


def episode(a, out: Path, home: Path, seed: int) -> dict:
    ep = out / "episodes" / f"s{seed}"
    shutil.copytree(home, ep / "home")
    script(ep / "world", world_script(a, seed))
    t0 = time.perf_counter()
    cp = subprocess.run([str(EMBODY), "run", str(ep)], capture_output=True, text=True, timeout=600)
    wall = time.perf_counter() - t0
    summary = None
    for line in reversed(cp.stderr.strip().splitlines()):
        if line.startswith("{") and '"upright_s"' in line:
            summary = json.loads(line)
            break
    if summary is None:
        raise RuntimeError(f"embody run seed {seed} failed (rc={cp.returncode}): {cp.stderr[-600:]}")
    reflex_us, step_us = [], []
    for line in (ep / "runs" / "trace.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["reflex"] == "ctrl":
            reflex_us.append(r["reflex_us"])
            step_us.append(r["step_us"])
    summary["decisions"] = len(reflex_us)
    summary["reflex_p50_us"] = round(statistics.median(reflex_us), 2) if reflex_us else 0.0
    summary["step_p50_us"] = round(statistics.median(step_us), 2) if step_us else 0.0
    summary["withdrawn"] = len(log_events(ep / "home", "embody.withdrawn")) + len(log_events(ep / "home", "embody.deopt"))
    summary["wall_s"] = round(wall, 2)
    return summary


def evaluate(a, out: Path, agent: Path, report: dict) -> int:
    installed = log_events(agent / "home", "embody.installed")
    refused = log_events(agent / "home", "embody.refused")
    report["installs"] = len(installed)
    report["refusals"] = [e["payload"].get("why", "")[:300] for e in refused]
    report["wakes"] = len(log_events(agent / "home", "embody.woke"))
    if not (agent / "home" / "cap" / "command" / "ctrl" / "run").exists():
        report["verdict"] = "no ctrl reflex was installed"
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        return 1
    unseen = []
    for seed in UNSEEN:
        r = episode(a, out, agent / "home", seed)
        unseen.append(r)
        print(f"  unseen seed {seed}: solved={r['solved']} upright={r['upright_s']}s score={r['score']} "
              f"reflex_p50={r['reflex_p50_us']}us step_p50={r['step_p50_us']}us withdrawn={r['withdrawn']}", flush=True)
    report.update({
        "unseen_solved": f"{sum(1 for r in unseen if r['solved'])}/{len(unseen)}",
        "unseen_mean_upright_s": round(statistics.mean(r["upright_s"] for r in unseen), 3),
        "unseen_mean_max_streak_s": round(statistics.mean(r["max_streak_s"] for r in unseen), 3),
        "unseen_mean_score": round(statistics.mean(r["score"] for r in unseen), 2),
        "reflex_p50_us": round(statistics.median(r["reflex_p50_us"] for r in unseen), 2),
        "step_p50_us": round(statistics.median(r["step_p50_us"] for r in unseen), 2),
        "unseen": unseen,
    })
    if a.old:
        old = json.loads((Path(a.old) / "results.json").read_text())
        by_seed = {r["seed"]: r for r in old["unseen"]}
        same = all(
            by_seed[r["seed"]]["solved"] == r["solved"] and by_seed[r["seed"]]["upright_s"] == r["upright_s"]
            and by_seed[r["seed"]]["score"] == r["score"] for r in unseen
        )
        report["old"] = {k: old[k] for k in ("unseen_solved", "unseen_mean_upright_s", "unseen_mean_score", "saa_p50_us")}
        report["identical_to_old_per_seed"] = same
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "unseen"}, indent=2), flush=True)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["frozen", "live"])
    p.add_argument("--links", type=int, default=3)
    p.add_argument("--regime", choices=["nominal", "shove"], default="nominal")
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--min-solved", type=int, default=4)
    p.add_argument("--hard-margin", action="store_true")
    p.add_argument("--check-guard", action="store_true")
    p.add_argument("--timeout", type=int, default=2400)
    p.add_argument("--retries", type=int, default=2)
    p.add_argument("--old", default="", help="frozen: an old run folder whose controller source and results to reuse")
    p.add_argument("--build", default='gcc -O3 -o "$OUT" "$SRC" -lm')
    p.add_argument("--file", action="append", default=[])
    p.add_argument("--resident", default="jsonl")
    p.add_argument("--main", default="", help="frozen: another main source to pack with the old run's headers")
    p.add_argument("--model", default="claude-opus-5-5")
    p.add_argument("--max-turns", type=int, default=80)
    p.add_argument("--sandbox", action="store_true", help="live: hide earlier runs, the old repo and the user's own self from the mind")
    a = p.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = BENCH / "results" / f"{stamp}-{a.mode}-{a.links}link-{a.regime}"
    report = {"mode": a.mode, "links": a.links, "regime": a.regime, "steps": a.steps, "sandbox": a.sandbox, "out": str(out)}

    if a.mode == "frozen":
        src = out / "src"
        src.mkdir(parents=True)
        old_try = Path(a.old) / "agent" / "work" / "try"
        for f in list(old_try.glob("*.h")) + [old_try / "ctrl.c"] + ([Path(a.main)] if a.main else []):
            shutil.copy(f, src / f.name)
        (src / "embody_resident.h").write_text(subprocess.run([str(EMBODY), "header"], capture_output=True, text=True, check=True).stdout)
        main_src = src / (Path(a.main).name if a.main else "ctrl.c")
        files = " ".join(f"--file {src / f}" for f in a.file)
        mind = (
            "#!/bin/sh\ncat >/dev/null\n"
            f"embody pack ctrl {main_src} --build '{a.build}' {files} --when '!done' \\\n"
            f"  | self make command ctrl 'frozen {a.links}-link controller from the old run' --resident {a.resident}\n"
        )
        why = "install the frozen controller"
    else:
        hide = [Path.home() / d for d in (
            "self-autonomous-agent", "saa-wt-resident", "saa-experiments", ".self", ".self-backup", ".self-preprod",
            ".selfmine-keep", ".claude/projects", ".local/share/self-loop",
        )] + [BENCH / "results", Path("/tmp/claude-1000")]
        box = ""
        if a.sandbox:
            box = "bwrap --dev-bind / / " + " ".join(f"--tmpfs {d}" for d in hide if d.exists())
            venv = Path(PY).parent.parent
            box += f" --ro-bind {venv} {venv} --bind {out / 'agent'} {out / 'agent'} "
        mind = (
            "#!/bin/sh\n"
            f"exec {box}claude -p --model {a.model} --max-turns {a.max_turns} --dangerously-skip-permissions "
            "--output-format stream-json --verbose "
            f"--disallowedTools 'Read({BENCH}/world.py)' 'Read({BENCH}/gate.py)' 'Read({BENCH}/train_eval.py)' 'Read({BENCH}/run.py)' WebFetch WebSearch\n"
        )
        why = f"there is no controller yet: build, test and install the ctrl reflex for the {a.links}-link pendulum"

    agent = make_agent(a, out, mind)
    if a.mode == "live":
        (agent / "goal.md").write_text(GOAL.format(
            links=a.links, steps=a.steps, dur=a.steps * 0.002, max_f=MAX_F[a.links], link_desc=LINKS[a.links],
            regime=a.regime,
            regime_desc="swing up from hanging and hold" if a.regime == "nominal" else "swing up and hold, with an unannounced shove to the cart once balanced",
            py=PY, bench=BENCH, min_solved=a.min_solved,
        ))
    print(f"[bench] {a.mode} {a.links}-link in {out}", flush=True)
    t0 = time.perf_counter()
    cp = subprocess.run([str(EMBODY), "mind", str(agent), why], capture_output=True, text=True, timeout=(a.timeout + 1500) * (a.retries + 1))
    report["mind_wall_s"] = round(time.perf_counter() - t0, 1)
    (out / "mind.stderr").write_text(cp.stderr)
    print(f"[bench] embody mind finished in {report['mind_wall_s']}s (rc={cp.returncode}) {cp.stderr.strip()[-300:]}", flush=True)
    return evaluate(a, out, agent, report)


if __name__ == "__main__":
    raise SystemExit(main())
