#!/usr/bin/env python3
"""Live parallel A/B runner for the 29-DOF Unitree G1 blind floor-to-sprint benchmark.

Arms:
  --arm fresh : zero prior robotics metis (pure blind first-principles discovery)
  --arm metis : identical blind G1 world + distilled `view/metis` from our prior 18-DOF run

Both arms run in identical bwrap sandboxes against the exact same 500 Hz Unitree G1
world (same seed, same 29-motor & 14-marker shuffle, 6 ms command latency, BLDC
back-EMF torque-speed curve, operator slew-rate safety clamp, and 5 s fall cool-down
with hardware wear tracking — ZERO human resets).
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

VENV_PY = robo_live.VENV_PY
SELF_BIN = robo_live.SELF_BIN
EMBODY_BIN = robo_live.EMBODY_BIN
EMBODY_TREE_BIN = os.environ.get("G1_EMBODY_TREE_BIN", str(REPO / "embody"))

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

BLIND_G1_GOAL = """You have just woken up inside a dead, unknown 29-motor physical robot lying flat on the floor with all motors off.

You know NOTHING about this robot's morphology ahead of time: you do not know what kind of body it is, how its 14 tracked rigid links (`0..13`) are connected, which of its 29 rotary motors (`0..28`) drives which link, or which direction is positive. All motor and marker IDs are anonymous and shuffled.

## Real-Hardware Physics & Safety Constraints

This robot models real hardware closely:
- **6 ms transport latency**: commands take 3 ticks (6 ms at 500 Hz) to reach the actuators.
- **Operator safety slew-rate clamp**: normalized command changes are clamped to `|du| <= 0.25` per 2 ms tick.
- **Motor back-EMF torque-speed dropoff**: when driving in the same direction as joint velocity (`u * dq > 0`), available peak torque tapers linearly toward 0 as `|dq|` approaches `max_dq`.
- **Hardware fall penalty & ZERO human resets**: physics runs continuously at 500 Hz. If you fall from upright, impact wear accumulates (`task.hw.wear_pct`) and the hardware safety frame enters a **5.0-second limp inspection cool-down** (`task.hw.cooldown_s > 0`, motors forced to 0) right where you landed — there are NO human resets, so once cool-down ends you must get yourself back up. Minimize falls and wear!

## Your Two Sensory Streams (500 Hz, right-handed world frame, +Z up, gravity -Z)

1. **Stream 1 — Body IMU + Overhead Camera Markers + Contacts (`body`, passive tool `./stream_body`)**:
   - `body.imu`:
     - `pos`: `[x, y, z]` base VIO position (m)
     - `vel`: `[vx, vy, vz]` base VIO linear velocity (m/s)
     - `pelvis_q`, `pelvis_w`: lower-trunk IMU orientation quaternion `[qw,qx,qy,qz]` & world-frame gyro `[wx,wy,wz]` (rad/s)
     - `torso_q`, `torso_w`: upper-trunk IMU orientation quaternion & world-frame gyro (rad/s)
   - `body.cam_p`: 14 anonymous shuffled 3D link positions `[[x, y, z], ...]` from an overhead calibration camera (±2 mm noise; positions only — no per-limb gyros or quats)
   - `body.fn`: `[f0..f13]` floor contact normal force (N) on each of the 14 anonymous links

2. **Stream 2 — Motor Proprioception (`motors`, passive tool `./stream_motors`)**:
   For each anonymous rotary motor `j` in `0..28`:
   - `motors.q[j]`: joint angle (rad)
   - `motors.dq[j]`: joint angular velocity (rad/s)
   - `motors.u[j]`: actual post-latency, post-slew normalized command in `[-1, 1]`
   - `motors.tau[j]`: actual delivered output torque (Nm, after back-EMF)
   - `motors.max_tau[j]`: rated stall torque (Nm)
   - `motors.max_dq[j]`: no-load speed (rad/s)
   - `motors.q_min[j]`, `motors.q_max[j]`: mechanical joint limits (rad)

Both streams arrive synchronized every 2 ms on stdin of your `embody` reflexes, alongside `t`, `time_s`, `dt`, and `task`. For passive inspection without disturbing active control, run `./stream_body`, `./stream_motors`, or `./robot_observe`.

## Motor Control

