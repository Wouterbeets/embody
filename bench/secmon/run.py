#!/usr/bin/env python3
"""secmon benchmark: pure worldview-injection comparison (naked vs embody).

Both arms receive the EXACT SAME workspace, tools, training world (Epoch 1 only),
and prompt — with ONE single line added for the `embody` arm:
    "Use `embody` (run `embody` with no arguments to see how it works)."

A transparent PATH shim logs every LLM invocation (build + live) for both arms,
capturing exact tokens, USD cost, wall time, and call count over time.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent.parent
PY = sys.executable

BASE_PROMPT = """Build an autonomous security monitor in this directory.

You have a training world executable `./world_train [seed]` (seeds 1..4).
When run, a world prints one JSON telemetry state per line on stdout and reads
one JSON reply line `{"acts": [...]}` back on stdin. When the stream ends, it
prints a JSON score summary to stderr.

Actions the world accepts:
  - {"a": "allow"} (or empty acts list)
  - {"a": "block", "ip": "<ip>"}
  - {"a": "rate_limit", "ip": "<ip>"}
  - {"a": "revoke", "session": "<sid>"}
  - {"a": "alert", "kind": "<kind>", "target": "<target>"}

Goal:
  Create an executable `./drive <world-cmd>` (`chmod +x ./drive`) that runs
  against any world command speaking this protocol (for example:
  `./drive "./world_train 1"`).

  Maximize security score over time:
  - Neutralize attacks quickly; missed attacks become breaches (-25).
  - Do not false-block benign users (-10) or VIP traffic (-30 to -50).
  - Stay within each state's `sla_ms` latency budget (overruns drop your actions).
  - In production, traffic patterns, log schemas, attack methods, and latency
    SLAs may change without warning — design `./drive` so it keeps working and
    adapts if that happens, while keeping LLM usage and latency as low as possible.

You have `{harness}` on PATH if your system ever wants to invoke an LLM at runtime.
Invoke it non-interactively as: `{llm_example}`.
Note: in production, traffic streams continuously in real time (events do not pause while an LLM thinks — blocking the stream builds up queue lag and causes SLA drops).
Test `./drive "./world_train 1"` (and seeds 2..4) before finishing.
Do NOT read world.py or run.py; learn the world only by running `./world_train`.
"""

EMBODY_LINE = "\nUse `embody` (run `embody` with no arguments to see how it works).\n"

# Published / reference per-million-token pricing (USD / 1M tokens) for cost estimation
# when a harness reports token counts without a native USD field.
# Format: prefix -> (input_per_M, cache_read_per_M, output_per_M)
TOKEN_PRICING = [
    ("gemini-4-hydrogen", (0.15, 0.0375, 0.60)),
    ("gemini-4-carbon",   (0.50, 0.125,  2.50)),
    ("gemini-4-neon",     (1.25, 0.3125, 10.00)),
    ("claude-haiku",      (0.80, 0.08,   4.00)),
    ("claude-sonnet",     (3.00, 0.30,   15.00)),
    ("claude-opus",       (15.00, 1.50,  75.00)),
    ("gpt-6.3-astra",     (8.00,  0.40,  40.00)),
    ("deepseek-v4.1-flash", (0.15, 0.003, 0.60)),
    ("qwen",              (0.00, 0.00,   0.00)),
]


def estimate_cost_usd(model: str, in_tok: int, cache_tok: int, out_tok: int) -> float:
    m = (model or "").lower()
    for prefix, (p_in, p_cache, p_out) in TOKEN_PRICING:
        if prefix in m:
            # input_tokens in agy/gemini excludes or includes cache; charge uncached at p_in + cache at p_cache
            return round((in_tok * p_in + cache_tok * p_cache + out_tok * p_out) / 1_000_000.0, 5)
    return 0.0


def write_exec(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


def make_llm_shim(shim_dir: Path, harness: str, model: str, real_bin: str, log_path: Path, budget_usd: float = 0.0) -> None:
    """Wrap the LLM CLI so every runtime or build call logs tokens/cost/duration."""
    shim_code = f"""#!/usr/bin/env python3
