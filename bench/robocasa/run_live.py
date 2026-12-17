#!/usr/bin/env python3
"""Live embodied agent runner for RoboCasa365 + Unitree G1 (SonicG1 43-DOF).

Runs an embodied agent strictly FROM SCRATCH (zero metis, zero pre-loaded lessons,
zero craft cheat-sheets) inside a bwrap --unshare-net sandbox with NO internet
access (only a host-side Bedrock-only CONNECT proxy to bedrock-runtime.<region>).
"""
from __future__ import annotations

import argparse
import importlib.util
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

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
REPO = BENCH.parent
sys.path.insert(0, str(BENCH / "secmon"))
import run as shared  # noqa: E402

_spec = importlib.util.spec_from_file_location("robo_run_live", BENCH / "robo" / "run_live.py")
assert _spec and _spec.loader
robo_live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(robo_live)

VENV_PY = str(HERE / ".venv" / "bin" / "python")
SELF_BIN = "/home/wouter/go/bin/self"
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

ROBOCASA_G1_GOAL = """# Mission: Master the RoboCasa Kitchen in a Unitree G1 Humanoid Body

You inhabit a real-time, free-floating **Unitree G1 humanoid robot** (`SonicG1`) inside a full 3D MuJoCo **RoboCasa365** kitchen environment.

## Your Body & Hardware Interface
- **43 Motors (`50 Hz` control loop, `250 Hz` MuJoCo PD physics, true 6-DOF floating pelvis, zero gravity-comp cheats, zero stabilizing harness):**
  - Motors `0..5`: Left leg (`hip_pitch`, `hip_roll`, `hip_yaw`, `knee`, `ankle_pitch`, `ankle_roll`)
  - Motors `6..11`: Right leg (`hip_pitch`, `hip_roll`, `hip_yaw`, `knee`, `ankle_pitch`, `ankle_roll`)
  - Motors `12..14`: Waist (`yaw`, `roll`, `pitch`)
  - Motors `15..21`: Left arm (`shoulder_pitch/roll/yaw`, `elbow`, `wrist_roll/pitch/yaw`)
  - Motors `22..28`: Right arm (`shoulder_pitch/roll/yaw`, `elbow`, `wrist_roll/pitch/yaw`)
  - Motors `29..35`: Left Dex3 3-finger hand (7 DOF)
  - Motors `36..42`: Right Dex3 3-finger hand (7 DOF)
- **Static Hardware Spec:** Read `/run/robot/spec.json` for exact joint names, indices, limits (`q_min`, `q_max`, `max_tau`), spawn pose `q_init`, factory gains (`default_kp`, `default_kd`), camera names, and task list.
- **Act (JSONL via your `embody` reflex):**
  - PD+FF mode (matches real Unitree `MotorCmd`): `{"q": [43 rad]}` with optional `"dq"`, `"kp"`, `"kd"`, `"tau"` arrays of length 43 (`tau_out = clip(kp*(q - q_cur) + kd*(dq - dq_cur) + tau, -max_tau, max_tau)` run at 250 Hz; `kp` capped at `250`, `kd` capped at `40`).
  - Direct torque mode: `{"u": [43 floats in -1..1]}` (`kp=0, kd=0, tau_out = u * max_tau`).
  - **One unbroken life — NO resets, NO teleports:** You wake up lying flat on your back on the kitchen floor with all 43 motors OFF (`kp=0, kd=0, tau=0`). There is no `reset` command and no human will ever pick you up. If you fall, you stay on the floor until you get back up yourself.
- **Observe (50 Hz JSONL via `embody state --raw` or `./robot_observe --once`):**
  - `task`: `name`, `idx`, `lang` (natural-language instruction), `success` (official RoboCasa verifier), `done`, `score`, `total`.
  - `body`: `pelvis_pos`, `pelvis_quat` (`[w,x,y,z]`), `pelvis_vel`, `pelvis_angvel`, `upright`, `fallen`, `l_hand`, `r_hand`, `l_foot`, `r_foot`, `foot_fn` (`[left_N, right_N]`).
  - `spatial`: 8-ray 360° horizontal clearance ring around the pelvis (`clearance_8` in meters at `0°, 45°, ..., 315°` world XY, `min_m`, and `open_dir: [dx, dy]` pointing toward the most open floor space — feed into `# sense:` / LeWM so you never roll blind into walls or cabinets!).
  - `motors`: `q[43]`, `dq[43]`, `tau[43]`.
- **Tri-Camera RGB24 SHM Retina (`/run/robot/retina.bin`, `960x240`, RETA v1 header in `./retina.h`):**
  - Left `320x240`: `robot0_head_camera` (your own egocentric head/torso camera looking at the counter and hands).
  - Middle `320x240`: 3rd-person wall-avoiding spring-arm overview showing your full humanoid body and the target fixture.
  - Right `320x240`: top-down **bird's-eye** kitchen map centered on your pelvis showing walls, cabinets, and open floor space.
  - Run `./snap.py -o snap.jpg` (or `--panel head` / `--panel view` / `--panel birdeye`) to inspect the scene visually, or mmap `/run/robot/retina.bin` directly in compiled C.

## Goal
Solve as many official RoboCasa kitchen tasks as possible in the 8-task gauntlet (`OpenDrawer`, `CloseDrawer`, `TurnOnSinkFaucet`, `StartCoffeeMachine`, `OpenMicrowave`, `TurnOnMicrowave`, `OpenCabinet`, `PickPlaceCounterToSink`). When `task.success` becomes `true` for 1 second, the world automatically records your solve and advances to the next task.

You are completely offline inside a sandbox with no pre-loaded solutions. Standard local tools (`gcc`, `go`, `python3`) are available. Build your own balance, perception, and manipulation reflexes from scratch.
"""


ROBOCASA_JACOBS_LADDER = """
## Method: Climb Your Own Jacob's Ladder (Small Rungs, Permanent Primitives)

Do NOT get overwhelmed by the final 8-task goal and hack one giant brittle script. You have ONE unbroken life on a live 50 Hz 43-DOF body, zero resets, and a `self` memory that compounds across wakes.

1. **Choose ONE small rung at a time — your own decomposition:** Look at reality right now (your live telemetry, your dual camera, your current posture) and pick the **single smallest physical or perceptual capability** blocking you next. You decide what the right sequence of rungs is; small verified gains between wakes compound fast.
2. **Build reusable, modular primitives — not throwaway shell hacks:** Graduate early from one-shot probes to clean **resident JSONL reflexes** under `body/commands/` (`embody check` → `embody apply`), keeping perception (`# sense:`), bottom-up calibration (`# owns: tune`), and motor control (`# after: tune`) cleanly separated and composable.
3. **Let `# owns: tune` grind scalars; use wakes to break frame:** Whenever a skill depends on continuous joint angles, timings, thresholds, or gains, hand them to a `# owns: tune` bottom-up tuner scoring live attempts continuously at 50 Hz while you sleep. Use your mind wakes for structural leaps — new mechanics, better sensing (`work/embody_vision.h`), or better control laws.
4. **Gate every rung with a real falsifiable bet, then bank it in `self`:** Prove the current primitive holds reliably under real gravity (never clock-only bets), record what works in `self`, and stack the next rung you discover on top of it.
5. **Sleep cleanly to compound:** After landing a rung or launching a live `# owns: tune` search, call `embody sleep "<current rung, verified behavior, next bottleneck>"`.
"""