Send normalized motor torque commands `{"u": [29 floats in -1..1]}` over `# resident: jsonl` (or `u.0`..`u.28` over `# resident: shm`). Commands use zero-order hold; 200 ms of silence drops motors limp.

## Progressive Mission (`task` field in telemetry)

- **Stage 0 (`stand`)**: Discover your 29-motor body from gentle probing, stand up off the floor with zero resets, and hold upright (`task.upright == true`) continuously for 3.0 seconds.
- **Stage 1 (`walk`)**: Walk upright to waypoint `(3.0, 0.0)` (within `0.55 m`).
- **Stage 2 (`obstacle_1`)**: Navigate cleanly around the solid cylindrical obstacle at `(6.0, 0.0, r=0.50 m)` to `(9.0, 0.0)`.
- **Stage 3 (`obstacle_2`)**: Navigate cleanly around the solid obstacle at `(11.5, 0.55, r=0.45 m)` to `(14.0, 0.0)`.
- **Stage 4 (`sprint`) — Autonomous Self-Coached 10 m Track Practice**:
  1. Approach behind the Start Line (`x in [14.0, 16.0]`, `|y| <= 1.3`) and pause upright until `task.sprint.state == "armed"`.
  2. Sprint across `x = 16.0` to `x = 26.0` upright inside `y in [-1.5, 1.5]` as fast as possible (`task.sprint.best_s` tracks your PR).
  3. Return behind `x = 16.0`, analyze traces, compile faster C reflexes, and keep beating your PR while keeping falls & hardware wear low!

## Workshop & `embody`

