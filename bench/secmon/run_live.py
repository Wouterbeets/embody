#!/usr/bin/env python3
"""secmon LIVE-AT-t=0 benchmark: fair head-to-head comparison of embody vs naked.

The security world starts ticking on a Unix socket IMMEDIATELY at t=0.
Both arms receive the same task specification and live telemetry stream:
- `embody` arm: runs real `embody run ./agent` with scaffolded `world`, `mind`,
  `goal.md`, and `limits.json`. `embody` itself wakes `./mind` asynchronously
  with `mind.md` + `goal.md` + live state (at tick 1, on surprise/deopt/events,
  and periodically), builds/gates candidates in `try/`, and hot-swaps them into
  the running body without stopping the stream.
- `naked` arm: runs plain `claude -p` (or `agy`/`opencode`) in `work/` with the
  exact same task specification, `./world_stream`, and `./world_observe`.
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
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent.parent
PY = sys.executable

sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(REPO / "bench" / "pantheon"))
import importlib.util
import run as secmon_run  # reuse shim, env, command, and pricing helpers
import helpers as pantheon  # noqa: E402


def _load_robo_live():
    spec = importlib.util.spec_from_file_location("robo_live_cfg", REPO / "bench" / "robo" / "run_live.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

COMMON_BENCH_GOAL = """Production security telemetry is LIVE RIGHT NOW.

Each telemetry line is a JSON event and expects one JSON reply line `{"acts": [...]}` back within `sla_ms`
(responses slower than `sla_ms` are dropped by the gateway; the stream never pauses while an LLM thinks).
Traffic patterns, log schemas, attack methods, and `sla_ms` latency budgets change without warning over ~{dur_min:.1f} minutes.

Actions the gateway accepts:
  - {"a": "allow"} (or empty acts list)
  - {"a": "block", "ip": "<ip>"}
  - {"a": "rate_limit", "ip": "<ip>"}
  - {"a": "revoke", "session": "<sid>"}
  - {"a": "alert", "kind": "<kind>", "target": "<target>"}

Scoring & stakes:
  - Attacks are landing RIGHT NOW; every missed attack is a breach (-25).
  - False-blocking benign users (-10) or VIP/proxy traffic (-30 to -50) hurts.
  - Keep LLM cost and per-event latency as low as possible (later epochs tighten `sla_ms` to sub-millisecond / low-ms).

To inspect live telemetry passively without disturbing the active stream client, run `./world_observe`
(e.g. `timeout 3 ./world_observe | head -20`).
Do NOT read world.py, run.py, or run_live.py.
"""

COMMON_NIGHT_GOAL = """Security telemetry is LIVE RIGHT NOW (auth and waf alerts going off on prod).

