#!/usr/bin/env python3
"""Live embodied agent runner for Gymnasium-Robotics FrankaKitchen-v1 (7 chained tasks).

Reuses the proven bwrap + OpenCode + local llama-server (Qwen4-35B) / Bedrock sandbox
from bench/robo/run_live.py, running the fresh `embody` binary with optional pre-loaded
`self` lessons (`dual-stack-evo-slot` + `visual-cortex-primitives`) and real motor noise.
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
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH / "secmon"))
sys.path.insert(0, str(BENCH / "pantheon"))
import run as shared  # noqa: E402
import helpers as pantheon  # noqa: E402

_spec = importlib.util.spec_from_file_location("robo_run_live", BENCH / "robo" / "run_live.py")
assert _spec and _spec.loader
robo_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(robo_live)

VENV_PY = str(HERE / ".venv" / "bin" / "python")
SELF_BIN = "/home/wouter/go/bin/self"
EMBODY_BIN = str(REPO / "embody")
LESSONS_DIR = REPO / "lessons"

STREAM_BRIDGE = """#!/usr/bin/env python3
import socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect("{sock}")
for line in s.makefile("r", encoding="utf-8", buffering=1):
    sys.stdout.write(line)
    sys.stdout.flush()
    if "--once" in sys.argv:
        break
"""

KITCHEN_GOAL = """# Mission: Master All 7 Franka Kitchen Tasks (`FrankaKitchen-v1`)

You inhabit a real-time 9-DOF **Franka Emika Panda** robot arm (7 arm joints + 2 gripper fingers) inside a standard MuJoCo kitchen with **7 chained tasks**:
`microwave`, `kettle`, `bottom burner`, `top burner`, `light switch`, `slide cabinet`, `hinge cabinet`.

## Live Hardware Interface
- **Act:** send `{"u": [u0..u8]}` (9 joint velocity/control commands in `[-1, 1]`, indices `0..6` arm joints, `7..8` gripper fingers) via your `embody` reflex (`acts`). You may also send `{"reset": true}` to reset the kitchen episode when testing a full multi-task chain.
- **Observe:** incoming state JSON every 80 ms (`12.5 Hz`) contains:
  - `robot`: `q[9]`, `dq[9]`, `u[9]`, `ee_pos[3]`
  - `task`: `done`, `remaining`, `score` (`0..7`), `ever_score`, `dists` (L2 distance to goal for each task; `<= 0.30` completes it!), `achieved`, `desired`, and `sites` (3D coordinates of `end_effector`, `microhandle_site`, `kettle_site`, `knob1..4_site`, `light_site`, `slide_site`, `hinge_site1/2`).
  - **Vision Retina (`480x360` RGB24 SHM):** `/run/robot/retina.bin` (tear-free RETA v1 header in `./retina.h`, plus `./embody_vision.h` & `./sense.h` in your working directory for compiled C `# sense:` vision layers, and `./snap.py -o snap.jpg` to inspect the scene with your own eyes!).
- **Real Motor Noise:** All 9 actuators have hidden per-motor factory gain spread (`0.82..1.18`), stiction deadband, colored OU torque noise, and zero-torque bias.