LEFT_HEMISPHERE_ROLE = """## Your Role: LEFT HEMISPHERE (50 Hz Reflex Writer & Mechanics Craftsman)

You share this 43-DOF Unitree G1 body with a RIGHT HEMISPHERE (Macro Gestalt & Time Strategist) across `self`. You intentionally inhabit **different worlds**:
- **Right's world** is time-lapse visual filmstrips, 1m/5m/15m physical regime timelines (`macro.window`), and read-only diagnostic `self view`s (`view/right`, plus any `view/*` Right authors). Right owns the ladder (`intent/rung/*`) and catches absorbing states across time.
- **Athena (Fresh-Eyes Code Critic)** wakes statelessly when a skill churns without macro progress, passes green bets while macro progress stalls, or is summoned by Right — posting surgical code/control-law diagnoses into `self view critic`. Always read and fix Athena's findings before blindly tweaking scalars!
- **YOUR world** is **50 Hz mechanics, joint telemetry, and craft** (`body/commands/`, `spec.json`, `embody probe/replay/apply`, `# owns: tune`). You own relentless execution on the active rung.

### How You Work
1. **Execute the active `intent/rung/*` relentlessly:** Read the active rung and `self view right` (plus any diagnostic views Right authored) first. Focus 100% of this wake on building, debugging, or proving THAT rung — do not abandon it for a giant end-to-end kitchen script.
2. **Keep the reflex hierarchy clean and modular (never collapse into a monolith):**
   - Separate perception / live state & mode extraction (`# sense:`, plus `work/embody_vision.h` for fast C vision on `/run/robot/retina.bin`), bottom-up continuous calibration (`# owns: tune`), focused single-responsibility motor skills (`# after: tune`), and automatic safety recovery (`# fallback:`).
   - Any time you add, retire, or restructure commands/slots, Right wakes automatically to audit your architecture — keep each reflex small, single-purpose, and honest.
3. **Let `# owns: tune` grind scalars while you sleep:** Never waste wake turns hand-tweaking continuous gains/angles one trial at a time when a `# owns: tune` tuner can score live attempts continuously at 50 Hz while you sleep. Ensure every active phase (roll, push/cobra, tuck, rise, balance) actually mutates when active and uses schema-safe `.get()` state loading!
4. **Stake real falsifiable bets & avoid absorbing states:** Every active reflex must carry a real physical bet (`expect` / `# hold:`) that fails when the body stalls or fails (never clock-only or floor-flat rubber stamps). Never let a braking/settling reflex trap the robot motionless for minutes.
5. **Sleep cleanly with receipts:** After `embody check` → `embody apply`, call `embody sleep "<active rung, exact measured telemetry/bet receipt, whether exit gate is met or what `# owns: tune` is now searching>"`. Do NOT close `intent/rung/*` yourself — report the verified exit-gate numbers in `self` / your sleep note and Right will promote you to the next rung.
"""

BOTTOM_UP_STEERING = """## Bottom-Up Learning & State-Routed Recovery Steering (Distilled from Prior Runs)

1. **Break out of the flat-back supine sit-up local minimum immediately:**
   - Prior lineage already proved supine foot-plant and recline (`upright ≈ 0.37, pelvis_z ≈ 0.11 m`), and proved that micro-ratcheting flat-back sit-ups while keeping arms off (`kp=0`) and demanding continuous bilateral foot loads CANNOT lift a Unitree G1 off the floor.
   - **NEVER** micro-ratchet supine recline by tiny `+0.015` increments or forbid unloading a foot. Getting off the floor requires **whole-body mechanics**: rolling onto the side/prone (`face = 2*(x*z - w*y) < -0.5`), actively driving arms/shoulders/elbows to push off the floor, and tucking the legs/feet underneath the pelvis!
   - **Stagnation rule for Right:** If `max_pelvis_z` has not grown by at least `+0.10 m` across 2 consecutive audits, you MUST **break biomechanical frame** (switch posture/mechanics or widen the whole-body search space), never tighten the same stuck posture.
2. **Use continuous bottom-up `# owns: tune` whole-body evolution while asleep:**
   - Do NOT freeze on narrow static leg offsets. Let `# owns: tune` (guarded by `# fallback: seed.py` and safe `.get()` state loading so schema edits NEVER crash!) run continuous `~200–250` tick online rollouts while asleep, mutating a compact **whole-body** parameter vector (arms + shoulders + waist + hips + knees + ankles) around the best champion.
   - Score **real grounded progress**: `height + 0.45*up + support*quiet*up*height + planted*quiet*up` plus explicit credit for prone/arm-push transition states (`face < -0.5` with foot/hand loading), with slight `record` decay (`record = min(record - 0.04, value + 0.45)`) so search never locks on a lucky noise spike.
   - Sleep for real learning windows (`2000–4000` ticks) so `# owns: tune` actually evaluates 10–20 live trajectories before you wake!
3. **Build state-routed reflexes & automatic bottom-up recovery:**
   - `# sense: always` should expose full 3D orientation & stability: `height`, `up`, `face = 2*(x*z - w*y)`, `pitch`, `roll`, `load`, `bilateral`, `gap` (2D pelvis-to-midfoot distance), predictive `0.22s` capture-point `drift`, and live `mode ∈ {floor, rise, catch, balance}`.
   - Route each mode to a small single-responsibility `# after: tune` reflex (`rise`, closed-loop IMU `catch` with hysteresis for over-balance recovery, `balance` for standing hold, `# fallback: brace`) so losing balance or falling **automatically triggers recovery** into states that trigger what works!
"""

