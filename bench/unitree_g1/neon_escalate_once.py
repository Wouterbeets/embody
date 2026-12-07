#!/usr/bin/env python3
"""Tiered Mind Subsidiarity: run a bounded Neon senior-mind escalation on a Qwen4 G1 body.

Supports two modes:
  - --resume (default when the source sim is no longer running):
      Clones the source agent's `home/` (all verified `self` facts, reflexes, ledger)
      and `work/` (kinematic maps, models, probes) into a fresh timestamped results dir,
      starts a live 500 Hz Unitree G1 world with the exact same seed/pose/shuffle, and
      runs `embody-tree run .` natively inside the blind `bwrap` sandbox with Neon
      (`agy --model gemini-4-neon-medium`, warm stream mind) woken on tick 1 via `boot_wake`.
  - --attach (when the source sim is still live):
      Installs a script-relative (`$(dirname "$0")`) one-shot hook in `agent/mind`,
      waits strictly for the sandboxed daemon's next real wake (never calling host-side
      `embody mind`, and never mistaking mid-wake `embody.installed` for `embody.slept`),
      hands that single wake to Neon inside an identical blind `bwrap`, and restores Qwen4.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH / "secmon"))
import run as shared  # noqa: E402

DEFAULT_SRC = (
    HERE
    / "results"
    / "20261207T070728Z-g1-480m-fresh-tree-qwen4-maxctx-262144-120m-opencode-llamacpp_Qwen4-35B-A3B-UD-IQ4_XS"
)

_spec = importlib.util.spec_from_file_location("robo_live", BENCH / "robo" / "run_live.py")
assert _spec and _spec.loader
robo_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(robo_live)

EMBODY_TREE_BIN = str(REPO / "embody-tree")
VENV_PY = robo_live.VENV_PY

SENIOR_PREAMBLE = """## Senior Mind Escalation (10-minute focused surgery)

You have been woken as a senior Mind (`gemini-4-neon-medium`) for **10 minutes** inside a live 29-DOF blind Unitree G1 body that has already been operated for ~6.87 hours by a smaller local 3B-active model (`Qwen4`).

What the local Mind ALREADY discovered and saved (do NOT waste time re-probing from scratch!):
- 52 verified facts in `self` (`self view facts`), full blind 4-limb & foot mapping (`kinmap.py`, `kinmap2.py`), signed 29x4 pelvis-attitude Jacobian (`authmap_jacobian.json`), 50 Hz excitation model (`kmodel_model.json`), and grounded near-upright pose (`stand_target.json`).
- Where the local Mind hit a ceiling: 25 single-phase reactive/linear Python (`jsonl`) attempts (`standup_v1..v25`) failed to cross the non-convex floor-to-stand contact saddle (body never held upright+grounded > 60 ms). `standup_v25` is currently active.

Your mission in these 10 minutes:
1. Quickly inspect `self view facts`, `self view graph`, and `work/` (`kinmap2.py`, `stand_target.json`, `authmap_jacobian.json`, live telemetry via `./robot_observe` or `./stream_body`).
2. Build a **fast compiled C (`gcc -O3`, `# resident: shm`, via `embody pack`) multi-phase floor-to-stand + active IMU balance controller** inside a clean Subsidiary Predictive Tree (`# owns:`/`# after:` + falsifiable bets + safe `# fallback: limp` / `rest`). A proper staged kinematic sequence (`roll/tuck -> plant feet under CoM -> push-up/squat -> extend + active ankle/hip/knee IMU balance`) or rapid C-level optimization over a multi-phase trajectory can crack Stage 0 (`3.0s` upright hold) cleanly!
3. Test live via `embody apply`, verify real progress on the 500 Hz body, and keep `0` falls / low wear.
4. Before finishing, record crisp, actionable `fact.learned` notes (exact joint roles, phase sequence, and how to tune/extend to Stage 1 walk) so the **local 3B-active Mind can resume cleanly** after you leave, and call `embody sleep "<handoff>"`.

---