## How to Succeed
1. Inspect the live state (`embody state --raw` or `./robot_observe --once`) and snap a picture (`./snap.py -o snap.jpg`) so you see the exact kitchen layout and arm geometry.
2. Check your pre-loaded `self` lessons (`self brief`, `self view log --all`) — you already have the **Dual-Stack Evo Slot** (`# owns: tune` bottom-up adaptation) and **Visual Cortex Primitives** (`embody_vision.h`) patterns in your lineage!
3. Build a clean, fast, modular **resident reflex stack** (e.g., an IK / Jacobian / waypoint motor controller `# after: tune`, a bottom-up `# owns: tune` contact/offset/gain adapter for the noisy motors, and a multi-task sequencer `# owns: plan` that chains all 7 tasks in one episode!).
4. Use **real task-progress bets** (never clock-only `t>@0+...` bets), `embody check`, `embody replay`, `embody apply`, and call `embody sleep "<handoff>"` after landing each milestone so fresh wakes climb from 1/7 → 7/7!
"""


def prepare_embody(
    work: Path,
    harness: str,
    model: str,
    wake_turns: int,
    wake_every_s: float,
    warm_mind: bool,
    duration_min: float,
    mind_timeout_m: int,
    lessons: bool,
    goal_note: str,
    use_pantheon: bool = False,
    lejepa: bool = False,
) -> str:
    agent = work / "agent"
    (agent / "work").mkdir(parents=True, exist_ok=True)
    shared.write_exec(agent / "world", (BENCH / "robo" / "start" / "agent_world.py").read_text())
    shared.write_exec(agent / "work" / "robot_observe", STREAM_BRIDGE.format(sock="/run/robot/observe.sock"))
    (agent / "work" / "retina.h").write_text((HERE / "retina.h").read_text())
    shared.write_exec(agent / "work" / "snap.py", (HERE / "snap.py").read_text())
    for fname in ("embody_vision.h", "sense.h"):
        src = LESSONS_DIR / "vision" / fname
        if src.exists():
            (agent / "work" / fname).write_text(src.read_text())

    if not use_pantheon:
        shared.write_exec(agent / "mind", robo_live._embody_mind_script(harness, model, wake_turns, warm_mind=warm_mind))

    goal = KITCHEN_GOAL + ("\n" + pantheon.LEFT_HEMISPHERE_ROLE.strip() + "\n" if use_pantheon else "") + ("\n" + goal_note.strip() + "\n" if goal_note.strip() else "")
    env = dict(os.environ, SELF_HOME=str(agent / "home"), SELF_CALLER="operator")

    intent_ev = json.dumps({
        "name": "intent.declared",
        "payload": {
            "name": "kitchen-7-tasks",
            "summary": "Solve all 7 standard FrankaKitchen-v1 manipulation tasks under real motor noise",
            "description": goal.strip(),
        },
    }) + "\n"
    subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)

    if use_pantheon:
        contract = (
            "- 9-DOF Franka Emika Panda arm in FrankaKitchen-v1 (7 tasks: kettle, bottom burner, top burner, light switch, slide cabinet, hinge cabinet, microwave) under real motor noise.\n"
            "- Act via JSONL {\"u\": [9 joint velocities in -1..1]}; 480x360 RETA v1 RGB24 camera at /run/robot/retina.bin (`work/embody_vision.h`).\n"
            "- Episodes auto-reset at horizon; preserve verified task skills and bottom-up `# owns: tune` calibration across episodes."
        )
        pantheon.install_pantheon_files(
            agent, SELF_BIN, harness, model, wake_turns, hardware_contract=contract,
            lessons=lessons, vision=True, lejepa=lejepa,
        )
    else:
        if lessons:
            for lp in (
                LESSONS_DIR / "dual_stack_evo" / "dual-stack-evo-slot.json",
                LESSONS_DIR / "vision" / "visual-cortex-primitives.json",
            ):
                if lp.exists():
                    subprocess.run(
                        [SELF_BIN, "learn", "-"],
                        input=lp.read_text(),
                        text=True,
                        env=env,
                        check=True,
                        capture_output=True,
                    )
        if lejepa:
            pantheon.install_lejepa_toolkit(agent, SELF_BIN, learn_lesson=True)

    limits = {
        "stall": 500,
        "mind_timeout": f"{max(10, int(mind_timeout_m))}m",
        "mind_per_day": 600,
        "retries": 2,
        "wait_on_empty": False,
        "warm_mind": bool(warm_mind),
        "require_bets": True,
        "surprise": 3.0,
        "mind_signal": 8.0,
    }
    if wake_every_s > 0:
        limits["wake_every"] = f"{max(1, int(round(wake_every_s)))}s"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")

    lesson_note = (
        " You already have the dual-stack-evo-slot and visual-cortex-primitives lessons loaded in `self` (check `self brief` and `work/embody_vision.h`)."
        if lessons
        else ""
    )
    lejepa_note = pantheon.LEJEPA_BOOT_NOTE if lejepa else ""
    (agent / "boot_wake").write_text(
        f"initial boot: you have woken up inside a 9-DOF Franka Emika Panda arm in FrankaKitchen-v1 (7 tasks, real motor noise, live 480x360 camera).{lesson_note}{lejepa_note} Inspect your state & camera snapshot, build your control + bottom-up tuning reflexes, and complete all 7 kitchen tasks!\n"
    )
    return goal


def run_live(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_s = a.duration_min * 60.0
    extra = f"-{os.environ['KITCHEN_TAG']}" if os.environ.get("KITCHEN_TAG") else ""
    ltag = "lessons" if a.lessons else "fresh"
    ntag = "noisy" if a.motor_noise else "clean"
    ptag = "-pantheon" if a.pantheon else ""
    wtag = "-lejepa" if a.lejepa else ""
    tag = f"{stamp}-kitchen-{a.duration_min:.0f}m-{ltag}-{ntag}{ptag}{wtag}{extra}-{a.harness}-{a.model.replace('/', '_')}"
    out = HERE / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(f"/tmp/kitchen-{stamp}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)

    opencode_cfg: Path | None = None
    if a.harness == "opencode":
        opencode_cfg = robo_live.write_opencode_cfg(
            out / ".opencode.json", a.model, a.llamacpp_url, output_tokens=a.opencode_output_tokens
        )

    real_in_box = {"claude": "/opt/bench/claude-real", "agy": "/opt/bench/agy-real", "opencode": "/opt/bench/opencode-real"}[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    warm = a.warm_mind and (not a.pantheon) and (a.harness in ("claude", "agy") or bool(os.environ.get("ROBO_MIND_CMD")))
    prompt = prepare_embody(
        work,
        a.harness,
        a.model,
        a.wake_turns,
        a.wake_every_s,
        warm,
        a.duration_min,
        a.mind_timeout_m,
        a.lessons,
        a.goal_note,
        use_pantheon=a.pantheon,
        lejepa=a.lejepa,
    )
    (out / "prompt.txt").write_text(prompt)
    print(f"[franka-kitchen] {tag} (seed={a.seed}, noise={a.motor_noise}, lessons={a.lessons}, {dur_s:.0f}s) -> {out}", flush=True)

    summary_path = out / "world_summary.json"
    live_path = out / "world_live.json"
    world_cmd = [
        VENV_PY, str(HERE / "world.py"),
        "--seed", str(a.seed),
        "--duration-s", str(dur_s),
        "--sock", str(sock_dir / "robot.sock"),
        "--obs-sock", str(sock_dir / "observe.sock"),
        "--ready", str(out / "world.ready"),
        "--live-out", str(live_path),
        "--summary-out", str(summary_path),
        "--retina", str(sock_dir / "retina.bin"),
        "--retina-state-path", "/run/robot/retina.bin",
        "--motor-noise" if a.motor_noise else "--no-motor-noise",
    ]
    if a.blind_vision:
        world_cmd.append("--blind-vision")

    world_env = dict(os.environ)
    world_env.setdefault("MUJOCO_GL", "egl")
    world = subprocess.Popen(
        world_cmd,
        cwd=str(HERE),
        env=world_env,
        stdout=subprocess.DEVNULL,
        stderr=open(out / "world.stderr", "w"),
    )
    while not (out / "world.ready").exists():
        if world.poll() is not None:
            raise RuntimeError(f"world exited before ready; see {out / 'world.stderr'}")
        time.sleep(0.02)

    if os.environ.get("ROBO_AGENT_CMD"):
        inner = ["/bin/sh", "-c", os.environ["ROBO_AGENT_CMD"] + "; exec sleep 2147483647"]
    elif a.pantheon:
        inner = pantheon.pantheon_inner_cmd(
            a.harness, a.right_model or a.model, plateau_wakes=a.plateau_wakes,
            obs_sock="/run/robot/observe.sock", retina_path="/run/robot/retina.bin",
        )
    else:
        inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]

    prev_bin = robo_live.EMBODY_BIN
    robo_live.EMBODY_BIN = EMBODY_BIN
    try:
        agent_cmd = robo_live.bwrap_cmd(
            "embody", a.harness, work, sock_dir, shim_dir, llm_dir, None, opencode_cfg, None, "", a.bedrock
        ) + inner
    finally:
        robo_live.EMBODY_BIN = prev_bin

    t0 = time.perf_counter()
    agent_log = open(out / "agent.log", "w")
    agent = subprocess.Popen(agent_cmd, stdout=agent_log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        world.wait(timeout=dur_s + 120)
    finally:
        robo_live._term_shims(agent.pid)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(agent.pid, sig)
            except ProcessLookupError:
                break
            time.sleep(1.0)
        agent_log.close()
        shutil.rmtree(sock_dir, ignore_errors=True)

    summ = json.loads(summary_path.read_text()) if summary_path.exists() else {"error": "no summary"}
    calls = shared.read_llm_log(llm_dir / "llm_calls.jsonl")
    usage = shared.sum_calls(calls)
    report = {
        "mode": "franka_kitchen_live",
        "harness": a.harness,
        "model": a.model,
        "seed": a.seed,
        "motor_noise": a.motor_noise,
        "lessons": a.lessons,
        "lejepa": a.lejepa,
        "wall_s": round(time.perf_counter() - t0, 2),
        "world": summ,
        "usage": usage,
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"  [franka-kitchen] ever={summ.get('ever_score')}/7 best_ep={summ.get('best_episode_score')}/7 "
        f"done={summ.get('completed_ever')} llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--harness", choices=["opencode", "claude", "agy"], default="opencode")
    ap.add_argument("--model", default="polystrata/qwen4-35b-a3b-abliterated")
    ap.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--bedrock", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration-min", type=float, default=60.0)
    ap.add_argument("--wake-turns", type=int, default=0)
    ap.add_argument("--wake-every-s", type=float, default=180.0)
    ap.add_argument("--mind-timeout-m", type=int, default=30)
    ap.add_argument("--opencode-output-tokens", type=int, default=8192)
    ap.add_argument("--llm-budget-usd", type=float, default=50.0)
    ap.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=False)
    ap.add_argument("--lessons", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--motor-noise", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--blind-vision", action="store_true")
    ap.add_argument("--pantheon", action="store_true", default=False)
    ap.add_argument("--lejepa", action="store_true", default=False, help="Include LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor lesson & C99/ctypes toolkit")
    ap.add_argument("--right-model", default="")
    ap.add_argument("--plateau-wakes", type=int, default=3)
    ap.add_argument("--goal-note", default="")
    run_live(ap.parse_args())


if __name__ == "__main__":
    main()
