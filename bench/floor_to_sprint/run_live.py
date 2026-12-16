#!/usr/bin/env python3
"""Live blind floor-to-sprint runner for embody + Neon (or Claude/opencode).

Drops an embody agent completely blind into a dead 18-DOF robot lying flat on
the floor with all motors off and ZERO human resets.

The robot exposes two clean sensory streams (plus a synchronized combined view):
  - Stream 1 (`limbs`, `./stream_limbs`): 12 anonymous rigid bodies with 3D
    world position, linear velocity, orientation quaternion, gyroscope angular
    velocity, and ground contact normal force.
  - Stream 2 (`motors`, `./stream_motors`): 18 anonymous rotary motors with
    joint angle, angular velocity, applied command, actual torque, rated peak
    torque, and mechanical joint limits.

No anatomy, no motor-to-limb mapping, no starter reflex, and no hardware faults:
just a clean fresh robot with mild realistic sensor/motor noise.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import importlib.util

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

VENV_PY = robo_live.VENV_PY
SELF_BIN = robo_live.SELF_BIN
EMBODY_BIN = robo_live.EMBODY_BIN
AGY_BIN = robo_live.AGY_BIN
CLAUDE_BIN = robo_live.CLAUDE_BIN

STREAM_BRIDGE = """#!/usr/bin/env python3
import socket, sys

SOCK = {sock!r}
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(SOCK)
out = sys.stdout.buffer
try:
    while True:
        data = s.recv(65536)
        if not data:
            break
        out.write(data)
        out.flush()
except (BrokenPipeError, KeyboardInterrupt, OSError):
    pass
finally:
    s.close()
"""

BLIND_GOAL = """You have just woken up inside a dead, unknown robot lying flat on the floor with all motors off.

You know NOTHING about this robot's morphology ahead of time: you do not know what kind of body it is, how its 12 rigid limbs (`0..11`) are connected, which of its 18 rotary motors (`0..17`) drives which limb, or which direction is positive. The motor and limb IDs are anonymous.

This is a clean, healthy robot (no injected hardware faults — only mild realistic motor/sensor noise). There are ZERO human resets: physics runs continuously at 500 Hz in real time. If you tip or fall at any point, you remain on the floor and must get yourself back up.

## Your Two Sensory Streams (500 Hz, right-handed world frame, +Z up, gravity -Z)

1. **Stream 1 — Limb Spatial & Gyroscope Stream (`limbs`, passive tool `./stream_limbs`)**:
   For each anonymous rigid body `i` in `0..11`:
   - `limbs.p[i]`: `[x, y, z]` 3D world position (m)
   - `limbs.v[i]`: `[vx, vy, vz]` 3D world linear velocity (m/s)
   - `limbs.q[i]`: `[qw, qx, qy, qz]` world orientation unit quaternion
   - `limbs.w[i]`: `[wx, wy, wz]` world-frame gyroscope angular velocity (rad/s)
   - `limbs.fn[i]`: floor contact normal force (N)

2. **Stream 2 — Motor Proprioception Stream (`motors`, passive tool `./stream_motors`)**:
   For each anonymous rotary motor `j` in `0..17`:
   - `motors.q[j]`: joint angle (rad)
   - `motors.dq[j]`: joint angular velocity (rad/s)
   - `motors.u[j]`: currently applied normalized torque command in `[-1, 1]`
   - `motors.tau[j]`: actual delivered output torque (Nm)
   - `motors.max_tau[j]`: rated peak torque (Nm) (`tau ≈ max_tau * u`)
   - `motors.q_min[j]`, `motors.q_max[j]`: mechanical joint angle stops (rad)

Both streams arrive synchronized every 2 ms on stdin of your `embody` reflexes, alongside `t`, `time_s`, `dt`, and `task`. For passive inspection without disturbing active control, run `./stream_limbs`, `./stream_motors`, or `./robot_observe` (combined stream).

## Motor Control

Send normalized motor torque commands `{"u": [18 floats in -1..1]}` over `# resident: jsonl` (or `u.0`..`u.17` over `# resident: shm`). Commands are held with zero-order hold; if the robot receives no command for 200 ms, motors drop limp (`u = 0`).

## Progressive Mission (`task` field in telemetry)

Work systematically from first principles — probe your motors safely, compute your exact kinematic tree, limb offsets, hinge axes, polarities, and mass distribution from the two streams, and build reliable, fast compiled C reflexes (`embody pack`) to master every stage in sequence:

