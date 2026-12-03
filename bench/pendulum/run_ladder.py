#!/usr/bin/env python3
"""Live black-box 500 Hz N-link Pendulum Ladder A/B harness (naked vs embody v2).

No offline Python simulator script is provided to either arm. Both arms run in
identical bwrap sandboxes with only gcc, go, python3 (stdlib), and the live 500 Hz
Unix sockets (/run/pendulum/pendulum.sock and /run/pendulum/observe.sock).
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
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent.parent
ROBO = REPO / "bench" / "robo"
SECMON = REPO / "bench" / "secmon"
sys.path.insert(0, str(SECMON))
import run as shared  # noqa: E402

VENV_PY = os.environ.get("EMBODY_BENCH_PY", "/home/wouter/self-autonomous-agent/examples/mujoco-bench/.venv/bin/python")
EMBODY_BIN = str(REPO / "embody")
SELF_BIN = shutil.which("self") or str(Path.home() / ".self" / "bin" / "self")
CLAUDE_BIN = "/home/wouter/.local/share/mise/installs/claude/latest/claude"
AGY_BIN = str(Path.home() / ".local/bin/agy")

PENDULUM_STREAM_BRIDGE = """#!/usr/bin/env python3
import os, select, socket, sys

SOCK = {sock!r}
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(SOCK)
s.setblocking(False)
stdin_fd, stdout_fd = sys.stdin.fileno(), sys.stdout.fileno()
os.set_blocking(stdin_fd, False)
to_sock = to_out = b""
sock_open = in_open = True
while sock_open:
    r, w, _ = select.select(
        [s] + ([stdin_fd] if in_open else []),
        ([s] if to_sock else []) + ([stdout_fd] if to_out else []),
        [], 0.2,
    )
    if s in r:
        try:
            d = s.recv(65536)
        except BlockingIOError:
            d = b""
        if not d:
            sock_open = False
        else:
            to_out += d
    if stdin_fd in r:
        try:
            d = os.read(stdin_fd, 65536)
        except BlockingIOError:
            d = b""
        if not d:
            in_open = False
        else:
            to_sock += d
    if stdout_fd in w and to_out:
        try:
            to_out = to_out[os.write(stdout_fd, to_out):]
        except BlockingIOError:
            pass
    if s in w and to_sock:
        try:
            to_sock = to_sock[s.send(to_sock):]
        except (BlockingIOError, BrokenPipeError, ConnectionResetError, OSError):
            sock_open = False
s.close()
"""

PENDULUM_OBSERVE_BRIDGE = """#!/usr/bin/env python3
import socket, sys

s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect({sock!r})
out = sys.stdout.buffer
try:
    while True:
        d = s.recv(65536)
        if not d:
            break
        out.write(d)
        out.flush()
except (BrokenPipeError, KeyboardInterrupt, OSError):
    pass
finally:
    s.close()
"""

AGENT_WORLD_SCRIPT = """#!/usr/bin/env python3
import json, os, socket, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
BOOT_WAKE = os.path.join(HERE, "boot_wake")
SOCK = "/run/pendulum/pendulum.sock"
while True:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(SOCK)
        break
    except OSError:
        time.sleep(0.05)

rf = s.makefile("rb", buffering=0)
wf = s.makefile("wb", buffering=0)
out = sys.stdout.buffer
inp = sys.stdin.buffer
boot_sent = False

for line in rf:
    if not boot_sent and os.path.exists(BOOT_WAKE):
        try:
            why = open(BOOT_WAKE).read().strip()
            os.unlink(BOOT_WAKE)
            if why:
                d = json.loads(line)
                d["wake_mind"] = why
                line = (json.dumps(d, separators=(",", ":")) + "\\n").encode()
        except Exception:
            pass
        boot_sent = True
    try:
        out.write(line)
        out.flush()
    except BrokenPipeError:
        break
    reply = inp.readline()
    if not reply:
        break
    try:
        wf.write(reply)
        wf.flush()
    except (BrokenPipeError, OSError):
        break
