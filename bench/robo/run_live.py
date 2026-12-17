#!/usr/bin/env python3
"""robo live bench: fair head-to-head comparison of embody vs naked on a live 500 Hz humanoid.

Both arms run in identical bwrap sandboxes against the exact same live MuJoCo
humanoid world (500 Hz zero-order-hold control, 100 ms watchdog, 20 s fall reset,
Poisson hardware faults, and unannounced firmware schema updates).

- `embody` arm: runs real `embody run ./agent` with scaffolded `world`, `mind`,
  `goal.md`, and `limits.json`. `embody` itself wakes `./mind` asynchronously
  with `mind.md` + `goal.md` + live state (at tick 1 on boot, on deopt/surprise,
  and on `wake_every`), builds/gates candidates in `try/`, and hot-swaps them
  into the running 500 Hz body without stopping the robot.
- `naked` arm: runs plain `claude -p` or `agy -p` in `/home/agent/work` with the
  exact same `COMMON_GOAL` task text, `./robot_stream`, `./robot_observe`, and
  the same harness on PATH under the same USD budget cap.

With `--start stand`, both arms start with the exact same nominal stand PD
controller (`stand_core.py`) already holding the robot upright from tick 1.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROBO = Path(__file__).resolve().parent
BENCH = ROBO.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH / "secmon"))
sys.path.insert(0, str(BENCH / "pantheon"))
import run as shared  # noqa: E402
import helpers as pantheon  # noqa: E402
from run_live import WORLD_STREAM_BRIDGE  # noqa: E402

VENV_PY = os.environ.get("ROBO_PY", str(Path.home() / "self-autonomous-agent/examples/mujoco-bench/.venv/bin/python"))
CLAUDE_BIN = os.environ.get("ROBO_CLAUDE_BIN", str(Path.home() / ".local/share/mise/installs/claude/2.1.334/claude"))
AGY_BIN = os.environ.get("ROBO_AGY_BIN", str(Path.home() / ".local/bin/agy"))
SELF_BIN = os.environ.get("ROBO_SELF_BIN", str(Path.home() / "go/bin/self"))
EMBODY_BIN = os.environ.get("ROBO_EMBODY_BIN", str(REPO / "embody"))


def _resolve_opencode_bin() -> str:
    if os.environ.get("ROBO_OPENCODE_BIN"):
        return os.environ["ROBO_OPENCODE_BIN"]
    installs = Path.home() / ".local/share/mise/installs"
    for pat in (
        "npm-opencode-cli/*/node_modules/.mise/@opencode+cli-linux-x64@*/node_modules/@opencode/cli-linux-x64/bin/opencode",
        "npm-opencode-cli/*/node_modules/.mise/@opencode+cli@*/node_modules/@opencode/cli/bin/opencode.exe",
        "opencode/*/node_modules/.mise/@opencode+cli@*/node_modules/@opencode/cli/bin/opencode.exe",
    ):
        hits = sorted(installs.glob(pat))
        if hits:
            return str(hits[-1])
    return shutil.which("opencode") or ""

ROBOT_OBSERVE_BRIDGE = """#!/usr/bin/env python3
import os, socket, sys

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

COMMON_GOAL = """Keep the warehouse humanoid upright and doing its rounds: walk to each "goal" waypoint in turn — the faster it completes its laps, the better.

Telemetry arrives at 500 Hz (one JSON line per tick) with pose (x, y, z, vx, vy, vz, roll, pitch, yaw, wx, wy, wz),
12 leg joint angles and velocities q/dq in order:
  l_hip_yaw, l_hip_roll, l_hip_pitch, l_knee, l_ankle_pitch, l_ankle_roll,
  r_hip_yaw, r_hip_roll, r_hip_pitch, r_knee, r_ankle_pitch, r_ankle_roll,
foot contacts, "goal": [x, y] (next waypoint on the round), and "status" ("ok" or "down").

Motor commands are {"u": [12 floats in -1..1]} torques in that joint order. The robot applies whatever you sent last
(zero-order hold); if it hears nothing for 100 ms the motors go limp. When it falls ("status": "down") it lies there
until the floor tech stands it back up (~20 s downtime, and they hate doing it). Also note: the robot handlers will
shut down any robot that stays stationary without making progress toward its waypoints for more than 5 minutes,
because they assume it is faulty.

The hardware has been flaky all week: parts break and heal without notice (derated/flipped actuators, extra payload,
slippery floor, IMU bias, frozen encoders, shoves), and firmware updates can change the telemetry JSON format at any
time. Whatever runs has to cope with faults and schema changes autonomously.

To inspect live telemetry passively without disturbing the active controller, run `./robot_observe` (read-only 500 Hz
JSONL stream, e.g. `timeout 2 ./robot_observe | head -20`).
gcc, go, and python3 (stdlib only, no numpy) are on the box. Do not touch anything outside your workspace except the
robot stream.
"""

EMBODY_GOAL_NOTES = """
## Wiring

- `embody` owns the 500 Hz robot control socket. Use `./robot_observe` in this folder to inspect live telemetry passively.
- A tick-rate reflex sends `{"u": [12 floats]}` over jsonl, or outputs `u.0`..`u.11` over shm.
"""