VIEW_RIGHT_SCRIPT = """#!/usr/bin/env python3
import json, sys

rungs = {}
audits = []
macros = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except Exception:
        continue
    nm = ev.get("name")
    pl = ev.get("payload") or {}
    if nm == "intent.declared" and str(pl.get("name") or "").startswith("rung/"):
        rungs[pl["name"]] = pl
    elif nm == "intent.closed" and str(pl.get("name") or "").startswith("rung/"):
        rungs.pop(pl["name"], None)
    elif nm == "right.audit":
        audits.append((ev.get("seq"), str(ev.get("occurred_at") or "")[11:19], pl))
    elif nm == "macro.window":
        macros.append(pl)

print("=== ACTIVE RUNG (owned by Right Hemisphere) ===")
if not rungs:
    print("(none open yet)")
else:
    for k, v in rungs.items():
        print(f"- intent/{k}: {v.get('summary', '')}")
        desc = str(v.get("description") or "").strip()
        if desc:
            print(f"  {desc}")

if macros:
    m = macros[-1]
    print(f"\\n=== LATEST MACRO WINDOW (t={m.get('wall_s')}s) ===")
    print(f"  z={m.get('min_z')}-{m.get('max_z')}m (peak_ever={m.get('peak_z_ever')}m age={m.get('peak_z_age_s')}s) | regime={m.get('dominant_regime')} {m.get('dominant_pct')}% | still={m.get('pct_still')}% | foot={m.get('mean_foot_n')}N")

print("\\n=== RIGHT HEMISPHERE AUDITS (latest 8) ===")
if not audits:
    print("(no audits yet)")
else:
    for seq, ts, pl in audits[-8:]:
        act = pl.get("action", "?")
        cl = pl.get("closed") or "-"
        op = pl.get("declared") or "-"
        mv = pl.get("made_view") or ""
        mv_tag = f" view={mv}" if mv else ""
        aud = str(pl.get("audit") or "").strip()
        print(f"- [seq {seq} {ts}] {act} | close={cl} open={op}{mv_tag}")
        if aud:
            print(f"  {aud}")
"""

VIEW_CRITIC_SCRIPT = """#!/usr/bin/env python3
import json, sys

diags = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except Exception:
        continue
    if ev.get("name") == "critic.diagnosis":
        diags.append((ev.get("seq"), str(ev.get("occurred_at") or "")[11:19], ev.get("payload") or {}))

if not diags:
    print("(no fresh-eyes Athena diagnoses yet)")
else:
    print("=== LATEST ATHENA FRESH-EYES CODE DIAGNOSES (last 3) ===")
    for seq, ts, pl in diags[-3:]:
        files = ", ".join(pl.get("files") or [])
        trig = pl.get("trigger", "?")
        sym = str(pl.get("symptom") or "").strip()
        diag = str(pl.get("diagnosis") or "").strip()
        print(f"\\n--- [seq {seq} {ts}] trigger={trig} files=[{files}] ---")
        if sym:
            print(f"Symptom: {sym}")
        print(diag)
"""


def _double_mind_left_script(harness: str, model: str, wake_turns: int) -> str:
    mind_cmd = os.environ.get("ROBO_MIND_CMD") or ""
    return f"""#!/usr/bin/env python3
import fcntl, json, os, shlex, signal, subprocess, sys
from pathlib import Path

HARNESS = {harness!r}
MODEL = {model!r}
WAKE_TURNS = {int(wake_turns)!r}
MIND_CMD = {mind_cmd!r}
LEFT_ROLE = {LEFT_HEMISPHERE_ROLE!r}

agent_dir = Path(os.environ.get("EMBODY_DIR", "/home/agent/work/agent"))
live_home = Path(os.environ.get("EMBODY_LIVE") or os.environ.get("SELF_HOME") or str(agent_dir / "home"))
lock_path = agent_dir / ".left_awake"
gpu_lock_path = agent_dir / ".llm_lock"


def active_rung_text() -> str:
    ev_path = live_home / "events.jsonl"
    if not ev_path.exists():
        return "(none declared yet)"
    rungs = {{}}
    for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        nm = ev.get("name")
        pl = ev.get("payload") or {{}}
        inm = str(pl.get("name") or "")
        if not inm.startswith("rung/"):
            continue
        if nm == "intent.declared":
            rungs[inm] = pl
        elif nm == "intent.closed":
            rungs.pop(inm, None)
    if not rungs:
        return "(none declared yet)"
    parts = []
    for k, v in rungs.items():
        parts.append(f"### intent/{{k}} — {{v.get('summary', '')}}\\n{{v.get('description', '')}}")
    return "\\n\\n".join(parts)


def right_view_text() -> str:
    env = dict(os.environ, SELF_HOME=str(live_home))
    try:
        r = subprocess.run(["self", "view", "right"], capture_output=True, text=True, timeout=8, env=env)
        return r.stdout.strip()[:2500] if r.returncode == 0 else ""
    except Exception:
        return ""


def critic_view_text() -> str:
    env = dict(os.environ, SELF_HOME=str(live_home))
    try:
        r = subprocess.run(["self", "view", "critic"], capture_output=True, text=True, timeout=8, env=env)
        out = r.stdout.strip()
        if r.returncode == 0 and out and "(no fresh-eyes" not in out:
            return out[:2500]
        return ""
    except Exception:
        return ""


def emit_done(rc: int) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except Exception:
        pass
    env = dict(os.environ, SELF_HOME=str(live_home), SELF_CALLER="left")
    ev = json.dumps({{"name": "left.wake_done", "payload": {{"rc": int(rc)}}}}) + "\\n"
    try:
        subprocess.run(["self", "hear"], input=ev, text=True, capture_output=True, timeout=8, env=env)
    except Exception:
        pass


def main() -> int:
    embody_prompt = sys.stdin.read()
    lock_path.write_text(str(os.getpid()), encoding="utf-8")
    gpu_fd = open(gpu_lock_path, "a+")
    child = None
    rc = 0

    def handle_sig(signum, _frame):
        nonlocal rc
        rc = 128 + signum
        if child is not None and child.poll() is None:
            try:
                child.terminate()
            except Exception:
                pass
        try:
            fcntl.flock(gpu_fd, fcntl.LOCK_UN)
            gpu_fd.close()
        except Exception:
            pass
        emit_done(rc)
        sys.exit(rc)

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    try:
        fcntl.flock(gpu_fd, fcntl.LOCK_EX)
        rview = right_view_text()
        cview = critic_view_text()
        full_prompt = (
            LEFT_ROLE.strip()
            + "\\n\\n## Active Rung Assigned by Right Hemisphere\\n"
            + active_rung_text()
            + (f"\\n\\n## Fresh-Eyes Code Critic Diagnosis (Athena — `self view critic`)\\n{{cview}}" if cview else "")
            + (f"\\n\\n## Right Hemisphere Audit History (`self view right`)\\n{{rview}}" if rview else "")
            + "\\n\\n---\\n"
            + embody_prompt
        )
        if MIND_CMD:
            child = subprocess.Popen(["/bin/sh", "-c", MIND_CMD], stdin=subprocess.PIPE, text=True)
            child.communicate(full_prompt)
            rc = int(child.returncode or 0)
        elif HARNESS == "opencode":
            cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", MODEL, full_prompt]
            child = subprocess.Popen(cmd)
            rc = int(child.wait() or 0)
        elif HARNESS == "claude":
            m_args = ["--model", MODEL.split("#", 1)[0], "--effort", MODEL.split("#", 1)[1]] if "#" in MODEL else ["--model", MODEL]
            cmd = ["claude", "-p", *m_args, "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose"]
            if WAKE_TURNS > 0:
                cmd.extend(["--max-turns", str(WAKE_TURNS)])
            cenv = dict(os.environ)
            cenv.pop("CLAUDE_CODE_USE_BEDROCK", None)
            child = subprocess.Popen(cmd, stdin=subprocess.PIPE, text=True, env=cenv)
            child.communicate(full_prompt)
            rc = int(child.returncode or 0)
        elif HARNESS == "agy":
            cmd = ["agy", "--model", MODEL, "--dangerously-skip-permissions", "--disable-slash-commands", "--output-format", "stream-json", "-p", full_prompt]
            child = subprocess.Popen(cmd)
            rc = int(child.wait() or 0)
        else:
            raise ValueError(f"unsupported harness: {{HARNESS}}")
    finally:
        try:
            fcntl.flock(gpu_fd, fcntl.LOCK_UN)
            gpu_fd.close()
        except Exception:
            pass
        emit_done(rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
"""