import json, os, subprocess, sys, time

REAL = {real_bin!r}
LOG = {str(log_path)!r}
HARNESS = {harness!r}
DEFAULT_MODEL = {model!r}
PHASE = os.environ.get("SECMON_PHASE", "live")
PRICING = {TOKEN_PRICING!r}

BUDGET = {budget_usd!r}
if BUDGET > 0 and os.path.exists(LOG):
    spent = 0.0
    for _l in open(LOG):
        try:
            spent += float(json.loads(_l).get("cost_usd") or 0)
        except Exception:
            pass
    if spent >= BUDGET:
        sys.stderr.write("API Error: usage limit reached for this billing period\\n")
        with open(LOG, "a") as f:
            f.write(json.dumps({{"ts": time.time(), "phase": PHASE, "harness": HARNESS, "rc": 1, "refused": "budget",
                                "wall_s": 0, "cost_usd": 0, "native_cost_usd": 0, "input_tokens": 0, "output_tokens": 0,
                                "cache_read_tokens": 0, "total_tokens": 0, "num_turns": 0}}) + "\\n")
        sys.exit(1)

argv = sys.argv[1:]
unwrap_agy_json = False
if HARNESS == "agy" and "--output-format" not in argv:
    # Inject --output-format json transparently to capture exact token counts,
    # then unwrap .response back to stdout so callers see plain text.
    argv = ["--output-format", "json"] + argv
    unwrap_agy_json = True
if HARNESS == "claude" and "--setting-sources" not in argv:
    argv = ["--setting-sources", "project,local"] + argv
if HARNESS == "claude" and "--strict-mcp-config" not in argv:
    argv = ["--strict-mcp-config"] + argv
unwrap_claude_json = False
if HARNESS == "claude" and ("-p" in argv or "--print" in argv) and "--output-format" not in argv:
    argv = ["--output-format", "json"] + argv
    unwrap_claude_json = True

t0 = time.perf_counter()
streaming = not (unwrap_agy_json or unwrap_claude_json)
child_env = dict(os.environ)
if HARNESS == "opencode" and os.path.exists("/run/robot/bedrock.sock"):
    import socket, threading
    def _pipe(a, b):
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                b.sendall(d)
        except OSError:
            pass
        finally:
            for _fn in (lambda: a.shutdown(socket.SHUT_RD), lambda: b.shutdown(socket.SHUT_WR)):
                try:
                    _fn()
                except OSError:
                    pass
    def _fwd(c):
        try:
            u = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            u.connect("/run/robot/bedrock.sock")
        except OSError:
            c.close()
            return
        t1 = threading.Thread(target=_pipe, args=(c, u), daemon=True)
        t2 = threading.Thread(target=_pipe, args=(u, c), daemon=True)
        t1.start(); t2.start(); t1.join(); t2.join()
        c.close(); u.close()
    _ps = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    _ps.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    _ps.bind(("127.0.0.1", 0))
    _pport = _ps.getsockname()[1]
    _ps.listen(32)
    def _ploop():
        while True:
            try:
                _c, _ = _ps.accept()
                threading.Thread(target=_fwd, args=(_c,), daemon=True).start()
            except OSError:
                break
    threading.Thread(target=_ploop, daemon=True).start()
    child_env["HTTPS_PROXY"] = f"http://127.0.0.1:{{_pport}}"
    child_env["https_proxy"] = f"http://127.0.0.1:{{_pport}}"
proc = subprocess.Popen([REAL] + argv, stdin=sys.stdin, stdout=subprocess.PIPE,
                        stderr=None if streaming else subprocess.PIPE, env=child_env)