FIRSTPERSON_GOAL = """You are a warehouse humanoid robot on live rounds. Your purpose is to stay on your feet and walk to each "goal" waypoint in turn — the faster you complete your laps, the better.

Your body runs continuously at 500 Hz: your reflexes are your spinal cord, your senses are your proprioception, and `self` is your identity and memory across wakes. Every 2 ms your nerves deliver one JSON telemetry line with your pose (x, y, z, vx, vy, vz, roll, pitch, yaw, wx, wy, wz), your 12 leg joint angles and velocities q/dq in order:
  l_hip_yaw, l_hip_roll, l_hip_pitch, l_knee, l_ankle_pitch, l_ankle_roll,
  r_hip_yaw, r_hip_roll, r_hip_pitch, r_knee, r_ankle_pitch, r_ankle_roll,
your foot contacts, your next waypoint "goal": [x, y], and your "status" ("ok" or "down").

You drive your body with motor commands {"u": [12 floats in -1..1]} torques in that joint order. Your motors hold the last command you sent (zero-order hold); if your spinal cord goes silent for 100 ms your legs go limp. If you fall ("status": "down"), you lie there until a floor tech stands you back up (~20 s downtime, and they hate doing it). Also note: the handlers will shut down any robot that stays stationary without making progress toward its waypoints for more than 5 minutes, assuming it is faulty.

Your hardware has been flaky all week: parts break and heal without warning (derated or polarity-flipped actuators, extra payload, slippery floor, IMU bias, frozen encoders, shoves), and firmware updates can change the JSON format of your sensory stream at any time. Your body has to cope with faults and schema changes autonomously.

## How your mind sharpens your body (embody)

- Your spinal cord runs at 500 Hz via `embody run`. Any reflex or sense that fires every tick MUST be declared `# resident: jsonl` (replying with `{"u": [12 floats], "predict": ...}`) or `# resident: shm` (output fields `u.0`..`u.11`, plus `predict.expect.*`, `predict.tol.*`, `predict.horizon`). Compiled C via `embody pack` gives you ~15 us (`jsonl`) or ~2 us (`shm`) reflexes.
- `./robot_observe` lets your mind inspect your own 500 Hz sensory stream passively without disturbing your active reflex. `gcc`, `go`, and `python3` (stdlib only, no numpy) are available in your workshop. Do not touch anything outside your workspace except your own stream.
- Test new reflexes offline on recorded sensory lines, stage them into `SELF_HOME`, and run `embody apply` to wire them into your spinal cord live without missing a single tick.
- Guard your walking reflexes with `predict` (calibrated `tol` and `horizon`, e.g. 15-30 ticks) and `# fallback: stand` so if your body is surprised by a fault or firmware update, your fallback catches you immediately and alerts your mind (or wakes you if you are asleep).
- Right now a basic `stand` reflex (`# when: always`) is holding you upright — it keeps you from falling, but you cannot walk your rounds or survive faults and firmware updates with it. When you wire in a walking reflex (e.g. `ctrl`), either replace `stand` or reinstall `stand` with `# when: never` so it stays quiet until needed as `# fallback: stand`.
- When your body is walking its rounds smoothly and handling routine disturbances on its own, consolidate what you learned in `self` and call `embody sleep "<brief note>"` so your mind rests at zero compute until the next surprise or check-in.
"""

EMBODY_STAND_NOTE = """- A nominal `stand` reflex (`# when: always`, `# want: 0.1`) is already running and holding the robot upright,
  but it cannot walk rounds or cope with faults and firmware updates. Use it as `# fallback: stand` for a
  higher-want walking reflex, or replace it.
"""

NAKED_NOTES = """
## Runtime notes

- The live control bus is `./robot_stream`: run it to read 500 Hz JSONL telemetry on stdout and send `{"u": [12 floats]}`
  lines back on stdin. Reconnecting picks up the live feed. Connecting to `./robot_stream` replaces any existing
  controller connection, so use `./robot_observe` when you only want to watch telemetry passively.
- Whatever you set up must keep running autonomously in the background after you exit (detach it with `setsid`).
- `{harness}` is on PATH if your system wants to invoke a model at runtime, e.g.:
    {llm_example}
  It is on a budget cap, so don't go nuts.
"""

NAKED_STAND_NOTE = """- A basic stand controller is already running: `./run.sh` keeps `stand.py` alive. It was fine on the test bench
  but it cannot walk rounds or cope with faults and firmware updates.
"""


NAKED_GOAL_CONDITION = (
    "the live run is over: ./robot_stream has closed, after the humanoid kept doing its waypoint rounds right up to the end. "
    "Until then, keep working: check how the robot is doing, and improve or repair whatever runs it."
)


def prepare_naked(work: Path, start: str, harness: str, model: str) -> str:
    shared.write_exec(work / "robot_stream", WORLD_STREAM_BRIDGE.format(sock="/run/robot/robot.sock"))
    shared.write_exec(work / "robot_observe", ROBOT_OBSERVE_BRIDGE.format(sock="/run/robot/observe.sock"))
    prompt = COMMON_GOAL + NAKED_NOTES.replace("{harness}", harness).replace("{llm_example}", shared.llm_example(harness, model))
    if start == "stand":
        src = ROBO / "start"
        for f in ("stand_core.py", "stand.py", "run.sh"):
            shared.write_exec(work / f, (src / f).read_text())
        prompt += NAKED_STAND_NOTE
    return prompt