"""

ATTACH_HOOK_SCRIPT = """#!/bin/sh
AGENT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
WORK_DIR="$AGENT_DIR/work"
if [ -f "$WORK_DIR/.neon_escalate.armed" ]; then
    rm -f "$WORK_DIR/.neon_escalate.armed"
    cat > "$WORK_DIR/.neon_prompt.txt"
    touch "$WORK_DIR/.neon_ready"
    while [ ! -f "$WORK_DIR/.neon_done" ]; do
        sleep 0.5
    done
    rm -f "$WORK_DIR/.neon_done" "$WORK_DIR/.neon_ready"
    exit 0
fi
PROMPT=$(cat)
exec opencode run --standalone --auto --format json --model llamacpp/Qwen4-35B-A3B-UD-IQ4_XS "$PROMPT"
"""


def _make_warm_neon_mind(model: str) -> str:
    """Warm stream-json agy mind wrapper that prepends SENIOR_PREAMBLE on turn 1."""
    return (
        "#!/usr/bin/env python3\n"
        "# mode: stream\n"
        "import json, os, signal, subprocess, sys, threading\n"
        f"PREAMBLE = {SENIOR_PREAMBLE!r}\n"
        f"CMD = ['agy', '--model', {model!r}, '--input-format', 'stream-json', "
        "'--output-format', 'stream-json', '--dangerously-skip-permissions', "
        "'--disable-slash-commands', '--print=']\n"
        "p = subprocess.Popen(CMD, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, text=True, bufsize=1, start_new_session=True)\n"
        "stdin_closed = threading.Event()\n"
        "result_after_close = threading.Event()\n"
        "def pump_stdout():\n"
        "    try:\n"
        "        for line in p.stdout:\n"
        "            sys.stdout.write(line)\n"
        "            sys.stdout.flush()\n"
        "            if stdin_closed.is_set():\n"
        "                try:\n"
        "                    ev = json.loads(line)\n"
        "                    if ev.get('type') == 'result' or ev.get('event') == 'result' or ('stop_reason' in ev and 'total_cost_usd' in ev):\n"
        "                        result_after_close.set()\n"
        "                except ValueError:\n"
        "                    pass\n"
        "    except Exception:\n"
        "        pass\n"
        "t_out = threading.Thread(target=pump_stdout, daemon=True)\n"
        "t_out.start()\n"
        "first_turn = True\n"
        "try:\n"
        "    for line in sys.stdin:\n"
        "        line = line.strip()\n"
        "        if not line:\n"
        "            continue\n"
        "        msg = json.loads(line)\n"
        "        prompt = msg.get('prompt') or msg.get('why') or ''\n"
        "        if first_turn:\n"
        "            prompt = PREAMBLE + prompt\n"
        "            first_turn = False\n"
        "        turn = {'event': 'user', 'message': {'role': 'user', 'content': prompt}}\n"
        "        p.stdin.write(json.dumps(turn) + '\\n')\n"
        "        p.stdin.flush()\n"
        "finally:\n"
        "    stdin_closed.set()\n"
        "    try:\n"
        "        p.stdin.close()\n"
        "    except Exception:\n"
        "        pass\n"
        "reaped = False\n"
        "while p.poll() is None:\n"
        "    if result_after_close.wait(timeout=1.0):\n"
        "        try:\n"
        "            p.wait(timeout=3.0)\n"
        "        except subprocess.TimeoutExpired:\n"
        "            reaped = True\n"
        "            try:\n"
        "                os.killpg(p.pid, signal.SIGTERM)\n"
        "            except ProcessLookupError:\n"
        "                pass\n"
        "            try:\n"
        "                p.wait(timeout=5.0)\n"
        "            except subprocess.TimeoutExpired:\n"
        "                try:\n"
        "                    os.killpg(p.pid, signal.SIGKILL)\n"
        "                except ProcessLookupError:\n"
        "                    pass\n"
        "        break\n"
        "t_out.join(timeout=2.0)\n"
        "sys.exit(0 if reaped else (p.returncode if p.returncode is not None else 0))\n"
    )


def run_resume(src_dir: Path, budget_s: int, model: str, budget_usd: float, seed: int, start_pose: str, shuffle: bool) -> int:
    src_agent = src_dir / "work" / "agent"
    if not (src_agent / "home").exists():
        raise SystemExit(f"Source agent home not found: {src_agent / 'home'}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_min = budget_s / 60.0
    tag = f"{stamp}-g1-{dur_min:.0f}m-neon-escalate-from-qwen4-agy-{model.replace('/', '_')}"
    out = HERE / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    agent = work / "agent"
    agent.mkdir(parents=True, exist_ok=True)

    # Clone Qwen4's saved home/ and work/ cleanly (skipping stale .neon* markers & huge runs/)
    shutil.copytree(src_agent / "home", agent / "home")
    shutil.copytree(
        src_agent / "work",
        agent / "work",
        ignore=shutil.ignore_patterns(".neon*", "__pycache__"),
    )
    shutil.copy2(src_agent / "world", agent / "world")
    (agent / "world").chmod(0o755)
    (agent / "runs").mkdir(exist_ok=True)

    # Configure warm_mind + senior Neon mind wrapper + tick-1 boot_wake
    limits = json.loads((src_agent / "limits.json").read_text()) if (src_agent / "limits.json").exists() else {}
    limits["warm_mind"] = True
    limits["mind_timeout"] = f"{max(15, int(round(dur_min)) + 5)}m"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")
    shared.write_exec(agent / "mind", _make_warm_neon_mind(model))
    (agent / "boot_wake").write_text(
        "senior-mind escalation (10m Neon wake): local Qwen4 ran 6.87h and mapped the 29-DOF body (52 verified facts, kinmap2.py, authmap_jacobian.json, kmodel_model.json, stand_target.json) but plateaued at standup_v25; take over to crack Stage 0 (3.0s upright hold) and hand back clean facts.\n"
    )
    if (src_dir / "prompt.txt").exists():
        shutil.copy2(src_dir / "prompt.txt", out / "prompt.txt")

    sock_dir = Path(f"/tmp/g1-neon-esc-{stamp}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)
    shared.make_llm_shim(shim_dir, "agy", model, "/opt/bench/agy-real", Path("/opt/benchlog/llm_calls.jsonl"), budget_usd)

    print(f"[escalate/resume] {tag} (from {src_dir.name}, seed={seed}, pose={start_pose}, shuffle={shuffle}, {budget_s}s live)", flush=True)
    print(f"[escalate/resume] out={out}", flush=True)

    summary_path = out / "world_summary.json"
    traj_path = out / "trajectory.bin"
    world_cmd = [
        VENV_PY, str(HERE / "world.py"),
        "--seed", str(seed),
        "--duration-s", str(float(budget_s)),
        "--start-pose", start_pose,
        "--shuffle" if shuffle else "--no-shuffle",
        "--listen", str(sock_dir / "robot.sock"),
        "--observe-listen", str(sock_dir / "observe.sock"),
        "--body-listen", str(sock_dir / "body.sock"),
        "--motors-listen", str(sock_dir / "motors.sock"),
        "--ready-file", str(out / "world.ready"),
        "--summary-out", str(summary_path),
        "--traj-out", str(traj_path),
    ]
    world_err = open(out / "world.stderr", "w")
    world = subprocess.Popen(world_cmd, cwd=str(HERE), stdout=subprocess.DEVNULL, stderr=world_err)
    while not (out / "world.ready").exists():
        if world.poll() is not None:
            world_err.close()
            raise RuntimeError(f"world exited before ready; see {out / 'world.stderr'}")
        time.sleep(0.02)

    inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]
    prev_bin = robo_live.EMBODY_BIN
    robo_live.EMBODY_BIN = EMBODY_TREE_BIN
    try:
        agent_cmd = robo_live.bwrap_cmd("embody", "agy", work, sock_dir, shim_dir, llm_dir, None, None, None, "", False) + inner
    finally:
        robo_live.EMBODY_BIN = prev_bin

    t0 = time.perf_counter()
    t0_epoch = time.time()
    agent_log = open(out / "agent.log", "w")
    proc = subprocess.Popen(agent_cmd, stdout=agent_log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        world.wait(timeout=budget_s + 120)
    finally:
        robo_live._term_shims(proc.pid)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                break
            time.sleep(1.0)
        agent_log.close()
        world_err.close()
        shutil.rmtree(sock_dir, ignore_errors=True)

    wall = round(time.perf_counter() - t0, 2)
    calls = shared.read_llm_log(llm_dir / "llm_calls.jsonl")
    for c in calls:
        c["t_rel_s"] = round(c["ts"] - t0_epoch, 2)
    usage = shared.sum_calls(calls)
    summ = json.loads(summary_path.read_text()) if summary_path.exists() else {"error": "no summary"}
    ev_path = agent / "home" / "events.jsonl"
    counts: dict[str, int] = {}
    if ev_path.exists():
        for line in ev_path.read_text(errors="replace").splitlines():
            try:
                n = json.loads(line).get("name", "")
            except ValueError:
                continue
            if n.startswith("embody."):
                counts[n] = counts.get(n, 0) + 1
    report = {
        "mode": "unitree_g1_neon_escalation",
        "source_run": src_dir.name,
        "robot": "unitree_g1_29dof",
        "arm": "neon-escalate-from-qwen4",
        "harness": "agy",
        "model": model,
        "seed": seed,
        "start_pose": start_pose,
        "shuffle": shuffle,
        "duration_s": float(budget_s),
        "llm_budget_usd": budget_usd,
        "wall_s": wall,
        "stage": summ.get("stage"),
        "stage_idx": summ.get("stage_idx"),
        "stages_done": summ.get("stages_done"),
        "max_com_z": summ.get("max_com_z"),
        "max_stand_hold_s": summ.get("max_stand_hold_s"),
        "max_x": summ.get("max_x"),
        "uptime_pct": summ.get("uptime_pct"),
        "falls": summ.get("falls"),
        "recoveries": summ.get("recoveries"),
        "wear_pct": summ.get("wear_pct"),
        "slew_clamps": summ.get("slew_clamps"),
        "obstacle_hits": summ.get("obstacle_hits"),
        "best_sprint_s": summ.get("best_sprint_s"),
        "sprint_runs": summ.get("sprint_runs"),
        "watchdog_trips": summ.get("watchdog_trips"),
        "fresh_cmd_pct": summ.get("fresh_cmd_pct"),
        "first_connect_s": summ.get("first_connect_s"),
        "world_overruns": summ.get("world_overruns"),
        "usage": usage,
        "llm_calls": calls,
        "embody": {
            "mind_sessions": len(list((agent / "runs").glob("*.mind"))),
            "events": counts,
        },
        "minutes": summ.get("minutes"),
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"[escalate/done] stage={report['stage']} max_z={report['max_com_z']}m "
        f"max_hold={report['max_stand_hold_s']}s max_x={report['max_x']}m "
        f"uptime={report['uptime_pct']}% falls={report['falls']} wear={report['wear_pct']}% "
        f"llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return 0


def run_attach(run_dir: Path, budget_s: int, model: str, budget_usd: float) -> int:
    work_root = run_dir / "work"
    agent = work_root / "agent"
    work = agent / "work"
    mind = agent / "mind"
    mind_bak = agent / "mind.qwen.bak"

    armed = work / ".neon_escalate.armed"
    prompt_file = work / ".neon_prompt.txt"
    ready = work / ".neon_ready"
    done = work / ".neon_done"
    neon_log = run_dir / "neon_escalation.log"

    sock_cands = sorted(Path("/tmp").glob(f"g1-fresh-tree-{run_dir.name.split('-')[0]}*"))
    if not sock_cands:
        raise SystemExit(f"Could not find /tmp socket dir for {run_dir.name}")
    sock_dir = sock_cands[-1]

    for p in (armed, prompt_file, ready, done):
        p.unlink(missing_ok=True)
    if not mind_bak.exists():
        shutil.copy2(mind, mind_bak)

    mind.write_text(ATTACH_HOOK_SCRIPT)
    mind.chmod(0o755)
    armed.touch()
    print(f"[escalate/attach] Armed 1-shot {model} ({budget_s}s) on {run_dir.name}; waiting for sandboxed embody wake...", flush=True)

    try:
        while not ready.exists():
            time.sleep(1.0)

        print("[escalate/attach] Wake intercepted cleanly inside bwrap! Launching Neon...", flush=True)
        orig_prompt = prompt_file.read_text()
        (work / ".neon_full_prompt.txt").write_text(SENIOR_PREAMBLE + orig_prompt)

        shim_dir = run_dir / ".shim-neon"
        llm_dir = run_dir / "llm-neon"
        shim_dir.mkdir(exist_ok=True)
        llm_dir.mkdir(exist_ok=True)
        shared.make_llm_shim(shim_dir, "agy", model, "/opt/bench/agy-real", Path("/opt/benchlog/llm_calls.jsonl"), budget_usd)

        prev_bin = robo_live.EMBODY_BIN
        robo_live.EMBODY_BIN = EMBODY_TREE_BIN
        try:
            bcmd = robo_live.bwrap_cmd("embody", "agy", work_root, sock_dir, shim_dir, llm_dir, None, None, None, "", False)
        finally:
            robo_live.EMBODY_BIN = prev_bin
        inner_sh = (
            "export SELF_HOME=/home/agent/work/agent/try "
            "EMBODY_LIVE=/home/agent/work/agent/home "
            "EMBODY_DIR=/home/agent/work/agent "
            "EMBODY_SOCK=/home/agent/work/agent/runs/embody.sock; "
            "cd /home/agent/work/agent/work; "
            'PROMPT=$(cat /home/agent/work/agent/work/.neon_full_prompt.txt); '
            f'exec agy --model {model} --dangerously-skip-permissions --disable-slash-commands '
            '--output-format stream-json -p "$PROMPT"'
        )
        t0 = time.time()
        with open(neon_log, "w") as logf:
            proc = subprocess.Popen(bcmd + ["/bin/sh", "-c", inner_sh], stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                proc.wait(timeout=budget_s)
                print(f"[escalate/attach] Neon finished cleanly in {time.time()-t0:.1f}s (rc={proc.returncode})", flush=True)
            except subprocess.TimeoutExpired:
                print(f"[escalate/attach] Neon hit {budget_s}s cap; stopping cleanly...", flush=True)
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(proc.pid, sig)
                    except ProcessLookupError:
                        break
                    time.sleep(3.0)
                proc.wait(timeout=5)
    finally:
        done.touch()
        armed.unlink(missing_ok=True)
        if mind_bak.exists():
            shutil.copy2(mind_bak, mind)
            mind.chmod(0o755)
        print("[escalate/attach] Restored Qwen4 mind script.", flush=True)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("source_dir", nargs="?", default=str(DEFAULT_SRC))
    p.add_argument("--budget-s", type=int, default=600)
    p.add_argument("--model", default="gemini-4-neon-medium")
    p.add_argument("--llm-budget-usd", type=float, default=15.0)
    p.add_argument("--mode", choices=["resume", "attach"], default="resume")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--start-pose", choices=["supine", "prone"], default="supine")
    p.add_argument("--shuffle", action=argparse.BooleanOptionalAction, default=True)
    a = p.parse_args()
    src = Path(a.source_dir)
    if a.mode == "attach":
        return run_attach(src, a.budget_s, a.model, a.llm_budget_usd)
    return run_resume(src, a.budget_s, a.model, a.llm_budget_usd, a.seed, a.start_pose, a.shuffle)


if __name__ == "__main__":
    raise SystemExit(main())