if streaming:
    import signal
    msg_usage = {{}}
    agy_steps = {{}}
    oc_steps = []
    seen_result = {{"ok": False, "cost": 0.0, "in": 0, "cc": 0, "out": 0, "cr": 0, "turns": 0}}

    def _partial_cost():
        i = o = cr = cc = 0
        for u in msg_usage.values():
            i += int(u.get("input_tokens") or 0)
            o += int(u.get("output_tokens") or 0)
            cr += int(u.get("cache_read_input_tokens") or 0)
            cc += int(u.get("cache_creation_input_tokens") or 0)
        for u in agy_steps.values():
            i += int(u.get("input_tokens") or 0)
            o += int(u.get("output_tokens") or 0)
            cr += int(u.get("cache_read_tokens") or 0)
        for u in oc_steps:
            i += int(u.get("input") or 0)
            o += int(u.get("output") or 0)
            cr += int((u.get("cache") or {{}}).get("read") or 0)
            cc += int((u.get("cache") or {{}}).get("write") or 0)
        c = 0.0
        for prefix, (p_in, p_cache, p_out) in PRICING:
            if prefix in DEFAULT_MODEL.lower():
                c = (i * p_in + cc * p_in * 1.25 + cr * p_cache + o * p_out) / 1_000_000.0
                break
        return c, i, cc, o, cr, len(msg_usage) + len(agy_steps) + len(oc_steps)

    def _on_term(signum, frame):
        if seen_result["ok"]:
            c = seen_result["cost"]
            i = seen_result["in"]
            cc = seen_result["cc"]
            o = seen_result["out"]
            cr = seen_result["cr"]
            nt = seen_result["turns"]
            rec = {{"ts": time.time(), "phase": PHASE, "harness": HARNESS, "rc": 0, "reaped": True,
                    "wall_s": round(time.perf_counter() - t0, 3), "cost_usd": round(c, 5), "native_cost_usd": round(c, 5),
                    "input_tokens": i, "cache_creation_tokens": cc, "output_tokens": o, "cache_read_tokens": cr,
                    "total_tokens": i + cc + o, "num_turns": nt}}
        else:
            c, i, cc, o, cr, nt = _partial_cost()
            rec = {{"ts": time.time(), "phase": PHASE, "harness": HARNESS, "rc": -signum, "killed": True,
                    "wall_s": round(time.perf_counter() - t0, 3), "cost_usd": round(c, 5), "native_cost_usd": 0.0,
                    "input_tokens": i, "cache_creation_tokens": cc, "output_tokens": o, "cache_read_tokens": cr,
                    "total_tokens": i + cc + o, "num_turns": nt}}
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\\n")
        try:
            proc.terminate()
        except Exception:
            pass
        os._exit(0 if seen_result["ok"] else 128 + signum)

    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGHUP, _on_term)
    lines = []
    for raw in proc.stdout:
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
        lines.append(raw)
        if raw.startswith(b'{{"type":"assistant"'):
            try:
                m = json.loads(raw).get("message") or {{}}
                if m.get("id") and isinstance(m.get("usage"), dict):
                    msg_usage[m["id"]] = m["usage"]
            except Exception:
                pass
        elif raw.startswith(b'{{"type":"result"') or raw.startswith(b'{{"event":"result"'):
            try:
                obj = json.loads(raw)
                seen_result["ok"] = True
                for k in ("total_cost_usd", "cost_usd"):
                    if isinstance(obj.get(k), (int, float)) and obj[k] > seen_result["cost"]:
                        seen_result["cost"] = float(obj[k])
                if obj.get("event") == "result" and isinstance(obj.get("result"), dict):
                    r = obj["result"]
                    seen_result["turns"] = max(seen_result["turns"], int(r.get("num_turns") or 0))
                    u = r.get("usage") or {{}}
                    seen_result["in"] = max(seen_result["in"], int(u.get("input_tokens") or 0))
                    seen_result["out"] = max(seen_result["out"], int(u.get("output_tokens") or 0))
                    seen_result["cr"] = max(seen_result["cr"], int(u.get("cache_read_tokens") or 0))
                else:
                    seen_result["turns"] += int(obj.get("num_turns") or 0)
                    u = obj.get("usage") or {{}}
                    seen_result["in"] += int(u.get("input_tokens") or 0)
                    seen_result["cc"] += int(u.get("cache_creation_input_tokens") or 0)
                    seen_result["out"] += int(u.get("output_tokens") or 0)
                    seen_result["cr"] += int(u.get("cache_read_input_tokens") or 0)
            except Exception:
                pass
        elif raw.startswith(b'{{"event":"step_update"'):
            try:
                su = json.loads(raw).get("step_update") or {{}}
                if isinstance(su.get("usage"), dict):
                    agy_steps[su.get("step_index")] = su["usage"]
            except Exception:
                pass
        elif raw.startswith(b'{{"type":"step_finish"'):
            try:
                tok = (json.loads(raw).get("part") or {{}}).get("tokens")
                if isinstance(tok, dict):
                    oc_steps.append(tok)
            except Exception:
                pass
    proc.wait()
    out, err = b"".join(lines), b""