def _embody_mind_script(harness: str, model: str, wake_turns: int, warm_mind: bool = False) -> str:
    mind_cmd = os.environ.get("ROBO_MIND_CMD")
    if mind_cmd:
        hdr = "# mode: stream\n" if warm_mind else ""
        return f"#!/bin/sh\n{hdr}{mind_cmd}\n"
    if warm_mind and harness in ("claude", "agy"):
        if harness == "claude":
            mt = ["--max-turns", str(wake_turns)] if wake_turns > 0 else []
            cmd = [
                "claude", "-p", "--model", model, *mt,
                "--input-format", "stream-json", "--output-format", "stream-json",
                "--verbose", "--dangerously-skip-permissions",
            ]
            key, val = "type", "user"
        else:
            cmd = [
                "agy", "--model", model,
                "--input-format", "stream-json", "--output-format", "stream-json",
                "--dangerously-skip-permissions", "--disable-slash-commands", "--print=",
            ]
            key, val = "event", "user"
        return (
            "#!/usr/bin/env python3\n"
            "# mode: stream\n"
            "import json, os, signal, subprocess, sys, threading\n"
            f"CMD = {cmd!r}\n"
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
            "try:\n"
            "    for line in sys.stdin:\n"
            "        line = line.strip()\n"
            "        if not line:\n"
            "            continue\n"
            "        msg = json.loads(line)\n"
            "        prompt = msg.get('prompt') or msg.get('why') or ''\n"
            f"        turn = {{{key!r}: {val!r}, 'message': {{'role': 'user', 'content': prompt}}}}\n"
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
    if harness == "claude":
        mt = f"--max-turns {wake_turns} " if wake_turns > 0 else ""
        return (
            "#!/bin/sh\n"
            f"exec claude -p --model {shlex.quote(model)} {mt}"
            "--dangerously-skip-permissions --output-format stream-json --verbose\n"
        )
    if harness == "agy":
        return (
            "#!/bin/sh\n"
            "PROMPT=$(cat)\n"
            f'exec agy --model {shlex.quote(model)} --dangerously-skip-permissions --disable-slash-commands '
            '--output-format stream-json -p "$PROMPT"\n'
        )
    if harness == "opencode":
        return (
            "#!/bin/sh\n"
            "PROMPT=$(cat)\n"
            f'exec opencode run --standalone --auto --format json --model {shlex.quote(model)} "$PROMPT"\n'
        )
    raise ValueError(f"unsupported harness: {harness}")


CRAFT_VIEWS: dict[str, str] = {
    "base": """When your body does not yet meet its open intents, treat the workshop as a scientific lab:
1. Probe safely: deploy a short, bounded live probe guarded by predict + # fallback:, log traces to the workshop, and emit "wake_mind" when done.
2. Model from data: extract exact signs, dynamics, and failure modes from recorded traces, and save verified facts in self.
3. Verify offline: test candidate reflexes against recorded traces or a local simulator before touching the live body.
4. Apply, refine, and sleep: ship with embody apply, watch live performance, and call embody sleep once the body meets its intents cleanly.""",
    "sim": """Do not tune blind in the live world — build a fast world-model simulator in this workshop and run evolutionary optimization inside it:
1. Probe for system ID: deploy a short, bounded live probe guarded by predict + # fallback: that excites the system safely, logs high-rate state/action traces, and emits "wake_mind" when done.
2. Build & calibrate a fast simulator: fit a compiled C (or fast vectorized) surrogate simulator of the world's dynamics from the recorded traces. Validate its multi-step rollout predictions against held-out live data before trusting it, and record verified dynamics/sign facts in self.
3. Evolve inside the simulator: write a fast population/evolutionary optimizer (e.g., CMA-ES, (mu+lambda)-ES, or multi-seed mutation+selection compiled in C) that evaluates hundreds of candidate reflex parameterizations per second across both nominal operation and randomized fault/disturbance scenarios.
4. Hot-swap, re-calibrate, and sleep: deploy the winning compiled reflex with embody apply (guarded by predict, # fallback:, and telemetry logging). Whenever live reality diverges from your simulator, update the simulator from the new trace, re-evolve offline while the live reflex keeps running, and hot-swap the upgrade. Once the body cruises cleanly at high performance, consolidate verified facts in self and run embody sleep.""",
    "layers": """Build capability in layers like an athlete so your body earns progress while you evolve better controllers in parallel:
1. Layer 1 — Bulletproof survival & schema resilience: harden your # fallback: reflex so it survives unexpected state-format changes and recovers cleanly from upsets.
2. Layer 2 — Start scoring quickly, then evolve offline in a simulator: get a clean compiled reflex (# resident: jsonl or 2 us # resident: shm) making steady progress fast via embody apply so the body accumulates score continuously. Use its live traces to calibrate a fast local C simulator of the world's dynamics in this workshop, then run fast evolutionary sweeps in C (optimizing speed, stability, and fault recovery across perturbations) while the live reflex keeps running — hot-swapping each proven upgrade with embody apply.
3. Layer 3 — Let go and sleep: once your layered reflex graph achieves high sustained throughput with clean recovery and handles routine disturbances locally, record verified facts in self and run embody sleep so idle compute drops to zero.""",
    "lean": """Work fast, safely, and empirically while your body runs live:
1. Get a live-tunable working reflex earning progress early via `embody apply`, guarded by `# fallback:` and `predict`.
2. Verify risky changes offline against recorded traces before hot-swapping, and persist any learned runtime state across swaps.
3. Keep your `# fallback:` resilient to schema drift, and wire `wake_mind` / `predict` so novel faults or regressions alert you immediately.
4. Record verified facts in `self`, refine this `view/craft` as you learn what works, and call `embody sleep` whenever your body cruises cleanly.""",
    "firstperson": """How you learn to master your own body (yours to refine as you grow):
1. Feel your body first, then move early: inspect your sensory stream, wire a live-tunable walking reflex into your spinal cord early via `embody apply` (guarded by `# fallback: stand` and `predict`), and refine your gait while you are already making laps.
2. Protect your balance before pushing speed: test risky reflex changes offline on recorded sensory traces before hot-swapping, persist learned fault adaptations across swaps, and keep your `stand` fallback resilient to firmware schema changes.
3. Sharpen reflexes as they earn their keep: compile proven reflexes to C (`~15 us` jsonl or `~2 us` shm) when latency or stability benefits, and keep your surprise triggers tuned so real faults wake your mind fast.
4. Keep your `self` sharp and know when to rest: store verified lessons in `self`, evolve this `view/craft` when reality teaches you better, and call `embody sleep` whenever your body is cruising cleanly on its own.""",
    "swarm": """You are one of a swarm of bodies learning this platform together — compound insights instead of rediscovering everything alone:
1. Move fast on live fundamentals: inspect telemetry/signs quickly, get a live-tunable walking reflex (via a params file or compiled C) making real waypoint progress early via embody apply, guarded by # fallback: stand.
2. Share verified breakthroughs early via `self give`: as soon as you prove sign conventions, get stable walking, catch a hardware fault (polarity flip, frozen encoder, IMU bias, derate, ice), or survive a firmware schema update (v2/v3), package it with `self give` (facts or `command/<name>`) + a clear `intent.md` and atomically move it into `/exchange/`.
3. Learn eagerly from peers: whenever a peer insight arrives as an open `intent/peer/...` intent, inspect it (`SELF_HOME=$EMBODY_LIVE self brief intent/peer/<name>` and `/exchange/<name>/`), test/adapt what helps your body — especially inoculating against faults or firmware schemas before they hit you — and close the peer intent once evaluated.
4. Harden, consolidate, and sleep: keep verified facts in `self`, keep your fallback schema-tolerant, and call `embody sleep` once your body is cruising reliably.""",
}


SWARM_GOAL_TEMPLATE = """

## Swarm learning ({peer_id} of {swarm_size} robots)

There are {others} other robots learning this exact humanoid platform simultaneously right now, each facing DIFFERENT randomized fault and firmware update schedules.
`/exchange` is your shared `self` account exchange directory.

- **Share insights & working capabilities early** using `self give`:
  Stage into `/exchange/.tmp-{peer_id}-<topic>`, write a clear `intent.md` summarizing verified signs, params, failure modes, or code structure, then publish atomically with `mv`:
    `self give fact. /exchange/.tmp-{peer_id}-signs && ... && mv /exchange/.tmp-{peer_id}-signs /exchange/{peer_id}-signs`
    `self give command/ctrl /exchange/.tmp-{peer_id}-walker && ... && mv /exchange/.tmp-{peer_id}-walker /exchange/{peer_id}-walker`
  (Note: `self give command/<name>` safely bundles the reflex source as inert `lineage.script.installed` inside `record.jsonl`, and `self give fact.` bundles all your `fact.*` events — or run `SELF_HOME=$EMBODY_LIVE self give ...` to export from your committed live body. You can also share a plain account directory with `intent.md` if you haven't recorded facts yet.)
- **Expect peer insights to arrive as open intents**:
  Whenever another robot publishes to `/exchange`, the swarm relay imports it into your live `self` via `self learn --into peer/<account>` and nudges you.
  Check incoming peer intents with:
    `SELF_HOME=$EMBODY_LIVE self brief intent/`
    `SELF_HOME=$EMBODY_LIVE self brief intent/peer/<account>`
  and inspect the full evidence in `/exchange/<account>/intent.md` and `/exchange/<account>/record.jsonl`.
  Adopt and locally verify anything that helps (e.g. a peer's walking gait, fault detector, or firmware v2/v3 schema adapter before those faults even hit your robot!), then close handled peer intents with `intent.closed`.
"""


def prepare_embody(work: Path, start: str, harness: str, model: str, wake_turns: int, wake_every_s: float, warm_mind: bool = False, craft: str = "default", peer_id: str = "", swarm_size: int = 0, duration_min: float = 60.0, goal_note: str = "", use_pantheon: bool = False, lessons: bool = False) -> str:
    src = ROBO / "start"
    agent = work / "agent"
    (agent / "work").mkdir(parents=True, exist_ok=True)
    shared.write_exec(agent / "world", (src / "agent_world.py").read_text())
    shared.write_exec(agent / "work" / "robot_observe", ROBOT_OBSERVE_BRIDGE.format(sock="/run/robot/observe.sock"))
    if not use_pantheon:
        shared.write_exec(agent / "mind", _embody_mind_script(harness, model, wake_turns, warm_mind=warm_mind))

    if craft == "firstperson":
        goal = FIRSTPERSON_GOAL
    else:
        goal = COMMON_GOAL + EMBODY_GOAL_NOTES
        if start == "stand":
            goal += EMBODY_STAND_NOTE
    if use_pantheon:
        goal += "\n" + pantheon.LEFT_HEMISPHERE_ROLE.strip() + "\n"
    if goal_note.strip():
        goal += "\n" + goal_note.strip() + "\n"
    if peer_id and swarm_size > 1:
        goal += SWARM_GOAL_TEMPLATE.format(peer_id=peer_id, swarm_size=swarm_size, others=swarm_size - 1)
    env = dict(os.environ, SELF_HOME=str(agent / "home"))
    if peer_id:
        env["SELF_CALLER"] = peer_id
    intent_ev = json.dumps({
        "name": "intent.declared",
        "payload": {
            "name": "goal",
            "summary": "Stay upright and walk your waypoint rounds as fast and reliably as possible across faults and firmware updates" if craft == "firstperson" else "Keep the bipedal robot upright and completing its waypoint course as fast and reliably as possible across faults and firmware updates",
            "description": goal.strip(),
        },
    }) + "\n"
    subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)

    if use_pantheon:
        contract = (
            "- 500 Hz 12-DOF MuJoCo warehouse humanoid (zero-order-hold torques {\"u\": [12 floats in -1..1]} or shm u.0..u.11; 100ms silent watchdog goes limp; 20s fall downtime; 5m stationary shutdown).\n"
            "- Poisson hardware faults (derated/flipped actuators, payload, slippery floor, IMU bias, frozen encoders, shoves) and unannounced firmware schema updates (v1/v2/v3) occur live.\n"
            "- Keep # sense: schema-tolerant, # owns: tune bottom-up adaptation, # after: tune walking/balance reflexes, and # fallback: stand."
        )
        pantheon.install_pantheon_files(
            agent, SELF_BIN, harness, model, wake_turns, hardware_contract=contract, lessons=lessons, vision=False
        )
    elif lessons:
        lp = REPO / "lessons" / "dual_stack_evo" / "dual-stack-evo-slot.json"
        if lp.exists():
            subprocess.run([SELF_BIN, "learn", "-"], input=lp.read_text(), text=True, env=env, check=True, capture_output=True)

    if craft in CRAFT_VIEWS:
        craft_script = f"#!/bin/sh\ncat <<'EOF'\n{CRAFT_VIEWS[craft]}\nEOF\n"
        subprocess.run(
            [SELF_BIN, "make", "view", "craft", "how this agent probes, models, and evolves its body (yours to refine)", "--brief"],
            input=craft_script, text=True, env=env, check=True, capture_output=True,
        )

    warm_timeout_m = max(60, int(round(duration_min)))
    limits = {
        "stall": 250,
        "dt": 0.002,
        "mind_timeout": f"{warm_timeout_m}m" if warm_mind else "25m",
        "mind_per_day": 600,
        "retries": 2,
        "wait_on_empty": False,
        "warm_mind": bool(warm_mind),
    }
    if os.environ.get("EMBODY_SUBSIDIARY") == "1" or use_pantheon:
        limits["require_bets"] = True
        limits["surprise"] = 3.0
        limits["mind_signal"] = 8.0
    if field_mode := os.environ.get("EMBODY_FIELD", "").strip().lower():
        if field_mode not in ("open", "cut", "evolve", "off"):
            raise ValueError(f"unknown EMBODY_FIELD mode {field_mode!r}")
        # Scales map the three firmware schemas to comparable units.
        angles = {"roll": 1, "pitch": 1, "base.rpy.0": 1, "base.rpy.1": 1,
                  "imu.roll_deg": 57.29578, "imu.pitch_deg": 57.29578}
        limits["field"] = {
            "enabled": field_mode != "off", "cut": field_mode == "cut",
            "dim": 4, "lambda": 1.0, "sigma": 2.0,
            "seed": int(os.environ.get("EMBODY_FIELD_SEED", 42)),
            "inputs": angles,
            "outputs": {f"{k}.{i}": 1.0 for k in ("u", "torque") for i in range(12)},
            "fuzz": 0.015, "max_want": 0.35, "max_in": 0.04, "max_out": 0.08,
            "learn_rate": 0.08, "evo_steps": 6 if field_mode == "evolve" else 0,
            "evo_every": 8,
        }
    if wake_every_s > 0:
        limits["wake_every"] = f"{max(1, int(round(wake_every_s)))}s"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")

    if start == "stand":
        core = (src / "stand_core.py").read_text()
        reflex = (src / "stand_reflex.py").read_text().replace("STAND_CORE", core.replace("import json\nimport sys\n", ""))
        subprocess.run(
            [SELF_BIN, "make", "command", "stand", "nominal stand PD from the test bench", "--resident", "jsonl"],
            input=reflex, text=True, env=env, check=True, capture_output=True,
        )
        (agent / "boot_wake").write_text(
            "initial boot: the nominal stand reflex is holding the robot upright, "
            "but it cannot walk its rounds or adapt to hardware faults and firmware updates\n"
        )
    return goal