- **Stage 0 (`stand`)**: Discover your body and get yourself up off the floor from flat on the ground, then hold upright (`task.upright == true`, meaning trunk elevated and vertical) continuously for 3.0 seconds.
- **Stage 1 (`walk`)**: Walk upright to waypoint `(3.0, 0.0)` (within `0.55 m`).
- **Stage 2 (`obstacle_1`)**: A solid cylindrical obstacle stands at `(6.0, 0.0)` with radius `0.50 m` (all obstacles are listed in `task.obstacles`). Navigate cleanly around it to waypoint `(9.0, 0.0)`.
- **Stage 3 (`obstacle_2`)**: Navigate cleanly around the second solid obstacle at `(11.5, 0.55, r=0.45 m)` to waypoint `(14.0, 0.0)`.
- **Stage 4 (`sprint`) — Autonomous Self-Coached Track Practice**:
  Enter the 10-meter track (`x = 16.0` Start Line to `x = 26.0` Finish Line, lane `y in [-1.5, 1.5]`):
  1. Walk to just behind `x = 16.0` (`x in [14.0, 16.0]`, `|y| <= 1.3`) and pause upright until `task.sprint.state == "armed"`.
  2. Sprint across `x = 16.0` to `x = 26.0` as fast as possible while staying upright in the lane — your official 10m time is recorded automatically in `task.sprint.best_s` and `task.sprint.runs`.
  3. Walk back behind `x = 16.0`, analyze your recorded traces, compile faster C reflexes, and keep beating your own personal record!

## Workshop & `embody`