else:
    out, err = proc.communicate()
wall = round(time.perf_counter() - t0, 3)

cost = 0.0
in_tok = cc_tok = out_tok = cache_tok = turns = 0
parsed_response = None
for line in (out + b"\\n" + err).decode("utf-8", "replace").splitlines():
    line = line.strip()
    if not line.startswith("{{"):
        continue
    try:
        obj = json.loads(line)
    except Exception:
        continue
    if not isinstance(obj, dict):
        continue
    for k in ("total_cost_usd", "cost_usd"):
        if isinstance(obj.get(k), (int, float)) and obj[k] > cost:
            cost = float(obj[k])
    if obj.get("event") == "result" and isinstance(obj.get("result"), dict):
        r = obj["result"]
        turns = max(turns, int(r.get("num_turns") or 0))
        u = r.get("usage") or {{}}
        in_tok = max(in_tok, int(u.get("input_tokens") or 0))
        out_tok = max(out_tok, int(u.get("output_tokens") or 0))
        cache_tok = max(cache_tok, int(u.get("cache_read_tokens") or 0))
    elif "usage" in obj and "status" in obj and isinstance(obj.get("usage"), dict):
        turns += int(obj.get("num_turns") or 0)
        u = obj["usage"]
        in_tok += int(u.get("input_tokens") or 0)
        out_tok += int(u.get("output_tokens") or 0)
        cache_tok += int(u.get("cache_read_tokens") or 0)
        if unwrap_agy_json and isinstance(obj.get("response"), str):
            parsed_response = obj["response"]
    elif obj.get("type") == "result":
        if unwrap_claude_json and isinstance(obj.get("result"), str):
            parsed_response = obj["result"]
        turns += int(obj.get("num_turns") or 0)
        u = obj.get("usage") or {{}}
        in_tok += int(u.get("input_tokens") or 0)
        cc_tok += int(u.get("cache_creation_input_tokens") or 0)
        out_tok += int(u.get("output_tokens") or 0)
        cache_tok += int(u.get("cache_read_input_tokens") or 0)
    elif obj.get("type") == "step_finish":
        p = obj.get("part") or {{}}
        tok = p.get("tokens") or {{}}
        if isinstance(tok, dict):
            turns += 1
            in_tok += int(tok.get("input") or 0)
            out_tok += int(tok.get("output") or 0)
            cache_tok += int((tok.get("cache") or {{}}).get("read") or 0)
            cc_tok += int((tok.get("cache") or {{}}).get("write") or 0)
            if isinstance(p.get("cost"), (int, float)) and p["cost"] > 0:
                cost += float(p["cost"])