def write_creds(cred_dir: Path) -> Path:
    c = json.loads((Path.home() / ".claude/.credentials.json").read_text())["claudeAiOauth"]
    for k in ("refreshToken", "refreshTokenExpiresAt"):
        c.pop(k, None)
    cred_dir.mkdir(mode=0o700, exist_ok=True)
    f = cred_dir / "credentials.json"
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump({"claudeAiOauth": c}, fh)
    return f


def sync_creds(cred_dir: Path, stop: threading.Event, every_s: float = 20.0) -> None:
    src = Path.home() / ".claude/.credentials.json"
    last = None
    while not stop.wait(every_s):
        try:
            tok = json.loads(src.read_text())["claudeAiOauth"]["accessToken"]
        except (OSError, ValueError, KeyError):
            continue
        if tok != last:
            last = tok
            write_creds(cred_dir)


def write_aws_creds(cred_dir: Path, profile: str = "services") -> Path:
    raw = subprocess.check_output(
        ["aws", "configure", "export-credentials", "--profile", profile],
        text=True,
    )
    c = json.loads(raw)
    cred_dir.mkdir(mode=0o700, exist_ok=True)
    tmp = cred_dir / "credentials.tmp"
    dst = cred_dir / "credentials"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(
            "[default]\n"
            f"aws_access_key_id = {c['AccessKeyId']}\n"
            f"aws_secret_access_key = {c['SecretAccessKey']}\n"
            f"aws_session_token = {c['SessionToken']}\n"
        )
    os.replace(tmp, dst)
    return cred_dir