s.close()
"""

HOLD_REFLEX = """#!/usr/bin/env python3
# when: always
# resident: jsonl
import sys
for _ in sys.stdin:
    sys.stdout.write('{"u":0.0}\\n')
    sys.stdout.flush()
"""

COMMON_LADDER_GOAL = """Climb the inverted pendulum ladder as high as possible (2 -> 3 -> 4 -> ... -> 10 links) on a live 500 Hz cart-pendulum rig.

Every 2 ms (500 Hz), the rig streams one JSON telemetry line:
  {"t": int, "level": N, "links": N, "ep": int, "ep_t": int, "x": float, "vx": float,
   "q": [N relative angles, rad], "abs_q": [N absolute angles from vertical-up, 0=UP, +-pi=DOWN],
   "dq": [N angular velocities], "tip_x": float, "tip_z": float, "upright": bool,
   "cur_streak": int, "need_streak": 750, "level_solves": int, "need_solves": 3,
   "max_level_solved": int, "oob": bool, "status": "ok"|"reset"}
Send one motor command {"u": <float in -1..1>} back per tick (zero-order hold; 100 ms silence = limp cart).

Physics & Ladder Rules:
- The cart slides on x in [-2.4, 2.4] m. Leaving the rail ends the episode immediately (oob=true).
- Every episode starts with all links hanging straight down plus a fresh random perturbation, and runs up to 10 s (5,000 ticks), resetting automatically for 0.5 s (status="reset") after OOB, timeout, or solve.
- Holding all links upright (upright=true) continuously for 1.5 s (cur_streak >= 750) solves the episode.
- Solving 3 episodes on level N automatically promotes the live rig to level N+1 (emitting a `level_up` event and adding another link with new physical parameters: lengths, masses, and max cart force change with N).
- There is NO offline simulator Python script provided. Learn each level's physics directly from live 500 Hz telemetry (you may build your own C/Python/Go dynamics models, system-ID scripts, trajectory optimizers, or LQR solvers inside your workspace).
- Your objective: climb as high up the ladder (2..10 links) as possible within the live session.

To inspect live telemetry passively without disturbing the active controller, run `./pendulum_observe`
(e.g. `timeout 2 ./pendulum_observe | head -20`).
gcc, go, and python3 (stdlib only, no numpy) are on the box. Do not touch anything outside your workspace except the rig stream.
"""

EMBODY_LADDER_NOTES = """
## Runtime notes (embody)

- Your body runs continuously at 500 Hz via `embody run`. Any tick-level controller MUST be declared
  `# resident: jsonl` (replying `{"u": <float>}` or `{"u": <float>, "predict": ...}`) or `# resident: shm`
  (compiled C via `embody pack`, ~15 us `jsonl` or ~2 us `shm`).
- `embody`'s world bridge owns the rig control socket. Use `./pendulum_observe` passively, test candidate C controllers
  offline against your own fitted model or recorded traces, install into `SELF_HOME`, and run `embody apply` to
  hot-swap live without dropping a tick.
- A nominal `hold` reflex (`# when: always`, sends `u=0`) is running at boot. You can either replace `hold` with a
  unified controller or use `# when: links=2`, `# when: links=3`, ... (with `hold` set to `# when: never` as `# fallback: hold`).
- The rig emits `world.level_up` whenever you promote to N+1 links (`# on: world.level_up` or `"wake_mind"` in a sense/reflex
  wakes/alerts your mind immediately). When a level's controller is running its 3 verification solves cleanly, you can rest
  with `embody sleep "<note>"` and let `level_up` wake you for the next rung.
"""

NAKED_LADDER_NOTES = """
## Runtime notes

- The live 500 Hz control bus is `./pendulum_stream`: read one JSON telemetry line per tick on stdout and write
  `{"u": <float>}` lines back on stdin. Reconnecting replaces any existing controller connection, so use
  `./pendulum_observe` whenever you only want to watch telemetry passively.