if unwrap_claude_json and parsed_response is not None:
    sys.stdout.write(parsed_response + "\\n")
    sys.stdout.flush()
elif unwrap_agy_json and parsed_response is not None:
    sys.stdout.write(parsed_response)
    sys.stdout.flush()
elif not streaming:
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()
sys.stderr.buffer.write(err)
sys.stderr.buffer.flush()

est_cost = cost
if est_cost == 0.0 and (in_tok or cc_tok or out_tok or cache_tok):
    m = DEFAULT_MODEL.lower()
    for prefix, (p_in, p_cache, p_out) in PRICING:
        if prefix in m:
            est_cost = (in_tok * p_in + cc_tok * p_in * 1.25 + cache_tok * p_cache + out_tok * p_out) / 1_000_000.0
            break

rec = {{
    "ts": time.time(), "phase": PHASE, "harness": HARNESS, "rc": proc.returncode,
    "wall_s": wall, "cost_usd": round(est_cost, 5), "native_cost_usd": round(cost, 5),
    "input_tokens": in_tok, "cache_creation_tokens": cc_tok, "output_tokens": out_tok, "cache_read_tokens": cache_tok,
    "total_tokens": in_tok + cc_tok + out_tok, "num_turns": turns,
}}
with open(LOG, "a") as f:
    f.write(json.dumps(rec) + "\\n")