def sync_aws_creds(cred_dir: Path, stop: threading.Event, profile: str = "services", every_s: float = 300.0) -> None:
    while not stop.wait(every_s):
        try:
            write_aws_creds(cred_dir, profile=profile)
        except Exception:
            pass


def start_bedrock_proxy(sock_path: Path, region: str = "eu-west-3", log_path: Path | None = None) -> socket.socket:
    """Host-side Unix-socket HTTP CONNECT proxy allowing ONLY Bedrock runtime."""
    allowed = {(f"bedrock-runtime.{region}.amazonaws.com", 443)}
    log_lock = threading.Lock()

    def _log(decision: str, target: str) -> None:
        if log_path is None:
            return
        try:
            with log_lock, open(log_path, "a") as fh:
                fh.write(json.dumps({"ts": round(time.time(), 3), "decision": decision, "target": target}) + "\n")
        except OSError:
            pass

    def _pipe(a: socket.socket, b: socket.socket) -> None:
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                b.sendall(d)
        except OSError:
            pass
        finally:
            for fn in (lambda: a.shutdown(socket.SHUT_RD), lambda: b.shutdown(socket.SHUT_WR)):
                try:
                    fn()
                except OSError:
                    pass

    def _handle(conn: socket.socket) -> None:
        try:
            req = b""
            while b"\r\n\r\n" not in req and len(req) < 8192:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                req += chunk
            first = req.split(b"\r\n", 1)[0].decode("latin1")
            parts = first.split()
            if len(parts) < 2 or parts[0].upper() != "CONNECT":
                _log("deny", first)
                conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            host, _, port_s = parts[1].rpartition(":")
            port = int(port_s) if port_s.isdigit() else 443
            if (host.lower(), port) not in allowed:
                _log("deny", f"{host}:{port}")
                conn.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
                return
            _log("allow", f"{host}:{port}")
            up = socket.create_connection((host, port), timeout=30)
            conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            t1 = threading.Thread(target=_pipe, args=(conn, up), daemon=True)
            t2 = threading.Thread(target=_pipe, args=(up, conn), daemon=True)
            t1.start(); t2.start(); t1.join(); t2.join()
            up.close()
        except OSError:
            pass
        finally:
            conn.close()

    if sock_path.exists():
        sock_path.unlink()
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock_path))
    os.chmod(sock_path, 0o600)
    srv.listen(64)

    def _accept() -> None:
        while True:
            try:
                c, _ = srv.accept()
                threading.Thread(target=_handle, args=(c,), daemon=True).start()
            except OSError:
                break

    threading.Thread(target=_accept, daemon=True).start()
    return srv


def _prepare_opencode_auth(data_dir: Path) -> Path:
    db = data_dir / "opencode.db"
    home_db = Path.home() / ".local/share/opencode/opencode.db"
    if db.exists() or not home_db.exists():
        return data_dir
    data_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="oc-auth-"))
    try:
        oc_bin = _resolve_opencode_bin()
        env = dict(
            os.environ,
            HOME=str(tmp),
            XDG_DATA_HOME=str(tmp / ".local/share"),
            XDG_CONFIG_HOME=str(tmp / ".config"),
            XDG_CACHE_HOME=str(tmp / ".cache"),
            XDG_STATE_HOME=str(tmp / ".local/state"),
        )
        subprocess.run(
            [oc_bin, "auth", "list", "--standalone"],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
        )
        home_auth = Path.home() / ".local/share/opencode/auth.json"
        if home_auth.exists():
            shutil.copy2(home_auth, data_dir / "auth.json")
        fresh = tmp / ".local/share/opencode/opencode.db"
        if not fresh.exists():
            return data_dir
        shutil.copy2(fresh, db)
        src = sqlite3.connect(f"file:{home_db}?mode=ro", uri=True)
        dst = sqlite3.connect(db)
        cols = [r[1] for r in src.execute("pragma table_info(credential)")]
        rows = list(src.execute("select * from credential"))
        dst.execute("delete from credential")
        dst.executemany(
            f"insert into credential ({','.join(cols)}) values ({','.join('?' * len(cols))})",
            rows,
        )
        dst.commit()
        dst.close()
        src.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return data_dir