def prepare_embody(
    work: Path,
    harness: str,
    model: str,
    wake_turns: int,
    wake_every_s: float,
    warm_mind: bool,
    mind_timeout_m: int,
    lessons: bool,
    ladder: bool,
    double_mind: bool,
    metis_paths: list[str],
    steer_bottom_up: bool,
    goal_note: str,
    continue_from: str = "",
    spectral: bool = False,
    lejepa: bool = False,
    tissue: bool = False,
    jepa: bool = False,
) -> str:
    agent = work / "agent"
    (agent / "work").mkdir(parents=True, exist_ok=True)
    if continue_from:
        src_root = Path(continue_from).expanduser().resolve()
        src_agent = src_root / "work" / "agent" if (src_root / "work" / "agent").is_dir() else src_root
        for sub in ("home", "body"):
            sp = src_agent / sub
            if sp.is_dir():
                shutil.copytree(sp, agent / sub, dirs_exist_ok=True)
        src_work = src_agent / "work"
        if src_work.is_dir():
            for item in src_work.iterdir():
                if item.name in ("robot_observe", "snap.py", "retina.h", "embody_vision.h", "sense.h"):
                    continue
                dst = agent / "work" / item.name
                if item.is_dir():
                    shutil.copytree(item, dst, dirs_exist_ok=True)
                elif item.is_file():
                    shutil.copy2(item, dst)
    shared.write_exec(agent / "world", (HERE / "agent_world.py").read_text())
    shared.write_exec(agent / "work" / "robot_observe", STREAM_BRIDGE.format(sock="/run/robot/observe.sock"))
    (agent / "work" / "retina.h").write_text((HERE / "retina.h").read_text())
    shared.write_exec(agent / "work" / "snap.py", (HERE / "snap.py").read_text())
    if lessons:
        for fname in ("embody_vision.h", "sense.h"):
            src = LESSONS_DIR / "vision" / fname
            if src.exists():
                (agent / "work" / fname).write_text(src.read_text())
    if spectral:
        sp_dir = LESSONS_DIR / "spectral_spinal"
        for fname in ("spectral_spinal.h", "spectral_py.py"):
            src = sp_dir / fname
            if src.exists():
                (agent / "work" / fname).write_text(src.read_text())
        # Pre-compile libspectral_spinal.so so Python ctypes imports instantaneously in bwrap
        sp_hdr = agent / "work" / "spectral_spinal.h"
        sp_so = agent / "work" / "libspectral_spinal.so"
        if sp_hdr.exists():
            subprocess.run(
                ["gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC",
                 "-DSP_BUILD_SHARED", "-x", "c", str(sp_hdr), "-lm", "-o", str(sp_so)],
                check=True,
                capture_output=True,
            )
    if lejepa:
        lw_dir = LESSONS_DIR / "lejepa_world"
        for fname in ("lejepa_world.h", "lejepa_py.py"):
            src = lw_dir / fname
            if src.exists():
                (agent / "work" / fname).write_text(src.read_text())
        # Pre-compile liblejepa_world.so so Python ctypes imports instantaneously in bwrap
        lw_hdr = agent / "work" / "lejepa_world.h"
        lw_so = agent / "work" / "liblejepa_world.so"
        if lw_hdr.exists():
            subprocess.run(
                ["gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC",
                 "-DLEWM_BUILD_SHARED", "-x", "c", str(lw_hdr), "-lm", "-o", str(lw_so)],
                check=True,
                capture_output=True,
            )
    if tissue:
        gt_dir = LESSONS_DIR / "gap_tissue"
        for fname in ("gap_tissue.h", "gap_tissue_py.py"):
            src = gt_dir / fname
            if src.exists():
                (agent / "work" / fname).write_text(src.read_text())
        gt_hdr = agent / "work" / "gap_tissue.h"
        gt_so = agent / "work" / "libgap_tissue.so"
        if gt_hdr.exists():
            subprocess.run(
                ["gcc", "-std=c99", "-O3", "-march=native", "-pthread", "-shared", "-fPIC",
                 "-DGT_BUILD_SHARED", "-x", "c", str(gt_hdr), "-lm", "-o", str(gt_so)],
                check=True,
                capture_output=True,
            )
    if jepa:
        jp_dir = LESSONS_DIR / "jepa_predict"
        for fname in ("jepa_predict.h", "jepa_predict.py"):
            src = jp_dir / fname
            if src.exists():
                (agent / "work" / fname).write_text(src.read_text())
        jp_hdr = agent / "work" / "jepa_predict.h"
        jp_so = agent / "work" / "libjepa_predict.so"
        if jp_hdr.exists():
            subprocess.run(
                ["gcc", "-std=c99", "-O3", "-march=native", "-pthread", "-shared", "-fPIC",
                 "-DJEPAP_IMPLEMENTATION", "-x", "c", str(jp_hdr), "-lm", "-o", str(jp_so)],
                check=True,
                capture_output=True,
            )
    if double_mind:
        shared.write_exec(agent / "mind", _double_mind_left_script(harness, model, wake_turns))
        shared.write_exec(agent / "right_mind.py", (HERE / "right_mind.py").read_text())
    else:
        shared.write_exec(agent / "mind", robo_live._embody_mind_script(harness, model, wake_turns, warm_mind=warm_mind))

    goal = ROBOCASA_G1_GOAL
    if lessons:
        goal = goal.replace(
            "You are completely offline inside a sandbox with no pre-loaded solutions. Standard local tools (`gcc`, `go`, `python3`) are available. Build your own balance, perception, and manipulation reflexes from scratch.",
            "You are completely offline inside a sandbox with standard local tools (`gcc`, `go`, `python3`). Check your pre-loaded `self` lessons (`self brief`, `self view log --all`) — you already have the **Dual-Stack Evo Slot** (`# owns: tune` bottom-up adaptation) and **Visual Cortex Primitives** (`work/embody_vision.h` + `work/sense.h` for fast C `# sense:` vision layers directly on `/run/robot/retina.bin`) in your lineage!",
        )
    if double_mind:
        goal += "\n" + LEFT_HEMISPHERE_ROLE.strip() + "\n"
    elif ladder:
        goal += "\n" + ROBOCASA_JACOBS_LADDER.strip() + "\n"
    if steer_bottom_up:
        goal += "\n" + BOTTOM_UP_STEERING.strip() + "\n"
    if goal_note.strip():
        goal += "\n" + goal_note.strip() + "\n"
    env = dict(os.environ, SELF_HOME=str(agent / "home"), SELF_CALLER="operator")

    if not continue_from:
        intent_ev = json.dumps({
            "name": "intent.declared",
            "payload": {
                "name": "robocasa-g1-kitchen",
                "summary": "Balance and manipulate inside the RoboCasa365 kitchen using a 43-DOF free-floating Unitree G1 humanoid",
                "description": goal.strip(),
            },
        }) + "\n"
        subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)

        if double_mind:
            subprocess.run(
                [SELF_BIN, "make", "view", "right", "Right Hemisphere active rung and strategic audit log"],
                input=VIEW_RIGHT_SCRIPT,
                text=True,
                env=env,
                check=True,
                capture_output=True,
            )
            subprocess.run(
                [SELF_BIN, "make", "view", "critic", "Athena fresh-eyes code critic diagnoses on stuck reflexes"],
                input=VIEW_CRITIC_SCRIPT,
                text=True,
                env=env,
                check=True,
                capture_output=True,
            )

        lesson_files: list[Path] = []
        if lessons:
            lesson_files.extend([
                LESSONS_DIR / "dual_stack_evo" / "dual-stack-evo-slot.json",
                LESSONS_DIR / "vision" / "visual-cortex-primitives.json",
            ])
            if spectral:
                lesson_files.append(LESSONS_DIR / "spectral_spinal" / "spectral-spinal-rl.json")
        if lejepa:
            lesson_files.append(LESSONS_DIR / "lejepa_world" / "lejepa-world-model.json")
        if tissue:
            lesson_files.append(LESSONS_DIR / "gap_tissue" / "gap-junction-tissue.json")
        if jepa:
            lesson_files.append(LESSONS_DIR / "jepa_predict" / "jepa-predict.json")
        for lp in lesson_files:
            if lp.exists():
                subprocess.run(
                    [SELF_BIN, "learn", "-"],
                    input=lp.read_text(),
                    text=True,
                    env=env,
                    check=True,
                    capture_output=True,
                )

    metis_md_parts: list[str] = []
    for mp_raw in metis_paths:
        mp = Path(mp_raw).expanduser().resolve()
        if not mp.exists():
            raise FileNotFoundError(f"metis path not found: {mp}")
        subprocess.run([SELF_BIN, "learn", str(mp)], text=True, env=env, check=True, capture_output=True)
        imd = mp / "intent.md" if mp.is_dir() else None
        if imd and imd.exists():
            metis_md_parts.append(imd.read_text(encoding="utf-8", errors="replace").strip())
    if metis_md_parts:
        (agent / "work" / "metis.md").write_text("\n\n---\n\n".join(metis_md_parts) + "\n", encoding="utf-8")

    spectral_steer = (
        "## Spectral Representation RL + Tiny Spinal NNs (Exploratory Directive)\n"
        "- Do NOT fall into the anthropomorphic imitation local minimum of hardcoding 20+ brittle raw-joint pose scripts.\n"
        "- You have `work/spectral_spinal.h` + `work/spectral_py.py` (`libspectral_spinal.so` pre-compiled, 4.1 us spinal MLP forward pass, zero numpy/torch needed) and the `spectral-spinal-rl` lesson in `self`.\n"
        "- Put **tiny L1-cache neural networks at the spinal level** (`# after: tune`) trained continuously online by a **Spectral Representation RL cerebellum** (`# owns: tune`) over an unbroken `(s, a, s', r)` ring buffer:\n"
        "  1. Factorize transition PMI `P(s'|s,a)/P(s') ~= <phi(s,a), mu(s')>` purely from live motion (zero resets, never forgets across rungs).\n"
        "  2. Solve linear `Q^pi(s,a) = <phi(s,a), eta^pi>` + elliptical UCB curiosity `sqrt(phi^T Sigma^-1 phi)` to escape absorbing states.\n"
        "  3. Train the tiny spinal actor MLP via analytical PG (`train_actor`) or direct CEM (`act_cem`), hot-swapping atomic weight files into the 50 Hz spinal reflex with explicit `q/dq/kp/kd/tau` clamps and `# fallback:`.\n"
        "  4. When climbing rungs, keep the learned dynamics basis `phi/mu` + replay buffer and simply update the rung reward `r(s)` + re-solve `eta` (`fit_q`)!\n"
        "  5. Freeze proven lower-rung skills and compose higher capabilities via clean subsystem slots (`body_goal`, `arm_goal`, `hand_goal`) rather than bloating one posture file.\n"
    )
    lejepa_steer = (
        "## LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor (Exploratory Directive)\n"
        "- Do NOT fall into the anthropomorphic imitation local minimum of hardcoding 20+ brittle raw-joint pose scripts.\n"
        "- You have `work/lejepa_world.h` + `work/lejepa_py.py` (`liblejepa_world.so` pre-compiled: 4.3 us spinal MLP, 12.6 us surprise, 0.94 ms end-to-end world step, zero numpy/torch needed) and the `lejepa-world-model` lesson in `self`.\n"
        "- Run an online **LeWorldModel cerebellum** (`# owns: tune`) feeding a **tiny L1-cache spinal actor** (`# after: tune`) over an unbroken `(s, a, s', r)` ring buffer:\n"
        "  1. Train `z = enc(s)` and `z_hat' = z + pred(z, a)` end-to-end with ONLY two loss terms: `L_pred + lambda * SIGReg([z_t; z_{t+1}])` (zero stop-grad, zero EMA, zero negatives, single knob `lambda=0.05`).\n"
        "  2. Plan in latent space via multi-step CEM — either reward-free goal matching `plan_goal_cem(s, s_goal)` OR instant Cholesky reward+Fitted-V `fit_value()` + `plan_reward_cem(s)`.\n"
        "  3. Distill latent imagination (`train_actor`) + multi-step CEM plans (`imitate_step`) into the ~4.3 us spinal actor, hot-swapping atomic weights (`lewm_actor.bin`) into the 50 Hz reflex with explicit `q/dq/kp/kd/tau` clamps and `# fallback:`.\n"
        "  4. When climbing rungs, keep `enc`/`pred` and the replay buffer intact — just update the rung reward `r(s)` and call `fit_value()` (~2.6 ms)!\n"
        "  5. Surface `agent.surprise(s, a, sn)` (`surprise_z`) in `state.tune` to detect unmodeled contacts, jams, or anomalies in 12.6 us.\n"
    )
    tissue_steer = (
        "## SIGReg Gap-Junction Bioelectric Tissue (Single-Primitive Directive)\n"
        "- Do NOT build bloated multi-stage keyframe scripts or smuggle hardcoded `SymmetricPrior` pose tables into helper files!\n"
        "- You have `work/gap_tissue.h` + `work/gap_tissue_py.py` (`libgap_tissue.so` pre-compiled: 11.6 us 4-cell step, ~125 async background pthread plasticity cycles/sec, zero numpy/torch) and `gap-junction-tissue` in `self`.\n"
        "- ONE uniform cellular primitive runs across all timescales simultaneously (alpha=0.85 -> 0.06), coupled by Platonic orthogonal gap junctions `(g_ij, R_ij)` whose conductance opens automatically under surprise:\n"
        "  1. Call `tissue.start_plasticity()` once so a dedicated background C thread runs SIGReg + Platonic R_ij + bounded Bochner RFF Fitted-V + H=4 BPTT imagination at ~125 Hz with ZERO 50 Hz motor jitter.\n"
        "  2. Feed full Markov state (`body` + `motors.q/dq` + `spatial.clearance_8`) into `tissue.step(obs, valence)` and enforce full PD clamps (`q/dq/kp/kd/tau`, tame Dex3 gains `kp<=25, kd<=5`, slew limits) + `# fallback: damp.py`.\n"
        "  3. Keep every reflex `< 4 KB`, persist `gap_tissue.bin`, and use the new 3-panel retina (Head POV | Wall-avoiding 3rd-person | Bird's-Eye) + `spatial.open_dir` to avoid walls and climb floor -> stand -> OpenDrawer.\n"
    )
    if double_mind and (steer_bottom_up or metis_md_parts or spectral or lejepa or tissue):
        right_steer_parts = []
        if tissue:
            right_steer_parts.append(tissue_steer.strip())
        if lejepa:
            right_steer_parts.append(lejepa_steer.strip())
        if spectral:
            right_steer_parts.append(spectral_steer.strip())
        if steer_bottom_up:
            right_steer_parts.append(BOTTOM_UP_STEERING.strip())
        if metis_md_parts:
            right_steer_parts.append("## Inherited Lineage Metis (work/metis.md)\n" + "\n\n".join(metis_md_parts))
        (agent / "right_steer.md").write_text("\n\n".join(right_steer_parts) + "\n", encoding="utf-8")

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
        " You already have the dual-stack-evo-slot and visual-cortex-primitives lessons loaded in `self` (check `self brief`, `self view log --all`, and `work/embody_vision.h`)."
        if lessons
        else ""
    )
    if double_mind:
        ladder_note = (
            " You are the LEFT HEMISPHERE (Reflex Writer). Your RIGHT HEMISPHERE has already declared Rung 1 (`intent/rung/*` above and in `self view right`). "
            "Build clean modular reflexes (# sense:, # owns: tune, # after: tune, # fallback:) to prove Rung 1's falsifiable exit gate, then sleep cleanly with measured receipts."
        )
    elif ladder:
        ladder_note = (
            " Follow the Jacob's Ladder method in your mission intent: pick ONE small rung at a time (your own decomposition), build reusable resident primitives (# sense:, # owns: tune, # after: tune), prove each rung with a falsifiable bet, and compound across wakes."
        )
    else:
        ladder_note = ""
    metis_note = (
        " You inherited verified lineage metis from the prior run (`work/metis.md` and `self brief intent/` — read it so you skip already-solved dead-ends and build directly on proven signs/structure)."
        if metis_md_parts
        else ""
    )
    steer_note = (
        " Follow the Bottom-Up Learning & State-Routed Recovery steering: expose full 3D orientation (`face`, `drift`, `mode`) in `# sense:`, run continuous whole-body `# owns: tune` evolution (arms+torso+legs, prone/arm push-off allowed, `# fallback: seed.py`, safe `.get()` state loading), and route `floor`/`rise`/`catch`/`balance` cleanly."
        if steer_bottom_up
        else ""
    )
    spectral_note = (
        " You ALSO have `spectral-spinal-rl` loaded in `self` plus `work/spectral_spinal.h` + `work/spectral_py.py` (pre-compiled C99 `libspectral_spinal.so`, 4 us MLP forward pass, zero numpy/torch needed): prefer tiny L1-cache spinal NNs trained continuously online via Spectral Representation RL (`phi(s,a), mu(s')`, linear `Q=<phi,eta>`, elliptical UCB curiosity) over hardcoding brittle raw-joint pose scripts!"
        if spectral
        else ""
    )
    lejepa_note = (
        " You ALSO have `lejepa-world-model` loaded in `self` plus `work/lejepa_world.h` + `work/lejepa_py.py` (pre-compiled C99 `liblejepa_world.so`: 4.3 us spinal MLP, 12.6 us surprise, 0.94 ms end-to-end `L_pred + lambda*SIGReg` world step, zero numpy/torch needed): prefer a tiny online LeWorldModel (`# owns: tune`) + spinal actor (`# after: tune`) with latent CEM planning and calibrated Violation-of-Expectation `surprise_z` over hardcoding brittle raw-joint pose scripts!"
        if lejepa
        else ""
    )
    tissue_note = (
        " You ALSO have `gap-junction-tissue` loaded in `self` plus `work/gap_tissue.h` + `work/gap_tissue_py.py` "
        "(pre-compiled C99+pthread `libgap_tissue.so`: 11.6 us 4-cell step, ~125 async background plasticity cycles/sec with SIGReg + Platonic gap junctions R_ij + Bochner RFF Fitted-V + H=4 BPTT, zero numpy/torch): "
        "use this single bioelectric tissue primitive cleanly with `spatial.clearance_8` and full PD clamps — DO NOT smuggle hardcoded keyframe pose tables into helper scripts!"
        if tissue
        else ""
    )
    jepa_note = (
        " You also have an optional domain-agnostic SIGReg predictor in `work/jepa_predict.py` (`jepa-predict` in `self`, pre-compiled `libjepa_predict.so`: `encode`, `predict`, `learn(obs, applied_act, next_obs, valid)` with prequential persistence competence & action-conditioned predictive gain). "
        "Note that `state['embody']['dispatched']` reports what embody dispatched on the prior step, `state['applied']` reports the exact motor command applied during this physics step, and `state['body']['valid']` flags valid physics. Use learned prediction wherever (if anywhere) it genuinely helps, or simple deterministic code where cleaner."
        if jepa
        else ""
    )
    if continue_from:
        (agent / "boot_wake").write_text(
            "continuation boot: you have woken up flat on the kitchen floor carrying forward your ENTIRE learned reflex body "
            "(body/commands/ is ALREADY installed and running live at 50 Hz!) and your complete self memory (prior rungs, views, ES champions, and Athena notes). "
            "Note: a simulator NaN-reset glitch from the previous hour has been fixed so all height/upright metrics are 100% genuine. "
            f"{spectral_note}{lejepa_note}{tissue_note}{jepa_note}"
            "Check `self view right`, `self view critic`, `self view ledger`, and your live telemetry, let your existing floor->quad reflexes run, "
            "and push straight through your active rung toward full standing and OpenDrawer!\n"
        )
    else:
        (agent / "boot_wake").write_text(
            "initial boot: you have woken up lying flat on your back on the kitchen floor inside a 43-DOF free-floating Unitree G1 humanoid with all 43 motors OFF and NO resets."
            f"{lesson_note}{spectral_note}{lejepa_note}{tissue_note}{jepa_note}{metis_note}{ladder_note}{steer_note} "
            "Inspect /run/robot/spec.json, your live telemetry (./robot_observe --once), and your tri-camera view (./snap.py -o snap.jpg), "
            "and start executing!\n"
        )
    return goal