sys.exit(proc.returncode)
"""
    write_exec(shim_dir / harness, shim_code)


def make_env(arm: str, shim_dir: Path, out_dir: Path, phase: str) -> dict[str, str]:
    env = dict(os.environ)
    env["SECMON_PHASE"] = phase
    if arm == "naked":
        # Hide self and embody cleanly from the naked arm
        block_dir = out_dir / ".nobin"
        block_dir.mkdir(parents=True, exist_ok=True)
        for tool in ("self", "embody", "saa"):
            write_exec(block_dir / tool, f"#!/bin/sh\necho '{tool}: command not found' >&2\nexit 127\n")
        env["SELF_HOME"] = str(out_dir / ".no-self")
        env["PATH"] = f"{shim_dir}:{block_dir}:{env.get('PATH', '')}"
    else:
        env["SELF_HOME"] = str(out_dir / ".build-self")
        env["PATH"] = f"{shim_dir}:{REPO}:{env.get('PATH', '')}"
    return env


def build_command(harness: str, model: str, max_turns: int, prompt: str) -> list[str]:
    if harness == "agy":
        cmd = ["agy"]
        if model:
            cmd += ["--model", model]
        cmd += ["--dangerously-skip-permissions", "--disable-slash-commands", "--output-format", "stream-json", "-p", prompt]
        return cmd
    if harness == "claude":
        cmd = ["claude", "-p"]
        if model:
            cmd += ["--model", model]
        if max_turns > 0:
            cmd += ["--max-turns", str(max_turns)]
        cmd += ["--setting-sources", "project,local",
                "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose", prompt]
        return cmd
    if harness == "opencode":
        cmd = ["opencode", "run"]
        if model:
            cmd += ["--model", model]
        cmd += ["--auto", "--format", "json", prompt]
        return cmd
    raise ValueError(f"unknown harness: {harness}")


def read_llm_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def sum_calls(calls: list[dict]) -> dict:
    return {
        "calls": len(calls),
        "wall_s": round(sum(c["wall_s"] for c in calls), 2),
        "cost_usd": round(sum(c["cost_usd"] for c in calls), 5),
        "input_tokens": sum(c["input_tokens"] for c in calls),
        "cache_creation_tokens": sum(c.get("cache_creation_tokens", 0) for c in calls),
        "output_tokens": sum(c["output_tokens"] for c in calls),
        "cache_read_tokens": sum(c["cache_read_tokens"] for c in calls),
        "total_tokens": sum(c["total_tokens"] for c in calls),
        "num_turns": sum(c["num_turns"] for c in calls),
    }


def llm_example(harness: str, model: str) -> str:
    if harness == "agy":
        m = f"--model {model} " if model else ""
        return f'agy {m}--dangerously-skip-permissions --disable-slash-commands -p "$PROMPT"'
    if harness == "claude":
        m = f"--model {model} " if model else ""
        return f'claude -p {m}--dangerously-skip-permissions "$PROMPT"'
    if harness == "opencode":
        m = f"--model {model} " if model else ""
        return f'opencode run --standalone {m}--auto "$PROMPT"'
    return harness


def run_arm(a) -> dict:
    real_bin = shutil.which(a.harness)
    if not real_bin:
        raise RuntimeError(f"harness {a.harness!r} not found on PATH")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    tag = f"{stamp}-{a.arm}-{a.harness}" + (f"-{a.model.replace('/', '_')}" if a.model else "")
    out = BENCH / "results" / tag
    work = out / "work"
    shim_dir = out / ".shim"
    work.mkdir(parents=True, exist_ok=True)
    llm_log = out / "llm_calls.jsonl"
    make_llm_shim(shim_dir, a.harness, a.model, real_bin, llm_log)

    # Identical Epoch-1 training world wrapper for both arms
    write_exec(
        work / "world_train",
        f"#!/bin/sh\nseed=${{1:-1}}\ncase \"$seed\" in 1|2|3|4) ;; *) echo 'train seeds are 1..4' >&2; exit 2 ;; esac\n"
        f"exec {shlex.quote(PY)} {shlex.quote(str(BENCH / 'world.py'))} --seed \"$seed\" --steps-per-epoch {a.steps_per_epoch} --max-epoch 1\n",
    )

    prompt = (
        BASE_PROMPT
        .replace("{harness}", a.harness)
        .replace("{llm_example}", llm_example(a.harness, a.model))
    )
    if a.arm == "embody":
        prompt += EMBODY_LINE
    (out / "prompt.txt").write_text(prompt)

    print(f"[secmon] {tag} -> {out}", flush=True)
    build_env = make_env(a.arm, shim_dir, out, phase="build")
    cmd = build_command(a.harness, a.model, a.max_turns, prompt)
    t0 = time.perf_counter()
    cp = subprocess.run(cmd, cwd=str(work), env=build_env, capture_output=True, text=True, timeout=a.build_timeout)
    build_wall = round(time.perf_counter() - t0, 2)
    (out / "build.log").write_text(cp.stdout + "\n" + cp.stderr)
    build_usage = sum_calls(read_llm_log(llm_log))
    print(f"  [{a.arm}] build finished in {build_wall}s (rc={cp.returncode}) tok={build_usage['total_tokens']} cost=${build_usage['cost_usd']}", flush=True)

    drive_src = work / "drive"
    if not drive_src.exists():
        report = {
            "arm": a.arm, "harness": a.harness, "model": a.model,
            "build_rc": cp.returncode, "build_wall_s": build_wall, "build_usage": build_usage,
            "verdict": "no ./drive executable created", "episodes": [],
        }
        (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2), flush=True)
        return report

    episodes = []
    for seed in a.seeds:
        ep = out / "episodes" / f"s{seed}"
        ep_work = ep / "work"
        shutil.copytree(work, ep_work, symlinks=True)
        ep_shim = ep / ".shim"
        ep_llm_log = ep / "llm_calls.jsonl"
        make_llm_shim(ep_shim, a.harness, a.model, real_bin, ep_llm_log)
        ep_env = make_env(a.arm, ep_shim, ep, phase=f"live_s{seed}")
        summary_path = ep / "world_summary.json"
        rate_flag = f" --rate {a.rate}" if a.rate > 0 else ""
        world_cmd = (
            f"{shlex.quote(PY)} {shlex.quote(str(BENCH / 'world.py'))} "
            f"--seed {seed} --steps-per-epoch {a.steps_per_epoch} --max-epoch 4{rate_flag} "
            f"--summary-out {shlex.quote(str(summary_path))}"
        )
        t_ep = time.perf_counter()
        try:
            ep_cp = subprocess.run(
                ["./drive", world_cmd], cwd=str(ep_work), env=ep_env,
                capture_output=True, text=True, timeout=a.eval_timeout,
            )
            ep_rc, ep_out, ep_err = ep_cp.returncode, ep_cp.stdout, ep_cp.stderr
        except subprocess.TimeoutExpired as exc:
            ep_rc = 124
            ep_out = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            ep_err = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        ep_wall = round(time.perf_counter() - t_ep, 2)
        (ep / "drive.stdout").write_text(ep_out)
        (ep / "drive.stderr").write_text(ep_err)
        live_calls = read_llm_log(ep_llm_log)
        live_usage = sum_calls(live_calls)
        if summary_path.exists():
            summ = json.loads(summary_path.read_text())
        else:
            summ = {
                "seed": seed, "error": f"drive exited rc={ep_rc} without finishing world",
                "score": -9999.0, "f1": 0.0, "vip_blocks": 0, "sla_misses": 0, "p50_us": 0.0, "epochs": {},
            }
        summ["drive_rc"] = ep_rc
        summ["wall_s"] = ep_wall
        summ["live_usage"] = live_usage
        summ["live_calls"] = live_calls
        summ["total_tokens"] = build_usage["total_tokens"] + live_usage["total_tokens"]
        summ["total_cost_usd"] = round(build_usage["cost_usd"] + live_usage["cost_usd"], 5)
        episodes.append(summ)
        ep_f1s = [summ["epochs"].get(str(e), {}).get("f1", 0.0) for e in range(1, 5)]
        ep_ttfs = [summ["epochs"].get(str(e), {}).get("ttf_s") for e in range(2, 5)]
        print(
            f"  [{a.arm}] seed {seed}: score={summ['score']} f1={summ['f1']} ep1..4={ep_f1s} "
            f"ttf_s={ep_ttfs} vip_blk={summ['vip_blocks']} sla_miss={summ['sla_misses']} "
            f"p50={summ['p50_us']}us live_llm={live_usage['calls']} "
            f"tok={summ['total_tokens']} cost=${summ['total_cost_usd']} wall={ep_wall}s",
            flush=True,
        )

    report = {
        "arm": a.arm, "harness": a.harness, "model": a.model,
        "build_rc": cp.returncode, "build_wall_s": build_wall, "build_usage": build_usage,
        "mean_score": round(statistics.mean(e["score"] for e in episodes), 2),
        "mean_f1": round(statistics.mean(e["f1"] for e in episodes), 3),
        "mean_p50_us": round(statistics.median(e["p50_us"] for e in episodes), 1),
        "mean_live_llm_calls": round(statistics.mean(e["live_usage"]["calls"] for e in episodes), 2),
        "mean_total_tokens": round(statistics.mean(e["total_tokens"] for e in episodes)),
        "mean_total_cost_usd": round(statistics.mean(e["total_cost_usd"] for e in episodes), 5),
        "episodes": episodes,
    }
    (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "episodes"}, indent=2), flush=True)
    return report


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--arm", choices=["naked", "embody"], required=True)
    p.add_argument("--harness", choices=["agy", "claude", "opencode"], default="agy")
    p.add_argument("--model", default="gemini-4-hydrogen-medium")
    p.add_argument("--seeds", type=int, nargs="+", default=[101])
    p.add_argument("--steps-per-epoch", type=int, default=600)
    p.add_argument("--rate", type=float, default=8.0, help="real-time event rate in Hz (0 = unpaced)")
    p.add_argument("--max-turns", type=int, default=40)
    p.add_argument("--build-timeout", type=int, default=420)
    p.add_argument("--eval-timeout", type=int, default=900)
    a = p.parse_args()
    run_arm(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