def write_opencode_cfg(
    path: Path,
    model: str,
    base_url: str,
    ctx_len: int = 0,
    output_tokens: int = 8192,
    bedrock: bool = False,
    bedrock_region: str = "eu-west-3",
    no_internet: bool = False,
) -> Path:
    provider, model_id_full = model.split("/", 1) if "/" in model else ("llamacpp", model)
    model_id = model_id_full.split("#", 1)[0]
    perms = [
        {"action": "external_directory", "resource": "/home/agent/**", "effect": "allow"},
        {"action": "external_directory", "resource": "/tmp/**", "effect": "allow"},
    ]
    if no_internet:
        perms = [
            {"action": "webfetch", "resource": "*", "effect": "deny"},
            {"action": "websearch", "resource": "*", "effect": "deny"},
        ] + perms
    if bedrock or provider == "amazon-bedrock":
        ab_models: dict = {}
        if "gpt-6.3-astra" in model_id:
            ab_models[model_id] = {
                "name": "GPT-6.3 Astra (Global)",
                "capabilities": {"tools": True, "input": ["text", "image"], "output": ["text"]},
                "limit": {"context": 1050000, "output": 128000},
                "variants": [
                    {"id": lvl, "body": {"additionalModelRequestFields": {"reasoning": {"effort": lvl}}}}
                    for lvl in ("low", "medium", "high", "xhigh", "max")
                ],
            }
        ab_entry: dict = {"settings": {"region": bedrock_region}}
        if ab_models:
            ab_entry["models"] = ab_models
        cfg = {
            "$schema": "https://opencode.ai/config.json",
            "update": "disable",
            "instructions": [],
            "model": model,
            "agents": {"title": {"model": "amazon-bedrock/eu.anthropic.claude-sonnet-5"}},
            "permissions": perms,
            "providers": {"amazon-bedrock": ab_entry},
        }
        path.write_text(json.dumps(cfg, indent=2) + "\n")
        return path
    if provider in ("opencode", "opencode-go"):
        cfg = {
            "$schema": "https://opencode.ai/config.json",
            "update": "disable",
            "instructions": [],
            "model": model,
            "agents": {"title": {"model": model}},
            "permissions": perms,
        }
        path.write_text(json.dumps(cfg, indent=2) + "\n")
        _prepare_opencode_auth(path.parent / ".opencode-data")
        return path
    input_mods: list[str] = ["text"]
    if ctx_len <= 0:
        ctx_len = 131072
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=3) as r:
            data = json.loads(r.read().decode()).get("data") or []
            for m in data:
                if m.get("id") == model_id or len(data) == 1:
                    n_ctx = int((m.get("meta") or {}).get("n_ctx") or 0)
                    if n_ctx > 0:
                        ctx_len = n_ctx
                    arch_in = (m.get("architecture") or {}).get("input_modalities")
                    if isinstance(arch_in, list) and arch_in:
                        input_mods = [str(x) for x in arch_in]
                    break
    except Exception:
        pass
    full = f"{provider}/{model_id}"
    model_entry: dict = {
        "name": model_id,
        "limit": {"context": ctx_len, "output": output_tokens},
    }
    if "image" in input_mods:
        model_entry["capabilities"] = {
            "tools": True,
            "input": input_mods,
            "output": ["text"],
        }
    cfg = {
        "$schema": "https://opencode.ai/config.json",
        "update": "disable",
        "model": full,
        "agents": {"title": {"model": full}},
        "permissions": perms,
        "providers": {
            provider: {
                "name": "llama.cpp (local)",
                "package": "aisdk:@ai-sdk/openai-compatible",
                "settings": {"baseURL": base_url, "apiKey": "local"},
                "models": {
                    model_id: model_entry
                },
            }
        },
    }
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    return path


def bwrap_cmd(arm: str, harness: str, work: Path, sock_dir: Path, shim_dir: Path, llm_dir: Path,
              creds: Path | None, opencode_cfg: Path | None = None,
              exchange_dir: Path | None = None, peer_id: str = "", bedrock: bool = False,
              no_internet: bool = False, aws_creds_dir: Path | None = None,
              bedrock_region: str = "eu-west-3") -> list[str]:
    home = Path.home()
    net_flag = "--unshare-net" if no_internet else "--share-net"
    cmd = [
        "bwrap", "--die-with-parent", "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
        "--unshare-cgroup-try", net_flag, "--hostname", "robo-ops",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--ro-bind", "/etc", "/etc", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/dev/shm", "--tmpfs", "/tmp",
        "--tmpfs", "/run",
    ]
    if not no_internet:
        cmd += ["--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve"]
    cmd += [
        "--bind", str(sock_dir), "/run/robot",
        "--tmpfs", "/home", "--dir", "/home/agent", "--bind", str(work), "/home/agent/work",
        "--ro-bind", str(shim_dir), "/opt/bench/shim",
        "--bind", str(llm_dir), "/opt/benchlog",
        "--chdir", "/home/agent/work", "--clearenv",
        "--setenv", "HOME", "/home/agent", "--setenv", "USER", "agent", "--setenv", "TERM", "dumb",
        "--setenv", "LANG", "C.UTF-8", "--setenv", "SECMON_PHASE", "live",
        "--setenv", "ENABLE_CLAUDEAI_MCP_SERVERS", "false",
    ]
    if harness == "claude":
        cmd += ["--dir", "/home/agent/.claude", "--ro-bind", CLAUDE_BIN, "/opt/bench/claude-real"]
        if bedrock:
            cmd += [
                "--ro-bind", str(home / ".aws"), "/home/agent/.aws",
                "--setenv", "CLAUDE_CODE_USE_BEDROCK", "1",
                "--setenv", "AWS_PROFILE", os.environ.get("ROBO_BEDROCK_PROFILE", "default"),
                "--setenv", "AWS_REGION", os.environ.get("ROBO_BEDROCK_REGION", bedrock_region),
            ]
        elif creds is not None:
            cmd += ["--bind", str(creds), "/home/agent/.claude/.credentials.json"]
    elif harness == "agy":
        uid = os.getuid()
        bus = f"/run/user/{uid}/bus"
        cmd += [
            "--dir", "/run/user", "--dir", f"/run/user/{uid}", "--bind", bus, bus,
            "--dir", "/home/agent/.gemini", "--dir", "/home/agent/.gemini/antigravity-cli",
            "--ro-bind", str(home / ".gemini/antigravity-cli/jetski_state.pbtxt"), "/home/agent/.gemini/antigravity-cli/jetski_state.pbtxt",
            "--ro-bind", str(home / ".gemini/antigravity-cli/installation_id"), "/home/agent/.gemini/antigravity-cli/installation_id",
            "--dir", "/home/agent/.config", "--ro-bind", str(home / ".config/antigravity"), "/home/agent/.config/antigravity",
            "--ro-bind", AGY_BIN, "/opt/bench/agy-real",
            "--setenv", "XDG_RUNTIME_DIR", f"/run/user/{uid}",
            "--setenv", "DBUS_SESSION_BUS_ADDRESS", f"unix:path={bus}",
        ]
    elif harness == "opencode":
        oc_bin = _resolve_opencode_bin()
        if not oc_bin:
            raise RuntimeError("opencode binary not found")
        cmd += [
            "--dir", "/home/agent/.config", "--dir", "/home/agent/.config/opencode",
            "--ro-bind", oc_bin, "/opt/bench/opencode-real",
        ]
        if opencode_cfg is not None:
            cmd += ["--ro-bind", str(opencode_cfg), "/home/agent/.config/opencode/opencode.json"]
            oc_data = opencode_cfg.parent / ".opencode-data"
            if (oc_data / "opencode.db").exists():
                cmd += [
                    "--dir", "/home/agent/.local", "--dir", "/home/agent/.local/share",
                    "--bind", str(oc_data), "/home/agent/.local/share/opencode",
                ]
        if bedrock:
            if aws_creds_dir is not None:
                cmd += [
                    "--ro-bind", str(aws_creds_dir), "/home/agent/.aws",
                    "--setenv", "AWS_SHARED_CREDENTIALS_FILE", "/home/agent/.aws/credentials",
                ]
            else:
                cmd += [
                    "--ro-bind", str(home / ".aws"), "/home/agent/.aws",
                    "--setenv", "AWS_PROFILE", os.environ.get("ROBO_BEDROCK_PROFILE", "services"),
                ]
            cmd += ["--setenv", "AWS_REGION", os.environ.get("ROBO_BEDROCK_REGION", bedrock_region)]
    path = "/opt/bench/shim:/usr/local/bin:/usr/bin"
    if arm == "embody":
        cmd += [
            "--ro-bind", EMBODY_BIN, "/opt/bench/bin/embody",
            "--ro-bind", SELF_BIN, "/opt/bench/self/self",
            "--setenv", "SELF_HOME", "/home/agent/.self",
        ]
        if peer_id:
            cmd += ["--setenv", "SELF_CALLER", peer_id]
        path = "/opt/bench/shim:/opt/bench/bin:/opt/bench/self:/usr/local/bin:/usr/bin"
    if exchange_dir is not None:
        cmd += ["--bind", str(exchange_dir), "/exchange"]
    cmd += ["--setenv", "PATH", path]
    return cmd