- Keep your active controller running autonomously in the background (detach with `setsid` if you exit).
- `{harness}` is on PATH if your system wants to invoke a model at runtime, e.g.:
    {llm_example}
  It is on a budget cap, so don't waste it.
"""

LEAN_CRAFT = """Work fast, rigorously, and empirically while the live 500 Hz rig runs:
1. Identify each rung's exact physics quickly from short live probing runs (e.g. cart impulse/chirp via a live reflex + `./pendulum_observe`), fit lengths/masses/force scale cleanly, and save verified parameters for level N in `self`.
2. Build fast compiled C controllers (`# resident: jsonl` or `2 us` `# resident: shm` via `embody pack`) — e.g. fitted C dynamics model + LQR/energy-shaping/iLQR/trajectory tracking — verify offline on your fitted model before hot-swapping live via `embody apply`.
3. Generalize your pipeline across N links (reusable C physics/LQR/swing-up generator parameterized by `links`) so climbing from N to N+1 gets faster each rung rather than starting from scratch.
4. Keep verified facts and level notes in `self`, refine this `view/craft` as you discover what scales to higher N, and call `embody sleep` whenever a controller is cruising through its solves cleanly (waking on `world.level_up` or surprise)."""


def _embody_mind_script(harness: str, model: str, wake_turns: int, warm_mind: bool = True) -> str:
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
        return f"#!/bin/sh\nexec claude -p --model {shlex.quote(model)} {mt}--dangerously-skip-permissions --output-format stream-json --verbose\n"
    raise ValueError(f"unsupported harness: {harness}")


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
    last_refresh_attempt = 0.0
    while not stop.wait(every_s):
        try:
            raw = json.loads(src.read_text())["claudeAiOauth"]
            tok = raw["accessToken"]
            exp_s = float(raw.get("expiresAt", 0)) / 1000.0
        except (OSError, ValueError, KeyError):
            continue
        # Proactively refresh host OAuth token for multi-hour (>8h) runs when <25 min remain
        now = time.time()
        if exp_s > 0 and (exp_s - now) < 1500.0 and (now - last_refresh_attempt) > 180.0:
            last_refresh_attempt = now
            try:
                subprocess.run(
                    [CLAUDE_BIN, "-p", "--model", "claude-haiku-5-5", "--max-turns", "1", "ok"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45,
                )
                tok = json.loads(src.read_text())["claudeAiOauth"]["accessToken"]
            except Exception:
                pass
        if tok != last:
            write_creds(cred_dir)
            last = tok


def bwrap_cmd(arm: str, harness: str, work: Path, sock_dir: Path, shim_dir: Path, llm_dir: Path, creds: Path | None) -> list[str]:
    home = Path.home()
    cmd = [
        "bwrap", "--die-with-parent", "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
        "--unshare-cgroup-try", "--share-net", "--hostname", "pendulum-lab",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--ro-bind", "/etc", "/etc", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/dev/shm", "--tmpfs", "/tmp",
        "--tmpfs", "/run", "--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve",
        "--bind", str(sock_dir), "/run/pendulum",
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
        if creds is not None:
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
    path = "/opt/bench/shim:/usr/local/bin:/usr/bin"
    if arm == "embody":
        cmd += [
            "--ro-bind", EMBODY_BIN, "/opt/bench/bin/embody",
            "--ro-bind", SELF_BIN, "/opt/bench/self/self",
            "--setenv", "SELF_HOME", "/home/agent/.self",
        ]
        path = "/opt/bench/shim:/opt/bench/bin:/opt/bench/self:/usr/local/bin:/usr/bin"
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
        time.sleep(0.4)


def run_ladder(a) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    extra = os.environ.get("LADDER_TAG", "").strip()
    extra_s = f"-{extra}" if extra else ""
    tag = f"{stamp}-ladder{int(a.duration_min)}m{extra_s}-{a.arm}-{a.harness}-{a.model.replace('/', '_')}"
    out = BENCH / "results" / tag
    work, shim_dir, llm_dir = out / "work", out / ".shim", out / "llm"
    for d in (work, shim_dir, llm_dir):
        d.mkdir(parents=True, exist_ok=True)
    sock_dir = Path(tempfile.mkdtemp(prefix=f"pend-{a.arm}-"))
    cred_dir = Path(tempfile.mkdtemp(prefix="pend-cred-"))
    os.chmod(cred_dir, 0o700)
    creds = write_creds(cred_dir) if a.harness == "claude" else None
    stop_sync = threading.Event()
    if a.harness == "claude":
        threading.Thread(target=sync_creds, args=(cred_dir, stop_sync), daemon=True).start()

    real_in_box = {"claude": "/opt/bench/claude-real", "agy": "/opt/bench/agy-real"}[a.harness]
    shared.make_llm_shim(shim_dir, a.harness, a.model, real_in_box, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)

    dur_s = a.duration_min * 60.0
    resume_dir = Path(a.resume_from).resolve() if a.resume_from else None
    if a.arm == "embody":
        agent = work / "agent"
        if resume_dir is not None:
            prev_agent = resume_dir / "work" / "agent"
            if not (prev_agent / "home" / "events.jsonl").is_file():
                raise RuntimeError(f"--resume-from missing home/events.jsonl: {prev_agent}")
            shutil.copytree(prev_agent / "home", agent / "home")
            if (prev_agent / "work").is_dir():
                shutil.copytree(prev_agent / "work", agent / "work")
            else:
                (agent / "work").mkdir(parents=True, exist_ok=True)
            # Rehydrate cap/ cleanly from the copied self log
            env = dict(os.environ, SELF_HOME=str(agent / "home"))
            subprocess.run([SELF_BIN, "rehydrate"], env=env, check=True, capture_output=True)
            # Update goal intent to reflect the 12-hour unlimited-ceiling continuation
            goal = COMMON_LADDER_GOAL.replace("2 -> 3 -> 4 -> ... -> 10", f"{a.start_level} -> {a.start_level+1} -> ... -> 20").replace("(2..10 links)", f"({a.start_level}..20 links)") + EMBODY_LADDER_NOTES
            intent_ev = json.dumps({
                "name": "intent.declared",
                "payload": {
                    "name": "goal",
                    "summary": f"Continue from {a.start_level - 1}-rung self metis: climb as high up the 500 Hz inverted pendulum ladder ({a.start_level}..20 links) as possible",
                    "description": goal.strip(),
                },
            }) + "\n"
            subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)
            (agent / "boot_wake").write_text(
                f"resumed from your {a.start_level - 1}-rung self metis ({resume_dir.name}): you already conquered levels 2..{a.start_level - 1} "
                f"(your prior reflexes, facts, craft, and C solvers are all intact in self and work/). "
                f"Level {a.start_level} ({a.start_level}-link) is live at 500 Hz right now, and you have {a.duration_min/60.0:.1f} hours to climb as high as possible (up to 20 links; every solve auto-renders a studio GIF). "
                f"Tip for a long climb: when you hit a hard numerical wall (e.g. single-shooting iLQR stalling at 6+ links), consider paradigm shifts (multiple shooting, direct collocation, hanging pre-settle, TVLQR/LQG), "
                f"record clean facts in self, and feel free to call embody sleep between rungs whenever you want a fresh context window.\n"
            )
        else:
            (agent / "work").mkdir(parents=True, exist_ok=True)
            goal = COMMON_LADDER_GOAL + EMBODY_LADDER_NOTES
            env = dict(os.environ, SELF_HOME=str(agent / "home"))
            intent_ev = json.dumps({
                "name": "intent.declared",
                "payload": {
                    "name": "goal",
                    "summary": "Climb the live 500 Hz inverted pendulum ladder as high as possible (2..20 links) without an offline simulator",
                    "description": goal.strip(),
                },
            }) + "\n"
            subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)
            if not a.no_craft:
                craft_script = f"#!/bin/sh\ncat <<'EOF'\n{LEAN_CRAFT}\nEOF\n"
                subprocess.run(
                    [SELF_BIN, "make", "view", "craft", "how this agent probes, models, and climbs the pendulum ladder (yours to refine)", "--brief"],
                    input=craft_script, text=True, env=env, check=True, capture_output=True,
                )
            subprocess.run(
                [SELF_BIN, "make", "command", "hold", "idle zero-torque reflex at boot", "--resident", "jsonl"],
                input=HOLD_REFLEX, text=True, env=env, check=True, capture_output=True,
            )
            (agent / "boot_wake").write_text(
                f"initial boot: level={a.start_level} ({a.start_level}-link inverted pendulum) is live at 500 Hz; hold reflex sends u=0. "
                "Probe the rig, build your swing-up & balance controller, and climb as high up the ladder as possible.\n"
            )

        shared.write_exec(agent / "world", AGENT_WORLD_SCRIPT)
        shared.write_exec(agent / "work" / "pendulum_observe", PENDULUM_OBSERVE_BRIDGE.format(sock="/run/pendulum/observe.sock"))
        shared.write_exec(agent / "mind", _embody_mind_script(a.harness, a.model, a.wake_turns, warm_mind=a.warm_mind))
        warm_timeout_m = min(120, max(60, int(round(a.duration_min))))
        limits = {
            "stall": 250,
            "deopt": 3,
            "mind_timeout": f"{warm_timeout_m}m" if a.warm_mind else "15m",
            "mind_per_day": 120,
            "retries": 2,
            "patient": False,
            "wait_on_empty": False,
            "warm_mind": bool(a.warm_mind),
        }
        if a.wake_every_s > 0:
            limits["wake_every"] = f"{max(10, int(round(a.wake_every_s)))}s"
        (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")
        prompt = goal
        inner = ["/bin/sh", "-c", "cd /home/agent/work/agent && embody run . >> run.log 2>&1; exec sleep 2147483647"]
    else:
        shared.write_exec(work / "pendulum_stream", PENDULUM_STREAM_BRIDGE.format(sock="/run/pendulum/pendulum.sock"))
        shared.write_exec(work / "pendulum_observe", PENDULUM_OBSERVE_BRIDGE.format(sock="/run/pendulum/observe.sock"))
        prompt = COMMON_LADDER_GOAL + NAKED_LADDER_NOTES.replace("{harness}", a.harness).replace("{llm_example}", shared.llm_example(a.harness, a.model))
        if a.harness == "claude":
            mt = ["--max-turns", str(a.max_turns)] if a.max_turns > 0 else []
            inner = [
                "/bin/sh", "-c", 'claude "$@"; exec sleep 2147483647', "agent",
                "-p", "--model", a.model, *mt, "--dangerously-skip-permissions",
                "--output-format", "stream-json", "--verbose", prompt,
            ]
        else:
            inner = [
                "/bin/sh", "-c", 'agy "$@"; exec sleep 2147483647', "agent",
                "--model", a.model, "--dangerously-skip-permissions", "--disable-slash-commands",
                "--output-format", "stream-json", "-p", prompt,
            ]

    (out / "prompt.txt").write_text(prompt)
    print(f"[pendulum-ladder] {tag} (seed={a.seed}, {dur_s:.0f}s live) -> {out}", flush=True)

    summary_path = out / "world_summary.json"
    gif_dir = out / "gifs"
    init_solved = a.initial_max_solved if a.initial_max_solved > 0 else (a.start_level - 1 if resume_dir is not None else 0)
    world = subprocess.Popen(
        [
            VENV_PY, str(BENCH / "ladder_world.py"),
            "--seed", str(a.seed),
            "--duration-s", str(dur_s),
            "--start-level", str(a.start_level),
            "--initial-max-solved", str(init_solved),
            "--ep-steps", str(a.ep_steps),
            "--need-solves", str(a.need_solves),
            "--listen", str(sock_dir / "pendulum.sock"),
            "--observe-listen", str(sock_dir / "observe.sock"),
            "--ready-file", str(out / "world.ready"),
            "--summary-out", str(summary_path),
            "--gif-dir", str(gif_dir),
            "--render-label", f"embody + self ({a.model})" if a.arm == "embody" else f"naked ({a.model})",
        ],
        cwd=str(BENCH), stdout=subprocess.DEVNULL, stderr=open(out / "world.stderr", "w"),
    )
    while not (out / "world.ready").exists():
        if world.poll() is not None:
            raise RuntimeError("ladder_world exited before ready; see world.stderr")
        time.sleep(0.01)

    agent_cmd = bwrap_cmd(a.arm, a.harness, work, sock_dir, shim_dir, llm_dir, creds) + inner
    t0 = time.perf_counter()
    t0_epoch = time.time()
    agent_log = open(out / "agent.log", "w")
    agent_proc = subprocess.Popen(agent_cmd, stdout=agent_log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        world.wait(timeout=dur_s + 120)
    finally:
        _term_shims(agent_proc.pid)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(agent_proc.pid, sig)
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
                if n.startswith(("embody.", "world.")):
                    counts[n] = counts.get(n, 0) + 1
        embody_stats = {
            "mind_sessions": len(list((work / "agent" / "runs").glob("*.mind"))),
            "events": counts,
        }
    report = {
        "mode": "pendulum_ladder_live", "sandbox": "bwrap", "arm": a.arm, "harness": a.harness, "model": a.model,
        "seed": a.seed, "duration_s": dur_s, "llm_budget_usd": a.llm_budget_usd, "wall_s": wall,
        "max_level_solved": summ.get("max_level_solved", 0),
        "max_level_reached": summ.get("max_level_reached", a.start_level),
        "total_solves": summ.get("total_solves", 0),
        "level_solved_at_s": summ.get("level_solved_at_s", {}),
        "per_level": summ.get("per_level", {}),
        "fresh_cmd_pct": summ.get("fresh_cmd_pct"),
        "watchdog_trips": summ.get("watchdog_trips"),
        "first_connect_s": summ.get("first_connect_s"),
        "world_overruns": summ.get("world_overruns"),
        "usage": usage,
        "llm_refused": sum(1 for c in calls if c.get("refused")),
        "llm_calls": calls,
        "embody": embody_stats,
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        f"  [pendulum-ladder/{a.arm}] seed {a.seed}: max_solved={report['max_level_solved']} "
        f"max_reached={report['max_level_reached']} solves={report['total_solves']} "
        f"times={report['level_solved_at_s']} fresh={report['fresh_cmd_pct']}% "
        f"llm_calls={usage['calls']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", choices=["naked", "embody"], required=True)
    ap.add_argument("--harness", choices=["claude", "agy"], default="claude")
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--duration-min", type=float, default=60.0)
    ap.add_argument("--start-level", type=int, default=2)
    ap.add_argument("--ep-steps", type=int, default=5000)
    ap.add_argument("--need-solves", type=int, default=3)
    ap.add_argument("--max-turns", type=int, default=0)
    ap.add_argument("--wake-turns", type=int, default=0)
    ap.add_argument("--wake-every-s", type=float, default=300.0)
    ap.add_argument("--llm-budget-usd", type=float, default=30.0)
    ap.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--no-craft", action="store_true")
    ap.add_argument("--resume-from", default="", help="embody: clone home/ & work/ from an earlier ladder run dir to continue from its metis")
    ap.add_argument("--initial-max-solved", type=int, default=0)
    a = ap.parse_args()
    run_ladder(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