- `embody` owns the 500 Hz robot control socket; right now NO reflex is installed and all 29 motors are off.
- Any tick-rate controller MUST be `# resident: jsonl` or `# resident: shm` (compiled C via `embody pack` gives ~2–15 us/tick).
- Build layered reflexes with `# when:` guards, `expect`/`predict`, and `# fallback:`. Save verified discoveries as facts in `self`, and call `embody sleep "<note>"` whenever the body is cruising cleanly or executing long autonomous trials.
- `gcc`, `go`, and `python3` (stdlib only, no numpy) are installed in your sandbox. Do not touch anything outside your workspace except the robot streams.
"""

CRAFT_G1 = """You are a robotics scientist waking up inside an unknown real-hardware-grade 29-motor robot:
1. Safe system ID: deploy a short bounded resident probe pulsing each motor (0..28) gently while logging `body` + `motors`, then emit `wake_mind`. Reconstruct the kinematic tree, mirror pairs, axes, and end-effectors from camera markers + dual IMUs + motor specs, and save the verified body map in `self`.
2. Respect real hardware physics: account for 6 ms control latency, slew-rate clamping, back-EMF torque dropoff, and hardware fall wear/cool-down penalties. Consider building a fast local C surrogate simulator calibrated from gentle live traces so you can iterate gaits offline without racking up live falls.
3. Layer fast compiled C `# resident: shm` reflexes (`embody pack`) for get-up, balance, walking/obstacle avoidance, and sprinting, guarded by `predict`/`expect` + `# fallback:`.
4. Self-coach on the 10 m sprint track, consolidate lessons in `self`, and call `embody sleep` while autonomous runs proceed."""


CRAFT_G1_TREE = """You are a robotics scientist building a **Subsidiary Predictive Tree** inside an unknown real-hardware-grade 29-motor robot (Principle of Subsidiarity: solve problems at the most local timescale possible; escalate ONLY when a frame's bet breaks!):

1. **Safe Blind System ID first (~3–5 min)**:
   Deploy one short `# resident: jsonl` `probe.py` (with `# expect: task.com_z>-1` `# within: 10s` or `# hold: always` `# for: 2s` and `# fallback: motor_safe`) pulsing each motor gently while logging `body` + `motors`, emit `wake_mind`, and retire `probe` (`# when: never`). Save the verified 29-motor + 14-marker map in `self` (`fact.learned`).

2. **Build a Composable 3-Layer Subsidiary Tree — DO NOT copy-paste raw motor PD into monolithic files!**
   - **Layer 2 (`# owns: tactic`, `# every: 50` = 10 Hz, long-horizon bets 2s–15s)**:
     Decides *what* the robot is doing (`tactic.mode`: 0=getup, 1=stand, 2=walk, 3=arm, 4=sprint; `tactic.vx`, `tactic.vy`, `tactic.yaw`).
     Places meaningful second-scale bets (`# expect: task.upright` `# within: 12s` for getup; `# expect: task.dist_m<@0-0.25` `# within: 4s` for walk; `# expect: task.sprint.state=cooldown` `# within: 15s` for sprint).
     Because its horizon is `>= 1s`, breaking a tactical bet creates **high escalation signal** and wakes the Mind!
   - **Layer 1 (`# owns: gait`, `# after: tactic`, `# every: 2` or `5` = 100–250 Hz, medium-horizon bets 250ms–1s)**:
     Reads `tactic.*`, runs the phase / keyframe / capture-point generator, and emits desired joint targets & posture (`gait.q.0`..`gait.q.28`, `gait.kp`, `gait.kd`, `gait.phase` — dotted `shm` outputs automatically expand so lower layers read `gait.q.0` directly!).
     Places phase-level bets (`# hold: task.upright` `# for: 500ms`, `# fallback: gait_brace`). If a stride stumbles, `gait` falls back locally to `gait_brace` to save balance WITHOUT immediately waking the Mind!
   - **Layer 0 (`# owns: world`, `# after: gait`, 500 Hz `2 us` C `# resident: shm`, micro-horizon bets 20–50ms)**:
     **Written ONCE and reused by every skill (`getup`, `stand`, `walk`, `sprint`)!** Reads `gait.q.0..28`, `gait.kp`, `gait.kd` and computes latency-aware, back-EMF-aware PD + damping torques `u.0..u.28`.
     Places tight local tracking/safety bets (`# hold: task.hw.cooldown_s=0` `# for: 40ms` or `predict.expect.*`, `# fallback: motor_safe`). A single 20 ms motor glitch triggers `motor_safe` locally with tiny signal (Mind stays asleep; `gait` tries to keep the stride alive!).

3. **Required Bets & Ledger Discipline (`require_bets: true`)**:
   `embody apply` enforces that every active non-fallback reflex carries a falsifiable bet (`# expect:` + `# within:`, `# hold:` + `# for:`, or `predict.expect.*`). Check `self view ledger` on every wake — improve whichever layer has misses or chronic local fallbacks!

4. **Real Hardware Physics & Sim-Before-Live**:
   Respect 6 ms command latency, slew-rate clamps, BLDC back-EMF dropoff, and 5 s fall cool-down/wear. Calibrate a fast local C surrogate simulator from gentle live traces if helpful, keep `self` facts crisp, and call `embody sleep "<handoff>"` after landing each milestone so surprise wakes & fresh contexts drive evolution."""


VISION_STREAM_NOTE = """
3. **Stream 3 — External Tracking Camera (`state.retina`, passive tool `./snap.py`)**:
   - Live 480x360 top-down RGB24 framebuffer in shared memory at `state.retina` (`/run/robot/retina.bin`), updated at 15 Hz (`state.w`, `state.h`, `state.seq`).
   - Shared memory layout (see `retina.h` in your workspace): 64-byte header (`uint32 magic=0x41544552`, `uint32 version=1`, `uint64 seq`, `uint32 width`, `uint32 height`, `uint32 channels=3`, `uint32 reserved`, `uint64 t_ms`, `uint8 pad[24]`) followed by `480*360*3` RGB24 bytes.
   - Passive snapshot tool: `./snap.py snap.jpg` (current frame), `./snap.py --strip 4 --interval 0.35 strip.jpg` (2x2 filmstrip + motion MAD), `./snap.py --raw frame.rgb` (raw RGB24 bytes). Saved images can be opened with your file-reading tool.
"""


def prepare_embody(
    work: Path,
    arm: str,
    harness: str,
    model: str,
    wake_turns: int,
    wake_every_s: float,
    warm_mind: bool,
    duration_min: float,
    goal_note: str = "",
    mind_timeout_m: int = 120,
    vision: bool = False,
    use_pantheon: bool = False,
    lessons: bool = False,
    lejepa: bool = False,
) -> str:
    agent = work / "agent"
    (agent / "work").mkdir(parents=True, exist_ok=True)
    shared.write_exec(agent / "world", (BENCH / "robo" / "start" / "agent_world.py").read_text())
    shared.write_exec(agent / "work" / "robot_observe", STREAM_BRIDGE.format(sock="/run/robot/observe.sock"))
    shared.write_exec(agent / "work" / "stream_body", STREAM_BRIDGE.format(sock="/run/robot/body.sock"))
    shared.write_exec(agent / "work" / "stream_motors", STREAM_BRIDGE.format(sock="/run/robot/motors.sock"))
    if vision:
        (agent / "work" / "retina.h").write_text((HERE / "retina.h").read_text())
        shared.write_exec(agent / "work" / "snap.py", (HERE / "snap.py").read_text())
    if not use_pantheon:
        shared.write_exec(agent / "mind", robo_live._embody_mind_script(harness, model, wake_turns, warm_mind=warm_mind))

    goal = BLIND_G1_GOAL
    if vision:
        goal = goal.replace("## Your Two Sensory Streams", "## Your Sensory Streams", 1)
        goal = goal.replace(
            "\nBoth streams arrive synchronized every 2 ms",
            VISION_STREAM_NOTE + "\nThe body and motor streams arrive synchronized every 2 ms",
            1,
        )
    if use_pantheon:
        goal += "\n" + pantheon.LEFT_HEMISPHERE_ROLE.strip() + "\n"
    if goal_note.strip():
        goal += "\n" + goal_note.strip() + "\n"

    env = dict(os.environ, SELF_HOME=str(agent / "home"))
    intent_ev = json.dumps({
        "name": "intent.declared",
        "payload": {
            "name": "goal",
            "summary": "Discover your unknown 29-motor body under real-hardware latency/back-EMF/wear constraints, stand up with zero resets, walk around obstacles, and self-coach a 10m sprint PR",
            "description": goal.strip(),
        },
    }) + "\n"
    subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)

    if use_pantheon:
        contract = (
            "- Blind 500 Hz 29-DOF Unitree G1 (33.34 kg, shuffled motor/marker IDs, 6ms DDS latency, BLDC back-EMF torque-speed dropoff, slew-rate clamp 0.25/tick, hardware wear, 5s fall cooldown, zero resets).\n"
            "- Act via JSONL {\"u\": [29 floats in -1..1]} or compiled C shm u.0..u.28; optional 480x360 RETA v1 retina at /run/robot/retina.bin.\n"
            "- Stages: stand (height >= 0.72m upright) -> walk -> obstacles -> 10m sprint PR."
        )
        pantheon.install_pantheon_files(
            agent, SELF_BIN, harness, model, wake_turns, hardware_contract=contract,
            lessons=lessons, vision=vision, lejepa=lejepa,
        )
    else:
        if lessons:
            for lp in (
                REPO / "lessons" / "dual_stack_evo" / "dual-stack-evo-slot.json",
                REPO / "lessons" / "vision" / "visual-cortex-primitives.json",
            ):
                if lp.exists():
                    subprocess.run([SELF_BIN, "learn", "-"], input=lp.read_text(), text=True, env=env, check=True, capture_output=True)
        if lejepa:
            pantheon.install_lejepa_toolkit(agent, SELF_BIN, learn_lesson=True)

    if arm != "fresh-tree":
        craft_body = CRAFT_G1_TREE if arm == "tree" else CRAFT_G1
        craft_script = f"#!/bin/sh\ncat <<'EOF'\n{craft_body}\nEOF\n"
        subprocess.run(
            [SELF_BIN, "make", "view", "craft", "how this agent discovers its unknown 29-motor body and evolves from floor to sprint (yours to refine)", "--brief"],
            input=craft_script, text=True, env=env, check=True, capture_output=True,
        )

    if arm in ("metis", "tree"):
        metis_text = (HERE / "metis.md").read_text().strip()
        metis_script = f"#!/bin/sh\ncat <<'EOF'\n{metis_text}\nEOF\n"
        subprocess.run(
            [SELF_BIN, "make", "view", "metis", "distilled robotics & embody metis inherited from an earlier blind floor-to-sprint robot", "--brief"],
            input=metis_script, text=True, env=env, check=True, capture_output=True,
        )

    warm_timeout_m = max(120, int(round(duration_min)))
    limits = {
        "stall": 500,
        "mind_timeout": f"{warm_timeout_m}m" if warm_mind else f"{max(10, int(mind_timeout_m))}m",
        "mind_per_day": 600,
        "retries": 2,
        "wait_on_empty": False,
        "warm_mind": bool(warm_mind),
    }
    if arm in ("tree", "fresh-tree") or use_pantheon:
        limits["require_bets"] = True
        limits["surprise"] = 3.0
        limits["mind_signal"] = 8.0
    if wake_every_s > 0:
        limits["wake_every"] = f"{max(1, int(round(wake_every_s)))}s"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")

    boot_extra = ""
    if arm == "metis":
        boot_extra = " Read your inherited `view/metis` before designing your probe and reflexes."
    elif arm == "tree":
        boot_extra = " Read `view/embody`, `view/craft`, and `view/metis` carefully: build a 3-layer Subsidiary Predictive Tree (`# owns: tactic` -> `# owns: gait` -> `# owns: world`) with required falsifiable bets and local fallbacks."
    if lejepa:
        boot_extra += pantheon.LEJEPA_BOOT_NOTE
    streams_phrase = "sensory streams" if vision else "two sensory streams"
    (agent / "boot_wake").write_text(
        f"initial boot: you have woken up blind inside a dead 29-motor, 14-marker robot lying flat on the floor with all motors off and no reflexes installed; inspect your {streams_phrase}, probe safely to discover your body, and begin Stage 0 (stand).{boot_extra}\n"
    )
    return goal


def run_live(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_s = a.duration_min * 60.0
    extra_tag = f"-{os.environ['G1_TAG']}" if os.environ.get("G1_TAG") else ""
    ptag = "-pantheon" if a.pantheon else ""
    wtag = "-lejepa" if a.lejepa else ""
    tag = f"{stamp}-g1-{a.duration_min:.0f}m-{a.arm}{ptag}{wtag}{extra_tag}-{a.harness}-{a.model.replace('/', '_').replace('#', '_')}"
    out = HERE / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(f"/tmp/g1-{a.arm}-{stamp}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)

    stub_mode = bool(os.environ.get("ROBO_MIND_CMD") or os.environ.get("ROBO_AGENT_CMD"))
    cred_dir = Path(f"/tmp/g1-{a.arm}-{stamp}-{os.getpid()}-cred")
    creds: Path | None = None
    aws_creds_dir: Path | None = None
    bedrock_proxy = None
    stop_sync = threading.Event()
    if not stub_mode and a.harness == "claude" and not a.bedrock:
        robo_live.oauth_token(600)
        creds = robo_live.write_creds(cred_dir)
        threading.Thread(target=robo_live.sync_creds, args=(cred_dir, stop_sync), daemon=True).start()
    elif not stub_mode and a.harness == "opencode" and a.bedrock:
        aws_creds_dir = robo_live.write_aws_creds(cred_dir, profile=a.bedrock_profile)
        threading.Thread(
            target=robo_live.sync_aws_creds,
            args=(cred_dir, stop_sync, a.bedrock_profile, 300.0),
            daemon=True,
        ).start()
        if a.no_internet:
            bedrock_proxy = robo_live.start_bedrock_proxy(
                sock_dir / "bedrock.sock",
                region=a.bedrock_region,
                log_path=out / "bedrock_proxy.jsonl",
            )

    opencode_cfg: Path | None = None
    if a.harness == "opencode":
        opencode_cfg = robo_live.write_opencode_cfg(
            out / ".opencode.json",
            a.model,
            a.llamacpp_url,
            output_tokens=a.opencode_output_tokens,
            bedrock=a.bedrock,
            bedrock_region=a.bedrock_region,
            no_internet=a.no_internet,
        )

    real_in_box = {"claude": "/opt/bench/claude-real", "agy": "/opt/bench/agy-real", "opencode": "/opt/bench/opencode-real"}[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    warm = a.warm_mind and (not a.pantheon) and (a.harness in ("claude", "agy") or bool(os.environ.get("ROBO_MIND_CMD")))
    prompt = prepare_embody(
        work,
        a.arm,
        a.harness,
        a.model,
        a.wake_turns,
        a.wake_every_s,
        warm_mind=warm,
        duration_min=a.duration_min,
        goal_note=a.goal_note,
        mind_timeout_m=a.mind_timeout_m,
        vision=a.vision,
        use_pantheon=a.pantheon,
        lessons=a.lessons,
        lejepa=a.lejepa,
    )
    (out / "prompt.txt").write_text(prompt)
    print(f"[unitree-g1/{a.arm}] {tag} (seed={a.seed}, pose={a.start_pose}, shuffle={a.shuffle}, vision={a.vision}, {dur_s:.0f}s live) -> {out}", flush=True)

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
        "--body-listen", str(sock_dir / "body.sock"),
        "--motors-listen", str(sock_dir / "motors.sock"),
        "--ready-file", str(out / "world.ready"),
        "--summary-out", str(summary_path),
        "--traj-out", str(traj_path),
    ]
    world_env = dict(os.environ)
    if a.vision:
        world_env.setdefault("MUJOCO_GL", "egl")
        world_cmd += [
            "--retina", str(sock_dir / "retina.bin"),
            "--retina-state-path", "/run/robot/retina.bin",
            "--retina-w", "480",
            "--retina-h", "360",
            "--retina-hz", "15",
        ]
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
        time.sleep(0.01)

    if os.environ.get("ROBO_AGENT_CMD"):
        inner = ["/bin/sh", "-c", os.environ["ROBO_AGENT_CMD"] + "; exec sleep 2147483647"]
    elif a.pantheon:
        inner = pantheon.pantheon_inner_cmd(
            a.harness, a.right_model or a.model, plateau_wakes=a.plateau_wakes,
            obs_sock="/run/robot/observe.sock", retina_path="/run/robot/retina.bin" if a.vision else "",
        )
    else:
        inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]

    prev_bin = robo_live.EMBODY_BIN
    robo_live.EMBODY_BIN = EMBODY_BIN
    try:
        agent_cmd = robo_live.bwrap_cmd(
            "embody", a.harness, work, sock_dir, shim_dir, llm_dir, creds, opencode_cfg, None, "", a.bedrock,
            no_internet=a.no_internet, aws_creds_dir=aws_creds_dir, bedrock_region=a.bedrock_region,
        ) + inner
    finally:
        robo_live.EMBODY_BIN = prev_bin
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
        if bedrock_proxy is not None:
            try:
                bedrock_proxy.close()
            except OSError:
                pass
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
        "mode": "unitree_g1_live",
        "robot": "unitree_g1_29dof",
        "arm": a.arm,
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
            "mind_sessions": len(list((work / "agent" / "runs").glob("*.mind"))),
            "events": counts,
        },
        "minutes": summ.get("minutes"),
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"  [unitree-g1/{a.arm}] stage={report['stage']} max_z={report['max_com_z']}m max_x={report['max_x']}m "
        f"uptime={report['uptime_pct']}% falls={report['falls']} rec={report['recoveries']} wear={report['wear_pct']}% "
        f"best_sprint={report['best_sprint_s']}s llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=["fresh", "metis", "tree", "fresh-tree"], required=True)
    p.add_argument("--harness", choices=["agy", "claude", "opencode"], default="agy")
    p.add_argument("--model", default="gemini-4-neon-medium")
    p.add_argument("--bedrock", action="store_true")
    p.add_argument("--bedrock-profile", default="services")
    p.add_argument("--bedrock-region", default="eu-west-3")
    p.add_argument("--no-internet", action="store_true", help="Isolate sandbox with bwrap --unshare-net; only Bedrock API via host proxy")
    p.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--start-pose", choices=["supine", "prone"], default="supine")
    p.add_argument("--shuffle", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--duration-min", type=float, default=360.0)
    p.add_argument("--goal-note", default="")
    p.add_argument("--wake-turns", type=int, default=0)
    p.add_argument("--wake-every-s", type=float, default=300.0)
    p.add_argument("--mind-timeout-m", type=int, default=120)
    p.add_argument("--opencode-output-tokens", type=int, default=8192)
    p.add_argument("--llm-budget-usd", type=float, default=100.0)
    p.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--vision", action="store_true", help="Expose 15 Hz 480x360 tracking camera SHM retina + ./snap.py")
    p.add_argument("--pantheon", action="store_true", default=False)
    p.add_argument("--lessons", action="store_true", default=False)
    p.add_argument("--lejepa", action="store_true", default=False, help="Include LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor lesson & C99/ctypes toolkit")
    p.add_argument("--right-model", default="")
    p.add_argument("--plateau-wakes", type=int, default=3)
    a = p.parse_args()
    run_live(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