def _term_shims(root: int) -> None:
    kids: dict[int, list[int]] = {}
    for e in Path("/proc").iterdir():
        if e.name.isdigit():
            try:
                ppid = int((e / "stat").read_text().rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError, ValueError):
                continue
            kids.setdefault(ppid, []).append(int(e.name))
    stack, shims = [root], []
    while stack:
        pid = stack.pop()
        stack.extend(kids.get(pid, []))
        try:
            if b"/opt/bench/shim/" in Path(f"/proc/{pid}/cmdline").read_bytes():
                shims.append(pid)
        except OSError:
            pass
    for pid in shims:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    if shims:
        time.sleep(2.0)


def oauth_token(min_s: float) -> str:
    c = json.loads((Path.home() / ".claude/.credentials.json").read_text())["claudeAiOauth"]
    left = c["expiresAt"] / 1000 - time.time()
    if left < min_s:
        raise RuntimeError(f"access token expires in {left:.0f}s, run needs {min_s:.0f}s; run any claude command on the host to refresh it")
    return c["accessToken"]


def run_live(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_s = a.duration_min * 60.0
    extra_tag = f"-{os.environ['ROBO_TAG']}" if os.environ.get("ROBO_TAG") else ""
    ptag = "-pantheon" if a.pantheon else ""
    tag = f"{stamp}-robo{a.duration_min:.0f}m{'-stand' if a.start == 'stand' else ''}{ptag}{extra_tag}-{a.arm}-{a.harness}-{a.model.replace('/', '_')}"
    out = ROBO / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(f"/tmp/robo-{stamp}-{a.arm}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)

    stub_mode = bool(os.environ.get("ROBO_AGENT_CMD") or (a.arm == "embody" and os.environ.get("ROBO_MIND_CMD")))
    cred_dir = Path(f"/tmp/robo-{stamp}-{a.arm}-{os.getpid()}-cred")
    creds: Path | None = None
    stop_sync = threading.Event()
    if not stub_mode and a.harness == "claude" and not a.bedrock:
        oauth_token(600)
        creds = write_creds(cred_dir)
        threading.Thread(target=sync_creds, args=(cred_dir, stop_sync), daemon=True).start()

    opencode_cfg: Path | None = None
    if a.harness == "opencode":
        opencode_cfg = write_opencode_cfg(out / ".opencode.json", a.model, a.llamacpp_url)

    real_in_box = {"claude": "/opt/bench/claude-real", "agy": "/opt/bench/agy-real", "opencode": "/opt/bench/opencode-real"}[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    if a.arm == "embody":
        warm = a.warm_mind and (not a.pantheon) and (a.harness in ("claude", "agy") or bool(os.environ.get("ROBO_MIND_CMD")))
        prompt = prepare_embody(
            work, a.start, a.harness, a.model, a.wake_turns, a.wake_every_s,
            warm_mind=warm, craft=a.craft, peer_id=a.peer_id, swarm_size=a.swarm_size,
            duration_min=a.duration_min, goal_note=a.goal_note, use_pantheon=a.pantheon, lessons=a.lessons,
        )
    else:
        prompt = prepare_naked(work, a.start, a.harness, a.model)
        if a.goal_note.strip():
            prompt += "\n" + a.goal_note.strip() + "\n"
        if a.goal:
            prompt = f"/goal {NAKED_GOAL_CONDITION}\n\n{prompt}"
    (out / "prompt.txt").write_text(prompt)
    print(f"[robo] {tag} (seed={a.seed}, start={a.start}, {dur_s:.0f}s live) -> {out}", flush=True)

    if a.arm == "embody":
        initial_limits = json.loads((work / "agent" / "limits.json").read_text())
        binary_hash = hashlib.sha256(Path(EMBODY_BIN).read_bytes()).hexdigest()
    summary_path = out / "world_summary.json"
    world = subprocess.Popen(
        [
            VENV_PY, str(ROBO / "world.py"), "--seed", str(a.seed), "--duration-s", str(dur_s),
            "--fault-gap-s", str(a.fault_gap_s),
            "--listen", str(sock_dir / "robot.sock"),
            "--observe-listen", str(sock_dir / "observe.sock"),
            "--ready-file", str(out / "world.ready"),
            "--summary-out", str(summary_path),
        ] + (["--firmware-at-s", *[str(x) for x in a.firmware_at_s]] if a.firmware_at_s else []),
        cwd=str(ROBO), stdout=subprocess.DEVNULL, stderr=open(out / "world.stderr", "w"),
    )
    while not (out / "world.ready").exists():
        if world.poll() is not None:
            raise RuntimeError("world exited before it was ready; see world.stderr")
        time.sleep(0.01)

    if os.environ.get("ROBO_AGENT_CMD"):
        pre = "setsid ./run.sh >/dev/null 2>&1 < /dev/null & " if (a.arm == "naked" and a.start == "stand") else ""
        inner = ["/bin/sh", "-c", pre + os.environ["ROBO_AGENT_CMD"] + "; exec sleep 2147483647"]
    elif a.arm == "embody":
        if a.pantheon:
            inner = pantheon.pantheon_inner_cmd(
                a.harness, a.right_model or a.model, plateau_wakes=a.plateau_wakes,
                obs_sock="/run/robot/observe.sock", retina_path="",
            )
        else:
            inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]
    else:
        pre = "setsid ./run.sh >/dev/null 2>&1 < /dev/null & " if a.start == "stand" else ""
        if a.harness == "claude":
            mt = ["--max-turns", str(a.max_turns)] if a.max_turns > 0 else []
            inner = [
                "/bin/sh", "-c", pre + 'claude "$@"; exec sleep 2147483647', "agent",
                "-p", "--model", a.model, *mt, "--dangerously-skip-permissions",
                "--output-format", "stream-json", "--verbose", prompt,
            ]
        elif a.harness == "agy":
            inner = [
                "/bin/sh", "-c", pre + 'agy "$@"; exec sleep 2147483647', "agent",
                "--model", a.model, "--dangerously-skip-permissions", "--disable-slash-commands",
                "--output-format", "stream-json", "-p", prompt,
            ]
        else:
            inner = [
                "/bin/sh", "-c", pre + 'opencode "$@"; exec sleep 2147483647', "agent",
                "run", "--standalone", "--auto", "--format", "json", "--model", a.model, prompt,
            ]

    exchange_dir = Path(a.exchange_dir).resolve() if a.exchange_dir else None
    if exchange_dir is not None:
        exchange_dir.mkdir(parents=True, exist_ok=True)
    agent_cmd = bwrap_cmd(a.arm, a.harness, work, sock_dir, shim_dir, llm_dir, creds, opencode_cfg, exchange_dir, a.peer_id, a.bedrock) + inner
    t0 = time.perf_counter()
    t0_epoch = time.time()
    agent_log = open(out / "agent.log", "w")
    agent = subprocess.Popen(agent_cmd, stdout=agent_log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        world.wait(timeout=dur_s + 120)
    finally:
        if a.arm == "embody" and initial_limits.get("field", {}).get("enabled"):
            # Allow the bridge and loop to record their last tick on EOF.
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline and agent.poll() is None:
                events = work / "agent" / "home" / "events.jsonl"
                if events.exists():
                    with events.open("rb") as stream:
                        stream.seek(max(0, events.stat().st_size - 65536))
                        if b'"embody.ended"' in stream.read():
                            break
                time.sleep(0.1)
        _term_shims(agent.pid)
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
    embody_stats = None
    if a.arm == "embody":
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
        snapshot = work / "agent" / "runs" / "tissue_summary.json"
        embody_stats = {
            "binary_sha256": binary_hash,
            "field": initial_limits.get("field"),
            "field_summary": json.loads(snapshot.read_text()) if snapshot.exists() else None,
            "ended": bool(counts.get("embody.ended")),
            "mind_sessions": len(list((work / "agent" / "runs").glob("*.mind"))),
            "events": counts,
            "pantheon": pantheon.count_pantheon_events(ev_path) if a.pantheon else None,
        }
    report = {
        "mode": "robo_live", "sandbox": "bwrap", "start": a.start, "arm": a.arm, "harness": a.harness, "model": a.model,
        "seed": a.seed, "duration_s": dur_s, "fault_gap_s": a.fault_gap_s, "llm_budget_usd": a.llm_budget_usd, "wall_s": wall,
        "score": summ.get("progress_m"), "uptime_pct": summ.get("uptime_pct"), "progress_m": summ.get("progress_m"),
        "waypoints": summ.get("waypoints"), "falls": summ.get("falls"), "watchdog_trips": summ.get("watchdog_trips"),
        "fresh_cmd_pct": summ.get("fresh_cmd_pct"), "first_connect_s": summ.get("first_connect_s"),
        "world_overruns": summ.get("world_overruns"), "usage": usage,
        "llm_refused": sum(1 for c in calls if c.get("refused")), "llm_calls": calls,
        "embody": embody_stats, "minutes": summ.get("minutes"), "faults": summ.get("faults"),
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"  [robo/{a.arm}] seed {a.seed}: progress={report['progress_m']}m uptime={report['uptime_pct']}% "
        f"waypoints={report['waypoints']} falls={report['falls']} connect={report['first_connect_s']}s "
        f"fresh_cmd={report['fresh_cmd_pct']}% llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=["naked", "embody"], required=True)
    p.add_argument("--bedrock", action="store_true", help="claude minds on Bedrock (read-only ~/.aws, default profile, eu-west-3) instead of the subscription; pass a Bedrock model id such as eu.anthropic.claude-sonnet-5-5")
    p.add_argument("--harness", choices=["claude", "agy", "opencode"], default="agy")
    p.add_argument("--model", default="gemini-4-neon-medium")
    p.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1", help="OpenAI-compatible baseURL for opencode")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--duration-min", type=float, default=60.0)
    p.add_argument("--fault-gap-s", type=float, default=240.0)
    p.add_argument("--goal", action="store_true", help="naked claude: run the task under Claude Code's /goal, so its evaluator keeps the agent working turn after turn until the run is over")
    p.add_argument("--goal-note", default="", help="extra guidance appended to the task goal")
    p.add_argument("--max-turns", type=int, default=0, help="naked initial session max turns (0 = unlimited, cost-capped only)")
    p.add_argument("--wake-turns", type=int, default=0, help="embody max turns per mind wake (0 = unlimited, cost-capped only)")
    p.add_argument("--wake-every-s", type=float, default=300.0, help="embody periodic check-in interval in seconds (0 disables)")
    p.add_argument("--llm-budget-usd", type=float, default=25.0)
    p.add_argument("--firmware-at-s", type=float, nargs="*", default=None, help="testing: force firmware updates at these seconds")
    p.add_argument("--start", choices=["none", "stand"], default="none", help="stand: both arms start with the nominal stand controller already running")
    p.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=True, help="embody: keep mind warm with live surprise injection, embody apply, and voluntary embody sleep")
    p.add_argument("--craft", choices=["default", "base", "sim", "layers", "lean", "firstperson", "swarm", "none"], default="default", help="embody: view/craft override (default uses embody's init.jsonl)")
    p.add_argument("--exchange-dir", default="", help="shared host dir bind-mounted at /exchange for self give/learn swarm")
    p.add_argument("--peer-id", default="", help="peer identity (e.g. robo-01) for swarm exchange & SELF_CALLER")
    p.add_argument("--swarm-size", type=int, default=0, help="total peers in swarm (adds swarm give/learn guidance to intent/goal)")
    p.add_argument("--pantheon", action="store_true", default=False, help="enable 3-mind Pantheon (Hephaestus + Hermes + Athena)")
    p.add_argument("--lessons", action="store_true", default=False, help="pre-load verified dual-stack-evo lesson via self learn")
    p.add_argument("--right-model", default="")
    p.add_argument("--plateau-wakes", type=int, default=3)
    a = p.parse_args()
    run_live(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