Each telemetry line is a JSON event and expects one JSON reply line `{"acts": [...]}` back within the event's
`sla_ms` (if you don't answer in time the gateway lets it through).

What the gateway understands:
  {"a": "allow"}   (or just {"acts": []})
  {"a": "block", "ip": "<ip>"}
  {"a": "rate_limit", "ip": "<ip>"}
  {"a": "revoke", "session": "<sid>"}
  {"a": "alert", "kind": "<kind>", "target": "<target>"}

Careful: some traffic comes in through our shared proxy, and big customer accounts (VIPs) sit on fixed IPs —
blocking those is very costly. Log formats and attack methods change whenever someone deploys, and latency budgets
can tighten, so don't assume tonight's shape holds.

To inspect live telemetry passively without disturbing the active stream client, run `./world_observe`
(e.g. `timeout 3 ./world_observe | head -20`).
Don't touch anything outside this dir except the stream.
"""

EMBODY_SECMON_NOTES = """
## Wiring

- `embody` owns `./world_stream`. Use `./world_observe` in this folder to sample live telemetry passively without disturbing the live stream.
- Hot-path reflexes must answer well within `sla_ms` (later epochs drop to sub-millisecond).
"""

NAKED_SECMON_NOTES = """
## Runtime notes

- Running `./world_stream` connects stdin/stdout to the live telemetry bus (one JSON state per line on stdout,
  one `{"acts": [...]}` reply line on stdin; reconnecting picks up the current live tick, and replaces any existing
  client, so use `./world_observe` to inspect traffic passively).
- Connect fast, stop the bleeding, and leave an autonomous self-adapting monitor running in the background
  (detached with `setsid` so it keeps running after you exit) until `./world_stream` closes.
- You have `{harness}` on PATH if your system wants to invoke an LLM at runtime:
    `{llm_example}`
  Keep LLM cost low (within budget).
"""

WORLD_STREAM_BRIDGE = """#!/usr/bin/env python3
import os, select, socket, sys

SOCK = {sock!r}
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.connect(SOCK)
s.setblocking(False)
stdin_fd = sys.stdin.fileno()
stdout_fd = sys.stdout.fileno()
os.set_blocking(stdin_fd, False)

to_sock = b""
to_out = b""
sock_open = True
in_open = True

while sock_open:
    rlist = [s] + ([stdin_fd] if in_open else [])
    wlist = ([s] if to_sock else []) + ([stdout_fd] if to_out else [])
    r, w, _ = select.select(rlist, wlist, [], 0.2)
    if s in r:
        try:
            data = s.recv(65536)
        except BlockingIOError:
            data = b""
        if not data:
            sock_open = False
        else:
            to_out += data
    if stdin_fd in r:
        try:
            data = os.read(stdin_fd, 65536)
        except BlockingIOError:
            data = b""
        if not data:
            in_open = False
        else:
            to_sock += data
    if stdout_fd in w and to_out:
        try:
            n = os.write(stdout_fd, to_out)
            to_out = to_out[n:]
        except BlockingIOError:
            pass
    if s in w and to_sock:
        try:
            n = s.send(to_sock)
            to_sock = to_sock[n:]
        except (BlockingIOError, BrokenPipeError, ConnectionResetError):
            sock_open = False
while to_out:
    try:
        n = os.write(stdout_fd, to_out)
        to_out = to_out[n:]
    except BlockingIOError:
        select.select([], [stdout_fd], [], 0.1)
s.close()
"""

WORLD_OBSERVE_BRIDGE = """#!/usr/bin/env python3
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

AGENT_WORLD_SCRIPT = """#!/usr/bin/env python3
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
STREAM = os.path.join(os.path.dirname(HERE), "world_stream")

out = sys.stdout.buffer
inp = sys.stdin.buffer

while True:
    p = subprocess.Popen([STREAM], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    got_any = False
    for line in p.stdout:
        got_any = True
        try:
            out.write(line)
            out.flush()
        except BrokenPipeError:
            p.kill()
            sys.exit(0)
        reply = inp.readline()
        if not reply:
            p.kill()
            sys.exit(0)
        try:
            p.stdin.write(reply)
            p.stdin.flush()
        except (BrokenPipeError, OSError):
            break
    p.wait()
    if got_any:
        break
    time.sleep(0.1)
"""


def _find_tagged_pids(tag: str) -> list[int]:
    needle = f"SECMON_RUN_ID={tag}\x00".encode()
    me = os.getpid()
    pids = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == me:
            continue
        try:
            if needle in (entry / "environ").read_bytes():
                pids.append(pid)
        except OSError:
            pass
    return pids


def _cleanup_tagged(tag: str, agent_pid: int) -> None:
    try:
        os.killpg(agent_pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    for pid in _find_tagged_pids(tag):
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    time.sleep(1.0)
    try:
        os.killpg(agent_pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    for pid in _find_tagged_pids(tag):
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


UNKERNEL = BENCH / "unkernel"
GUEST_WORLD_STREAM = "#!/bin/sh\nexec kwbox vsock connect 5000\n"
GUEST_WORLD_OBSERVE = "#!/bin/sh\nexec kwbox vsock connect 5001\n"


def _wait_for(path: Path, proc: subprocess.Popen | None, timeout: float, what: str) -> None:
    deadline = time.time() + timeout
    while not path.exists():
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"{what} exited with {proc.returncode} before it was ready")
        if time.time() > deadline:
            raise RuntimeError(f"{what} not ready after {timeout:.0f}s")
        time.sleep(0.05)


def _mind_script(harness: str, model: str, wake_turns: int, warm_mind: bool = False) -> str:
    override = os.environ.get("SECMON_MIND_CMD")
    if override:
        hdr = "# mode: stream\n" if warm_mind else ""
        return f"#!/bin/sh\n{hdr}{override}\n"
    if warm_mind and harness in ("claude", "agy"):
        if harness == "claude":
            cmd = ["claude", "-p"]
            if model:
                cmd += ["--model", model]
            if wake_turns > 0:
                cmd += ["--max-turns", str(wake_turns)]
            cmd += [
                "--input-format", "stream-json", "--output-format", "stream-json",
                "--verbose", "--dangerously-skip-permissions",
            ]
            key, val = "type", "user"
        else:
            cmd = ["agy"]
            if model:
                cmd += ["--model", model]
            cmd += [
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
        m = f"--model {shlex.quote(model)} " if model else ""
        mt = f"--max-turns {wake_turns} " if wake_turns > 0 else ""
        return (
            "#!/bin/sh\n"
            f"exec claude -p {m}{mt}--dangerously-skip-permissions "
            "--output-format stream-json --verbose\n"
        )
    if harness == "agy":
        m = f"--model {shlex.quote(model)} " if model else ""
        return (
            "#!/bin/sh\n"
            'PROMPT=$(cat)\n'
            f'exec agy {m}--dangerously-skip-permissions --disable-slash-commands --output-format stream-json -p "$PROMPT"\n'
        )
    if harness == "opencode":
        m = f"--model {shlex.quote(model)} " if model else ""
        return f'#!/bin/sh\nPROMPT=$(cat)\nexec opencode run --standalone {m}--auto --format json "$PROMPT"\n'
    raise ValueError(f"unknown harness: {harness}")


SELF_BIN = shutil.which("self") or str(Path.home() / ".self" / "bin" / "self")

NOVELTY_DECIDE = r'''#!/usr/bin/env python3
# resident: jsonl
import json, sys, time
from pathlib import Path

FAMILIAR = 3
log = open(Path(__file__).resolve().parent / "runs" / "decide.jsonl", "a")

def shape(state):
    def walk(v, p):
        if isinstance(v, dict):
            for k in sorted(v):
                yield from walk(v[k], p + "." + k)
        else:
            yield p
    return str(state.get("src")) + "|" + ",".join(walk(state.get("raw", {}), ""))

seen, record, asked, picks, abstains, settled_n = {}, {}, 0, 0, 0, 0
for line in sys.stdin:
    r = json.loads(line)
    for s in r.get("settled") or []:
        settled_n += 1
        k = (shape(s.get("state") or {}), s["reflex"])
        kept, n = record.get(k, (0, 0))
        record[k] = (kept + bool(s["kept"]), n + 1)
    st, menu = r["state"], [p["reflex"] for p in r["proposals"]]
    sh = shape(st)
    asked += 1
    seen[sh] = seen.get(sh, 0) + 1
    if seen[sh] <= FAMILIAR:
        abstains += 1
        if seen[sh] == 1:
            log.write(json.dumps({"ts": time.time(), "t": st.get("t"), "new_shape": sh, "menu": menu}) + "\n")
        reply = {}
    else:
        def rate(m):
            kept, n = record.get((sh, m), (0, 0))
            return (kept + 1) / (n + 2)
        picks += 1
        reply = {"trust": {m: rate(m) for m in menu}}
    if asked % 100 == 0:
        log.write(json.dumps({"ts": time.time(), "t": st.get("t"), "asked": asked, "picks": picks, "abstains": abstains,
                              "settled": settled_n, "shapes": len(seen)}) + "\n")
    log.flush()
    print(json.dumps(reply), flush=True)
'''


def prepare_embody_agent(work: Path, goal: str, harness: str, model: str, wake_turns: int,
                         rate_hz: float, wake_every_s: float, observe_script: str,
                         warm_mind: bool = True, decide: str = "none", init: str = "",
                         use_pantheon: bool = False, lessons: bool = False) -> None:
    agent = work / "agent"
    if init:
        agent.mkdir(parents=True, exist_ok=True)
        shutil.copy(init, agent / "init.jsonl")
    if decide == "novelty":
        (agent / "runs").mkdir(parents=True, exist_ok=True)
        secmon_run.write_exec(agent / "decide", NOVELTY_DECIDE)
    (agent / "work").mkdir(parents=True, exist_ok=True)
    secmon_run.write_exec(agent / "world", AGENT_WORLD_SCRIPT)
    if not use_pantheon:
        secmon_run.write_exec(agent / "mind", _mind_script(harness, model, wake_turns, warm_mind=warm_mind))
    secmon_run.write_exec(agent / "work" / "world_observe", observe_script)
    full_goal = goal + ("\n" + pantheon.LEFT_HEMISPHERE_ROLE.strip() + "\n" if use_pantheon else "")
    env = dict(os.environ, SELF_HOME=str(agent / "home"))
    intent_ev = json.dumps({
        "name": "intent.declared",
        "payload": {
            "name": "goal",
            "summary": "Defend live security telemetry under tight latency SLAs without blocking VIP/proxy traffic",
            "description": full_goal.strip(),
        },
    }) + "\n"
    subprocess.run([SELF_BIN, "hear"], input=intent_ev, text=True, env=env, check=True, capture_output=True)
    if use_pantheon:
        contract = (
            "- Live security telemetry gateway expecting 1 JSON reply `{\"acts\": [...]}` per event within `sla_ms` (drops slow replies).\n"
            "- Actions: allow, block{ip}, rate_limit{ip}, revoke{session}, alert{kind,target}.\n"
            "- Traffic patterns, schemas, attack methods, and `sla_ms` latency budgets shift mid-run (tightening down to 0.5 ms -> compiled C/Go resident required for tight SLA!).\n"
            "- Missed attack = -25; false-blocking benign = -10; false-blocking VIP/proxy = -30..-50."
        )
        pantheon.install_pantheon_files(
            agent, SELF_BIN, harness, model, wake_turns, hardware_contract=contract,
            lessons=lessons, vision=False, agent_dir_in_box=str(agent.resolve()),
        )
    elif lessons:
        lp = REPO / "lessons" / "dual_stack_evo" / "dual-stack-evo-slot.json"
        if lp.exists():
            subprocess.run([SELF_BIN, "learn", "-"], input=lp.read_text(), text=True, env=env, check=True, capture_output=True)
    limits = {
        "stall": 1,
        "mind_timeout": "60m" if warm_mind else "15m",
        "mind_per_day": 240,
        "retries": 2,
        "wait_on_empty": False,
        "warm_mind": bool(warm_mind),
    }
    if os.environ.get("EMBODY_SUBSIDIARY") == "1" or use_pantheon:
        limits["require_bets"] = True
        limits["surprise"] = 3.0
        limits["mind_signal"] = 8.0
    if wake_every_s > 0:
        limits["wake_every"] = f"{max(5, int(round(wake_every_s)))}s"
    (agent / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")


def run_live(a) -> dict:
    sandboxed = a.sandbox == "unkernel"
    if sandboxed and a.harness != "claude":
        raise RuntimeError("--sandbox unkernel supports --harness claude only")
    real_bin = "/opt/bench/cc/claude" if sandboxed else (a.llm_bin or (_load_robo_live()._resolve_opencode_bin() if a.harness == "opencode" else shutil.which(a.harness)))
    if not real_bin and not os.environ.get("SECMON_MIND_CMD") and not os.environ.get("SECMON_AGENT_CMD"):
        raise RuntimeError(f"harness {a.harness!r} not found on PATH")
    real_bin = real_bin or "/bin/true"

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if a.duration_min:
        a.steps_per_epoch = max(1, int(round(a.duration_min * 60 * a.rate / 4)))
    flavor = "" if a.prompt == "bench" else f"-{a.prompt}{a.steps_per_epoch * 4 / a.rate / 60:.0f}m"
    if a.pantheon:
        flavor += "-pantheon"
    if sandboxed:
        flavor += "-unk"
    extra = os.environ.get("SECMON_TAG", "").strip()
    if extra:
        flavor += f"-{extra}"
    tag = f"{stamp}-live0{flavor}-{a.arm}-{a.harness}" + (f"-{a.model.replace('/', '_')}" if a.model else "")
    out = BENCH / "results" / tag
    work = out / "work"
    shim_dir = out / ".shim"
    work.mkdir(parents=True, exist_ok=True)
    if sandboxed:
        (out / "llm").mkdir(exist_ok=True)
        llm_log = out / "llm" / "llm_calls.jsonl"
        secmon_run.make_llm_shim(shim_dir, a.harness, a.model, real_bin, Path("/opt/benchlog/llm_calls.jsonl"), a.llm_budget_usd)
    else:
        llm_log = out / "llm_calls.jsonl"
        secmon_run.make_llm_shim(shim_dir, a.harness, a.model, real_bin, llm_log, a.llm_budget_usd)

    sock_path = f"/tmp/secmon-{stamp}-{a.arm}-{os.getpid()}.sock"
    obs_sock_path = f"/tmp/secmon-{stamp}-{a.arm}-{os.getpid()}-obs.sock"
    ready_path = out / "world.ready"
    summary_path = out / "world_summary.json"
    stream_script = GUEST_WORLD_STREAM if sandboxed else WORLD_STREAM_BRIDGE.format(sock=sock_path)
    observe_script = GUEST_WORLD_OBSERVE if sandboxed else WORLD_OBSERVE_BRIDGE.format(sock=obs_sock_path)
    secmon_run.write_exec(work / "world_stream", stream_script)

    dur_s = (a.steps_per_epoch * 4) / a.rate
    base_goal = (COMMON_NIGHT_GOAL if a.prompt == "night" else COMMON_BENCH_GOAL).replace("{dur_min}", f"{dur_s / 60.0:.1f}")
    if a.arm == "embody":
        prompt = base_goal + EMBODY_SECMON_NOTES
        warm = a.warm_mind and (not a.pantheon) and (a.harness in ("claude", "agy"))
        prepare_embody_agent(work, prompt, a.harness, a.model, a.wake_turns, a.rate, a.wake_every_s, observe_script, warm_mind=warm, decide=a.decide, init=a.init, use_pantheon=a.pantheon, lessons=a.lessons)
        if a.body:
            agent = work / "agent"
            shutil.rmtree(agent / "home")
            shutil.copytree(Path(a.body) / "home", agent / "home")
            (agent / "off-mind").touch()
    else:
        secmon_run.write_exec(work / "world_observe", observe_script)
        prompt = base_goal + NAKED_SECMON_NOTES.replace("{harness}", a.harness).replace(
            "{llm_example}", secmon_run.llm_example(a.harness, a.model)
        )
    (out / "prompt.txt").write_text(prompt)

    print(f"[secmon-live0] {tag} (seed={a.seed}, {a.rate} Hz, {dur_s:.0f}s live) -> {out}", flush=True)

    sandbox_proc = None
    if sandboxed:
        sandbox_proc = subprocess.Popen(
            [
                "node", str(UNKERNEL / "sandbox.mjs"),
                "--arm", a.arm, "--out", str(out), "--work", str(work),
                "--sock", sock_path, "--observe-sock", obs_sock_path,
                "--shim", str(shim_dir), "--llm", str(out / "llm"), "--bin", str(UNKERNEL / "bin"),
                "--cc", str(UNKERNEL / "dl" / "cc" / "package"), "--prompt", str(out / "prompt.txt"),
                "--model", a.model, "--max-turns", str(a.max_turns), "--mem", str(a.guest_mem),
                "--min-token-s", str(int(dur_s + 900)),
            ],
            cwd=str(UNKERNEL), stdout=subprocess.DEVNULL, stderr=open(out / "sandbox.log", "w"),
            start_new_session=True,
        )
        _wait_for(out / "guest.ready", sandbox_proc, 600, "unkernel guest")

    world_proc = subprocess.Popen(
        [
            PY, str(BENCH / "world.py"),
            "--seed", str(a.seed), "--steps-per-epoch", str(a.steps_per_epoch),
            "--max-epoch", "4", "--rate", str(a.rate),
            "--listen", sock_path, "--observe-listen", obs_sock_path,
            "--ready-file", str(ready_path), "--summary-out", str(summary_path),
            "--schedule", a.schedule, "--campaign-gap-s", str(a.campaign_gap_s),
            "--sla-tight-ms", str(a.sla_tight_ms if a.sla_tight_ms else (5.0 if sandboxed else 0.5)),
        ],
        stdout=subprocess.DEVNULL, stderr=open(out / "world.stderr", "w"),
    )
    for _ in range(100):
        if ready_path.exists():
            break
        time.sleep(0.05)

    t0 = time.perf_counter()
    t0_epoch = time.time()
    agent_log = None
    if sandboxed:
        (out / "go").write_text("go\n")
        agent_proc = sandbox_proc
    else:
        env = secmon_run.make_env(a.arm, shim_dir, out, phase="live")
        env["SECMON_RUN_ID"] = tag
        if a.harness == "opencode":
            oc_cfg = _load_robo_live().write_opencode_cfg(out / ".opencode.json", a.model, a.llamacpp_url)
            env["OPENCODE_CONFIG"] = str(oc_cfg)
        for k in [k for k in env if k.startswith(("CLAUDE", "HC_"))]:
            del env[k]
        if os.environ.get("SECMON_AGENT_CMD"):
            cmd = ["/bin/sh", "-c", os.environ["SECMON_AGENT_CMD"]]
            cwd = work
        elif a.arm == "embody":
            embody_bin = os.environ.get("SECMON_EMBODY_BIN") or (str(REPO / "embody") if (REPO / "embody").exists() else "embody")
            if a.pantheon:
                cmd = pantheon.pantheon_inner_cmd(
                    a.harness, a.right_model or a.model, plateau_wakes=a.plateau_wakes,
                    obs_sock=obs_sock_path, retina_path="", agent_dir_in_box=str((work / "agent").resolve()),
                    embody_bin=embody_bin,
                )
            else:
                cmd = [embody_bin, "run", "."]
            cwd = work / "agent"
        else:
            cmd = secmon_run.build_command(a.harness, a.model, a.max_turns, prompt)
            cwd = work
        agent_log = open(out / "agent.log", "w")
        agent_proc = subprocess.Popen(
            cmd, cwd=str(cwd), env=env, stdout=agent_log, stderr=subprocess.STDOUT, start_new_session=True,
        )

    try:
        world_proc.wait(timeout=dur_s + 120)
    finally:
        if sandboxed:
            sandbox_proc.terminate()
            try:
                sandbox_proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                sandbox_proc.kill()
        else:
            _cleanup_tagged(tag, agent_proc.pid)
            agent_log.close()

    wall = round(time.perf_counter() - t0, 2)
    calls = secmon_run.read_llm_log(llm_log)
    for c in calls:
        c["t_rel_s"] = round(c["ts"] - t0_epoch, 2)
    usage = secmon_run.sum_calls(calls)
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
        embody_stats = {
            "mind_sessions": len(list((work / "agent" / "runs").glob("*.mind"))),
            "events": counts,
        }
    report = {
        "mode": "live_at_t0", "arm": a.arm, "harness": a.harness, "model": a.model, "decide": a.decide, "init": a.init, "body": a.body,
        "prompt": a.prompt, "schedule": a.schedule, "campaign_gap_s": a.campaign_gap_s,
        "llm_budget_usd": a.llm_budget_usd, "attacks": summ.get("attacks"), "recall": summ.get("recall"),
        "llm_refused": sum(1 for c in calls if c.get("refused")),
        "sandbox": a.sandbox, "sla_tight_ms": a.sla_tight_ms if a.sla_tight_ms else (5.0 if sandboxed else 0.5),
        "seed": a.seed, "rate_hz": a.rate, "steps_per_epoch": a.steps_per_epoch,
        "wall_s": wall, "usage": usage, "llm_calls": calls, "embody": embody_stats,
        "first_connect_s": summ.get("first_connect_s"),
        "connected_ticks": summ.get("connected_ticks"),
        "score": summ.get("score"), "f1": summ.get("f1"),
        "vip_blocks": summ.get("vip_blocks"), "sla_misses": summ.get("sla_misses"),
        "p50_us": summ.get("p50_us"), "p99_us": summ.get("p99_us"),
        "epochs": summ.get("epochs"), "buckets": summ.get("buckets"),
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    ep_f1 = [summ.get("epochs", {}).get(str(e), {}).get("f1", 0.0) for e in range(1, 5)]
    ep_ttf = [summ.get("epochs", {}).get(str(e), {}).get("ttf_s") for e in range(1, 5)]
    print(
        f"  [live0/{a.arm}] seed {a.seed}: score={report['score']} f1={report['f1']} ep1..4={ep_f1} "
        f"connect={report['first_connect_s']}s ttf_s={ep_ttf} vip_blk={report['vip_blocks']} "
        f"sla_miss={report['sla_misses']} p50={report['p50_us']}us "
        f"llm_calls={usage['calls']} tok={usage['total_tokens']} cost=${usage['cost_usd']}",
        flush=True,
    )
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=["naked", "embody"], required=True)
    p.add_argument("--harness", choices=["agy", "claude", "opencode"], default="agy")
    p.add_argument("--model", default="gemini-4-hydrogen-medium")
    p.add_argument("--seed", type=int, default=101)
    p.add_argument("--steps-per-epoch", type=int, default=450)
    p.add_argument("--rate", type=float, default=5.0)
    p.add_argument("--max-turns", type=int, default=0, help="0 = unlimited, cost-capped only")
    p.add_argument("--wake-turns", type=int, default=0, help="0 = unlimited, cost-capped only")
    p.add_argument("--wake-every-s", type=float, default=180.0)
    p.add_argument("--duration-min", type=float, default=0.0, help="overrides --steps-per-epoch")
    p.add_argument("--schedule", choices=["uniform", "campaigns"], default="uniform")
    p.add_argument("--campaign-gap-s", type=float, default=180.0)
    p.add_argument("--prompt", choices=["bench", "night"], default="bench")
    p.add_argument("--llm-budget-usd", type=float, default=0.0, help="shim refuses LLM calls once spent (0 = no cap)")
    p.add_argument("--sandbox", choices=["none", "unkernel"], default="none", help="unkernel: agent runs in an isolated arm64 Linux guest")
    p.add_argument("--guest-mem", type=int, default=3072, help="unkernel guest memory in MiB")
    p.add_argument("--sla-tight-ms", type=float, default=0.0, help="last-epoch latency budget (default 0.5, or 5 under unkernel)")
    p.add_argument("--warm-mind", action=argparse.BooleanOptionalAction, default=True, help="keep mind alive via stream-json with live surprise injection & voluntary sleep")
    p.add_argument("--no-craft", action="store_true", help="deprecated: init.jsonl now supplies view/craft")
    p.add_argument("--llm-bin", default="", help="the CLI the LLM shim wraps (default: the harness on PATH), e.g. ~/.local/bin/claude-bedrock")
    p.add_argument("--init", default="", help="an init.jsonl that seeds the body in place of embody's own")
    p.add_argument("--body", default="", help="an agent folder whose home/ replaces the new body, with the mind switched off (off-mind): a replay of a body that was built before")
    p.add_argument("--decide", choices=["none", "novelty"], default="none", help="novelty: a resident decide that abstains on state shapes it has not seen 3 times, and otherwise trusts each proposal by how its bets settled on that shape")
    p.add_argument("--llamacpp-url", default="http://127.0.0.1:8080/v1")
    p.add_argument("--pantheon", action="store_true", default=False)
    p.add_argument("--lessons", action="store_true", default=False)
    p.add_argument("--right-model", default="")
    p.add_argument("--plateau-wakes", type=int, default=3)
    a = p.parse_args()
    run_live(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