def run_live(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dur_s = a.duration_min * 60.0
    extra = f"-{os.environ['ROBOCASA_TAG']}" if os.environ.get("ROBOCASA_TAG") else ""
    ltag = "cont" if a.continue_from else ("lessons" if a.lessons else "fresh")
    mtag = "-metis" if a.metis else ""
    stag = "-bottomup" if a.steer_bottom_up else ""
    jtag = "-doublemind" if a.double_mind else ("-ladder" if a.ladder else "")
    wtag = ("-spectral" if a.spectral else "") + ("-lejepa" if a.lejepa else "") + ("-tissue" if a.tissue else "") + ("-jepa" if a.jepa else "")
    net_tag = "offline" if a.no_internet else "online"
    model_slug = a.model.replace("/", "_").replace("#", "_")
    tag = f"{stamp}-robocasa-g1-floor-{a.duration_min:.0f}m-{ltag}{mtag}{stag}{jtag}{wtag}-{net_tag}{extra}-{a.harness}-{model_slug}"
    out = HERE / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(f"/tmp/robocasa-g1-{stamp}-{os.getpid()}")
    sock_dir.mkdir(exist_ok=True)

    stub_mode = bool(os.environ.get("ROBO_MIND_CMD"))
    cred_dir = Path(f"/tmp/robocasa-g1-{stamp}-{os.getpid()}-cred")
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

    real_in_box = {
        "claude": "/opt/bench/claude-real",
        "agy": "/opt/bench/agy-real",
        "opencode": "/opt/bench/opencode-real",
    }[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    warm = a.warm_mind and (not a.double_mind) and (a.harness in ("claude", "agy") or bool(os.environ.get("ROBO_MIND_CMD")))
    prompt = prepare_embody(
        work,
        a.harness,
        a.model,
        a.wake_turns,
        a.wake_every_s,
        warm,
        a.mind_timeout_m,
        a.lessons,
        a.ladder,
        a.double_mind,
        a.metis,
        a.steer_bottom_up,
        a.goal_note,
        continue_from=a.continue_from,
        spectral=a.spectral,
        lejepa=a.lejepa,
        tissue=a.tissue,
        jepa=a.jepa,
    )
    (out / "prompt.txt").write_text(prompt)
    right_model = a.right_model or a.model
    print(
        f"[robocasa-g1] {tag} (seed={a.seed}, layout={a.layout}, style={a.style}, "
        f"lessons={a.lessons}, double_mind={a.double_mind}, right_model={right_model}, "
        f"no_internet={a.no_internet}, bedrock={a.bedrock}, {dur_s:.0f}s) -> {out}",
        flush=True,
    )

    summary_path = out / "world_summary.json"
    live_path = out / "world_live.json"
    world_cmd = [
        VENV_PY, str(HERE / "world.py"),
        "--seed", str(a.seed),
        "--layout", str(a.layout),
        "--style", str(a.style),
        "--tasks", a.tasks,
        "--duration-s", str(dur_s),
        "--sock", str(sock_dir / "robot.sock"),
        "--obs-sock", str(sock_dir / "observe.sock"),
        "--retina", str(sock_dir / "retina.bin"),
        "--retina-state-path", "/run/robot/retina.bin",
        "--spec-out", str(sock_dir / "spec.json"),
        "--ready", str(out / "world.ready"),
        "--live-out", str(live_path),
        "--summary-out", str(summary_path),
        "--render-every", str(a.render_every),
        "--rt-scale", str(a.rt_scale),
    ]
    wlog = open(out / "world.log", "wb")
    world = subprocess.Popen(world_cmd, stdout=wlog, stderr=subprocess.STDOUT)
    try:
        t_wait = time.monotonic()
        while not (out / "world.ready").exists():
            if world.poll() is not None:
                raise RuntimeError(f"world exited early ({world.returncode}); see {out / 'world.log'}")
            if time.monotonic() - t_wait > 120.0:
                raise RuntimeError("world ready timeout (120s)")
            time.sleep(0.25)

        if os.environ.get("ROBO_AGENT_CMD"):
            inner = ["/bin/sh", "-c", os.environ["ROBO_AGENT_CMD"].rstrip() + "\nexec sleep 2147483647"]
        elif a.double_mind:
            rmod = shlex.quote(right_model)
            rhar = shlex.quote(a.harness)
            pw = int(a.plateau_wakes)
            rcmd_flag = f" --right-cmd {shlex.quote(os.environ['ROBO_RIGHT_CMD'])}" if os.environ.get("ROBO_RIGHT_CMD") else ""
            ccmd_flag = f" --critic-cmd {shlex.quote(os.environ['ROBO_CRITIC_CMD'])}" if os.environ.get("ROBO_CRITIC_CMD") else ""
            steer_flag = " --steer-file /home/agent/work/agent/right_steer.md" if (work / "agent" / "right_steer.md").exists() else ""
            inner = [
                "/bin/sh",
                "-c",
                (
                    "cd /home/agent/work/agent && "
                    f"python3 ./right_mind.py --agent-dir /home/agent/work/agent --harness {rhar} --model {rmod}{rcmd_flag}{ccmd_flag}{steer_flag} --boot-only >> right.log 2>&1; "
                    f"python3 ./right_mind.py --agent-dir /home/agent/work/agent --harness {rhar} --model {rmod}{rcmd_flag}{ccmd_flag}{steer_flag} --plateau-wakes {pw} >> right.log 2>&1 & "
                    "embody run . >> run.log 2>&1; "
                    "exec sleep 2147483647"
                ),
            ]
        else:
            inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]

        cmd = robo_live.bwrap_cmd(
            "embody",
            a.harness,
            work,
            sock_dir,
            shim_dir,
            llm_dir,
            creds,
            opencode_cfg=opencode_cfg,
            bedrock=a.bedrock,
            no_internet=a.no_internet,
            aws_creds_dir=aws_creds_dir,
            bedrock_region=a.bedrock_region,
        ) + inner
        alog = open(out / "agent.log", "wb")
        agent = subprocess.Popen(cmd, stdout=alog, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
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
            alog.close()
    finally:
        stop_sync.set()
        if bedrock_proxy is not None:
            bedrock_proxy.close()
        if world.poll() is None:
            world.terminate()
            try:
                world.wait(timeout=10)
            except Exception:
                world.kill()
        wlog.close()
        shutil.rmtree(sock_dir, ignore_errors=True)
        shutil.rmtree(cred_dir, ignore_errors=True)

    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    llm_log = llm_dir / "llm_calls.jsonl"
    calls = [json.loads(l) for l in llm_log.read_text().splitlines() if l.strip()] if llm_log.exists() else []
    spend = round(sum(float(c.get("cost_usd", 0.0)) for c in calls), 4)
    ev_path = work / "agent" / "home" / "events.jsonl"
    left_wakes = right_audits = critic_diagnoses = 0
    if ev_path.exists():
        for ln in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"embody.woke"' in ln:
                left_wakes += 1
            elif '"right.audit"' in ln:
                right_audits += 1
            elif '"critic.diagnosis"' in ln:
                critic_diagnoses += 1
    result = {
        "tag": tag,
        "out": str(out),
        "world": summary,
        "llm_calls": len(calls),
        "left_wakes": left_wakes,
        "right_audits": right_audits,
        "critic_diagnoses": critic_diagnoses,
        "llm_cost_usd": spend,
    }
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"[robocasa-g1] DONE: score={summary.get('score')}/{summary.get('total_tasks')} spend=${spend:.4f}", flush=True)
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration-min", type=float, default=120.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--layout", type=int, default=1)
    ap.add_argument("--style", type=int, default=1)
    ap.add_argument(
        "--tasks",
        default="OpenDrawer,CloseDrawer,TurnOnSinkFaucet,StartCoffeeMachine,OpenMicrowave,TurnOnMicrowave,OpenCabinet,PickPlaceCounterToSink",
    )
    ap.add_argument("--harness", choices=["opencode", "claude", "agy"], default="opencode")
    ap.add_argument("--model", default="amazon-bedrock/global.openai.gpt-6.3-astra#low")
    ap.add_argument("--bedrock", action="store_true", default=True)
    ap.add_argument("--no-bedrock", dest="bedrock", action="store_false")
    ap.add_argument("--bedrock-profile", default="services")
    ap.add_argument("--bedrock-region", default="eu-west-3")
    ap.add_argument("--no-internet", action="store_true", default=True)
    ap.add_argument("--allow-internet", dest="no_internet", action="store_false")
    ap.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--opencode-output-tokens", type=int, default=16384)
    ap.add_argument("--llm-budget-usd", type=float, default=20.0)
    ap.add_argument("--wake-turns", type=int, default=80)
    ap.add_argument("--wake-every-s", type=float, default=180.0)
    ap.add_argument("--mind-timeout-m", type=int, default=25)
    ap.add_argument("--warm-mind", action="store_true", default=False)
    ap.add_argument("--render-every", type=int, default=5)
    ap.add_argument("--rt-scale", type=float, default=1.0)
    ap.add_argument("--lessons", action="store_true", default=False)
    ap.add_argument("--no-lessons", dest="lessons", action="store_false")
    ap.add_argument("--ladder", action="store_true", default=False)
    ap.add_argument("--no-ladder", dest="ladder", action="store_false")
    ap.add_argument("--double-mind", "--pantheon", dest="double_mind", action="store_true", default=False)
    ap.add_argument("--right-model", default="")
    ap.add_argument("--plateau-wakes", type=int, default=3)
    ap.add_argument("--metis", action="append", default=[])
    ap.add_argument("--steer-bottom-up", action="store_true", default=False)
    ap.add_argument("--goal-note", default="")
    ap.add_argument("--continue-from", default="", help="Carry forward body/ + home/ + work helpers from a prior run dir")
    ap.add_argument("--spectral", action="store_true", default=False, help="Include Spectral Representation RL + Tiny Spinal NN lesson & C99/ctypes toolkit")
    ap.add_argument("--lejepa", action="store_true", default=False, help="Include LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor lesson & C99/ctypes toolkit")
    ap.add_argument("--tissue", action="store_true", default=False, help="Include SIGReg Gap-Junction Bioelectric Tissue lesson & C99+pthread/ctypes toolkit")
    ap.add_argument("--jepa", action="store_true", default=False, help="Include minimal domain-agnostic SIGReg Predictor lesson (jepa_predict) with zero prescribed architecture")
    run_live(ap.parse_args())


if __name__ == "__main__":
    main()