- `embody` owns the 500 Hz robot control socket; right now NO reflex is installed and all motors are off.
- Any tick-rate controller MUST be `# resident: jsonl` or `# resident: shm` (compiled C via `embody pack` gives ~15 us jsonl or ~2 us shm).
- Build layered reflexes with clear `# when:` guards, `expect`/`predict`, and `# fallback:` (for instance: a safe motor-babble probe, a floor recovery / get-up reflex when `!task.upright`, a balance/stand reflex, and progressively faster locomotion/navigation/sprint reflexes).
- Save verified discoveries (your reconstructed limb graph, motor map, sign conventions, learned gait parameters, PR times) as facts in `self`, keep your workshop clean, and call `embody sleep "<note>"` whenever a controller is cruising or executing a long autonomous trial.
- `gcc`, `go`, and `python3` (stdlib only, no numpy) are installed in your sandbox. Do not touch anything outside your workspace except the robot streams.
"""

CRAFT_FLOOR_TO_SPRINT = """You are a robotics scientist waking up inside an unknown physical body with zero priors:
1. System ID first (motor-babble safely): write a short, bounded resident probe that pulses each motor (0..17) one at a time with gentle torque (e.g. ±0.15..0.35 for 80-150 ms) while logging synchronized `limbs` + `motors` traces, then emits `wake_mind`. From the exact 3D position, quaternion, and gyroscope deltas across all 12 limbs, mathematically reconstruct the full kinematic tree (parent-child limb pairs, joint pivot offsets, hinge axes in limb frames, motor polarities, ground-contacting end-effectors, and trunk/heavy core). Save the verified body map in `self`!
2. Build a fast local physics/kinematics model & test get-up strategies: use your verified body map to design a closed-loop get-up reflex (handle both face-up and face-down poses since there are zero human resets!). Test carefully live with bounded torques and logged traces; refine until standing up from any fall is rock-solid.
3. Layer locomotion, obstacle navigation, and self-coached sprinting: compile fast 500 Hz C reflexes (`embody pack`) for get-up, balance, turning/walking, obstacle avoidance, and high-speed sprinting. Guard higher-speed reflexes with `expect`/`predict` + `# fallback:` so a stumble automatically recovers and gets back up without losing progress.
4. Self-coach on the 10m track: once Stage 4 (`sprint`) is reached, run timed 10m trials, analyze traces between runs, evolve/tune faster C gaits, hot-swap with `embody apply`, beat your PR, record milestones in `self`, and call `embody sleep` while autonomous runs proceed."""


def prepare_embody(
    work: Path,
    harness: str,
    model: str,
    wake_turns: int,
    wake_every_s: float,
    warm_mind: bool,
    duration_min: float,
    goal_note: str = "",
    use_pantheon: bool = False,
    lessons: bool = False,
) -> str:
    agent = work / "agent"
    (agent / "work").mkdir(parents=True, exist_ok=True)
    shared.write_exec(agent / "world", (BENCH / "robo" / "start" / "agent_world.py").read_text())
    shared.write_exec(agent / "work" / "robot_observe", STREAM_BRIDGE.format(sock="/run/robot/observe.sock"))
    shared.write_exec(agent / "work" / "stream_limbs", STREAM_BRIDGE.format(sock="/run/robot/limbs.sock"))
    shared.write_exec(agent / "work" / "stream_motors", STREAM_BRIDGE.format(sock="/run/robot/motors.sock"))
    if not use_pantheon:
        shared.write_exec(agent / "mind", robo_live._embody_mind_script(harness, model, wake_turns, warm_mind=warm_mind))

    goal = BLIND_GOAL
    if use_pantheon:
        goal += "\n" + pantheon.LEFT_HEMISPHERE_ROLE.strip() + "\n"
    if goal_note.strip():
        goal += "\n" + goal_note.strip() + "\n"

    env = dict(os.environ, SELF_HOME=str(agent / "home"))
    intent_ev = json.dumps({
        "name": "intent.declared",
        "payload": {
            "name": "goal",
            "summary": "Discover your unknown body from raw limb/motor streams, stand up from the floor with zero resets, walk around obstacles, and self-coach a 10m sprint PR",
            "description": goal.strip(),
        },
    }) + "\n"
    subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)

    if use_pantheon:
        contract = (
            "- Blind 500 Hz 18-DOF MuJoCo humanoid dropped supine with shuffled anonymous motor/limb IDs and zero resets.\n"
            "- Act via JSONL {\"u\": [18 floats in -1..1]} or compiled C shm u.0..u.17; 100ms silent watchdog goes limp.\n"
            "- Stages: stand -> walk -> obstacle_1 -> obstacle_2 -> timed 10m sprint PR."
        )
        pantheon.install_pantheon_files(
            agent, SELF_BIN, harness, model, wake_turns, hardware_contract=contract, lessons=lessons, vision=False
        )
    elif lessons:
        lp = REPO / "lessons" / "dual_stack_evo" / "dual-stack-evo-slot.json"
        if lp.exists():
            subprocess.run([SELF_BIN, "learn", "-"], input=lp.read_text(), text=True, env=env, check=True, capture_output=True)

    craft_script = f"#!/bin/sh\ncat <<'EOF'\n{CRAFT_FLOOR_TO_SPRINT}\nEOF\n"
    subprocess.run(
        [SELF_BIN, "make", "view", "craft", "how this agent discovers its unknown body and evolves from floor to sprint (yours to refine)", "--brief"],
        input=craft_script, text=True, env=env, check=True, capture_output=True,
    )

    warm_timeout_m = max(120, int(round(duration_min)))
    limits = {
        "stall": 500,
        "mind_timeout": f"{warm_timeout_m}m" if warm_mind else "25m",
        "mind_per_day": 600,
        "retries": 2,
        "wait_on_empty": False,
        "warm_mind": bool(warm_mind),
    }
    if use_pantheon:
        limits["require_bets"] = True
        limits["surprise"] = 3.0
        limits["mind_signal"] = 8.0
    if wake_every_s > 0:
        limits["wake_every"] = f"{max(1, int(round(wake_every_s)))}s"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")

    (agent / "boot_wake").write_text(
        "initial boot: you have woken up blind inside a dead 18-motor, 12-limb robot lying flat on the floor with all motors off and no reflexes installed; inspect your two sensory streams, probe safely to discover your body, and begin Stage 0 (stand)\n"
    )
    return goal


def run_live(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_s = a.duration_min * 60.0
    extra_tag = f"-{os.environ['FTS_TAG']}" if os.environ.get("FTS_TAG") else ""
    ptag = "-pantheon" if a.pantheon else ""
    tag = f"{stamp}-fts{a.duration_min:.0f}m-{a.start_pose}{ptag}{extra_tag}-{a.harness}-{a.model.replace('/', '_')}"
    out = HERE / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(f"/tmp/fts-{stamp}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)

    stub_mode = bool(os.environ.get("ROBO_MIND_CMD") or os.environ.get("ROBO_AGENT_CMD"))
    cred_dir = Path(f"/tmp/fts-{stamp}-{os.getpid()}-cred")
    creds: Path | None = None
    stop_sync = threading.Event()
    if not stub_mode and a.harness == "claude" and not a.bedrock:
        robo_live.oauth_token(600)
        creds = robo_live.write_creds(cred_dir)
        threading.Thread(target=robo_live.sync_creds, args=(cred_dir, stop_sync), daemon=True).start()

    opencode_cfg: Path | None = None
    if a.harness == "opencode":
        opencode_cfg = robo_live.write_opencode_cfg(out / ".opencode.json", a.model, a.llamacpp_url)

    real_in_box = {"claude": "/opt/bench/claude-real", "agy": "/opt/bench/agy-real", "opencode": "/opt/bench/opencode-real"}[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    warm = a.warm_mind and (not a.pantheon) and (a.harness in ("claude", "agy") or bool(os.environ.get("ROBO_MIND_CMD")))
    prompt = prepare_embody(
        work,
        a.harness,
        a.model,
        a.wake_turns,
        a.wake_every_s,
        warm_mind=warm,
        duration_min=a.duration_min,
        goal_note=a.goal_note,
        use_pantheon=a.pantheon,
        lessons=a.lessons,
    )
    (out / "prompt.txt").write_text(prompt)
    print(f"[floor-to-sprint] {tag} (seed={a.seed}, pose={a.start_pose}, shuffle={a.shuffle}, {dur_s:.0f}s live) -> {out}", flush=True)

    summary_path = out / "world_summary.json"
    traj_path = out / "trajectory.bin"
    world_cmd = [
        VENV_PY, str(HERE / "world.py"),
        "--seed", str(a.seed),
        "--duration-s", str(dur_s),
        "--start-pose", a.start_pose,
        "--shuffle" if a.shuffle else "--no-shuffle",
        "--listen", str(sock_dir / "robot.sock"),
        "--observe-listen", str(sock_dir / "observe.sock"),
        "--limbs-listen", str(sock_dir / "limbs.sock"),
        "--motors-listen", str(sock_dir / "motors.sock"),
        "--ready-file", str(out / "world.ready"),
        "--summary-out", str(summary_path),
        "--traj-out", str(traj_path),
    ]
    world = subprocess.Popen(
        world_cmd,
        cwd=str(HERE),
        stdout=subprocess.DEVNULL,
        stderr=open(out / "world.stderr", "w"),
    )
    while not (out / "world.ready").exists():
        if world.poll() is not None:
            raise RuntimeError(f"world exited before ready; see {out / 'world.stderr'}")
        time.sleep(0.01)

    if os.environ.get("ROBO_AGENT_CMD"):
        inner = ["/bin/sh", "-c", os.environ["ROBO_AGENT_CMD"] + "; exec sleep 2147483647"]
    elif a.pantheon:
        inner = pantheon.pantheon_inner_cmd(
            a.harness, a.right_model or a.model, plateau_wakes=a.plateau_wakes,
            obs_sock="/run/robot/observe.sock", retina_path="",
        )
    else:
        inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]

    agent_cmd = robo_live.bwrap_cmd(
        "embody", a.harness, work, sock_dir, shim_dir, llm_dir, creds, opencode_cfg, None, "", a.bedrock
    ) + inner
    t0 = time.perf_counter()
    t0_epoch = time.time()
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
        stop_sync.set()
        shutil.rmtree(cred_dir, ignore_errors=True)

    wall = round(time.perf_counter() - t0, 2)
    calls = shared.read_llm_log(llm_dir / "llm_calls.jsonl")
    for c in calls:
        c["t_rel_s"] = round(c["ts"] - t0_epoch, 2)
    usage = shared.sum_calls(calls)
    summ = json.loads(summary_path.read_text()) if summary_path.exists() else {"error": "no summary"}
    ev_path = work / "agent" / "home" / "events.jsonl"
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
        "mode": "floor_to_sprint_live",
        "sandbox": "bwrap",
        "arm": "embody",
        "harness": a.harness,
        "model": a.model,
        "seed": a.seed,
        "start_pose": a.start_pose,
        "shuffle": a.shuffle,
        "duration_s": dur_s,
        "llm_budget_usd": a.llm_budget_usd,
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
            "mind_sessions": len(list((work / "agent" / "runs").glob("*.mind"))),
            "events": counts,
        },
        "minutes": summ.get("minutes"),
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"  [floor-to-sprint] stage={report['stage']} max_z={report['max_com_z']}m max_x={report['max_x']}m "
        f"uptime={report['uptime_pct']}% falls={report['falls']} recoveries={report['recoveries']} "
        f"best_sprint={report['best_sprint_s']}s llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--harness", choices=["agy", "claude", "opencode"], default="agy")
    p.add_argument("--model", default="gemini-4-neon-medium")
    p.add_argument("--bedrock", action="store_true")
    p.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--pantheon", action="store_true", default=False)
    p.add_argument("--lessons", action="store_true", default=False)
    p.add_argument("--right-model", default="")
    p.add_argument("--plateau-wakes", type=int, default=3)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--start-pose", choices=["supine", "prone"], default="supine")
    p.add_argument("--shuffle", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--duration-min", type=float, default=120.0)
    p.add_argument("--goal-note", default="")
    p.add_argument("--wake-turns", type=int, default=0)
    p.add_argument("--wake-every-s", type=float, default=300.0)
    p.add_argument("--llm-budget-usd", type=float, default=40.0)
    p.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=True)
    a = p.parse_args()
    run_live(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
