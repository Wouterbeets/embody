#!/usr/bin/env python3
"""Fresh-body 60-kitchen orchestrator with 4 parallel Opus 5.6 slots,
isolated sim_run / dojo_run / dynamic gcp_run brokers, and atomic git-backed ./install.

No wall-time or USD run caps (graceful rate-limit backoff + host RAM/disk guards + €100 GCP cap).
"""
from __future__ import annotations

import glob
import gzip
import hashlib
import json
import os
import py_compile
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

D = Path(__file__).resolve().parent
os.chdir(D)

MODEL = "claude-opus-5-6"
CLI = Path.home() / ".local/opt/claude-code-2.1.354/node_modules/@anthropic-ai/claude-code-linux-x64/claude"
TASKS = (
    "OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine",
    "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet", "PickPlaceCounterToSink",
)
BODY_EXTS = {".py", ".bin", ".so", ".c", ".h", ".json", ".txt", ".dat", ".pkl"}
SCRATCH_PREFIXES = ("test_", "train_", "eval_", "bench_", "tmp_", "scratch_", "drill_", "sweep_", "debug_")
DROP_EVENT_NAMES = {"embody.result", "embody.summary", "embody.wake", "embody.checkpoint", "rung.transition", "embody.step"}

ROLES_BOOTSTRAP = (
    ("architect", "Build robot_core.py (43-DOF spec, FK/Jacobians, CoM, Frame, DerivedState, safe_damp, motor_curve), clean BetLoop adapter wrapping immutable embody.py, motor.py skeleton with typed NavBus & WakePrim, integrate teammates' branches, run end-to-end K1 sim_run verification, and call `install`."),
    ("loco-gpu", "Use `dojo_run` (RTX 4090) and `gcp_run` to build/train a clean mirror-symmetric 50 Hz getup + omnidirectional velocity/recovery policy (compiled C kernel) + `whole_body.py` + revision-keyed `nav.py` (no height dead zones, no K2 yaw/handoff deadlock). Verify CPU transfer in `sim_run`."),
    ("vision-obs", "Build `vision.py` (250 Hz interpolated pose ring, anisotropic 3D triangulation with doubt(), torso-invariant self-occlusion, robust FrontRange, and lightweight C visual detector trained via `dojo_run`/`sim_run` or clean visual grounding) + `obstacles.py` (2D occupancy grid with footstep carving + filtered ArmContactDetector)."),
    ("manip-tasks", "Build `manip.py` (fixture-frame SE(3) DLS waist+arm IK with per-axis weights, quaternion-log SO(3), elbow/shoulder guardrails, tactile feel, HOLD_BACK=-0.03, compliant Hand Impedance Controller) + `tasks.py` (explicit SEARCH->TRIANGULATE->ACT->JUDGE FSM + pick-and-place sweep) + compact parameterized `skills.json` (>=2 strategies per task)."),
)

ROLES_CIRCUIT = (
    ("architect", "Lead diagnostician & integrator: inspect live `/live/status.json`, `snap.jpg`, `/state/events.jsonl`, identify root causes of stalls/falls/misses, coordinate the other 3 slots on `board`, verify fixes on K1 + current kitchen in `sim_run`, and run `install`."),
    ("loco-gpu", "Locomotion, recovery & navigation specialist: fix falls, getup failures, snag traps, yaw/alignment deadlocks, or speed bottlenecks using `dojo_run` (4090) + `sim_run` + `gcp_run`."),
    ("vision-obs", "Vision, grounding & obstacles specialist: fix missed fixture detections, depth/parallax errors, overhead views (`OpenCabinet`/`OpenMicrowave`), worktop range bias, or obstacle routing."),
    ("manip-tasks", "Manipulation, IK & skills specialist: fix failed handle hooks/presses/sweeps, jams, hold losses, or missing alternate strategies; test across multiple layouts with `gcp_run` / `sim_run`."),
)

STOP = False
PROMOTE_LOCK = threading.Lock()
SLOTS_STATE: dict[int, dict] = {
    i: {"slot": i, "role": "", "status": "idle", "tag": "", "started": 0.0, "visits": 0, "last_rc": None}
    for i in range(4)
}
SLOTS_LOCK = threading.Lock()


def halt(*_):
    global STOP
    STOP = True


def say(msg: str) -> None:
    print(f"{time.strftime('%F %T')} [fresh60] {msg}", flush=True)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def append_jsonl(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(obj, allow_nan=False, separators=(",", ":")) + "\n")
        fh.flush()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def board_post(role: str, text: str) -> None:
    append_jsonl(D / "board/messages.jsonl", {"ts": round(time.time(), 1), "slot": "driver", "role": role, "text": text})


def _git(cwd: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


def _is_body_file(p: Path) -> bool:
    if not p.is_file() or p.is_symlink():
        return False
    name = p.name
    if name.startswith(".") or p.suffix not in BODY_EXTS:
        return False
    if any(name.startswith(pref) for pref in SCRATCH_PREFIXES):
        return False
    return True


def _promote_slot(slot: int, message: str) -> dict:
    """Validate slot body, merge cleanly into main, sync to D/work/, and hot-install via control.py."""
    if not (0 <= slot < 4):
        return {"stdout": "", "stderr": f"[install] invalid slot {slot}\n", "rc": 2}
    sdir = D / "slots" / f"slot-{slot}"
    baseline_embody_sha = sha256(D / "kit/baseline/embody.py")

    with PROMOTE_LOCK:
        # 1. Verify immutable embody.py
        emp = sdir / "embody.py"
        if not emp.is_file() or sha256(emp) != baseline_embody_sha:
            return {"stdout": "", "stderr": "[install] REJECTED: embody.py was modified or missing (must match immutable baseline).\n", "rc": 1}

        # 2. Syntax-check all top-level body .py files
        body_files = [p for p in sorted(sdir.iterdir()) if _is_body_file(p)]
        py_files = [p for p in body_files if p.suffix == ".py"]
        for pf in py_files:
            try:
                py_compile.compile(str(pf), doraise=True)
            except py_compile.PyCompileError as exc:
                return {"stdout": "", "stderr": f"[install] REJECTED syntax error in {pf.name}: {exc}\n", "rc": 1}

        if not (sdir / "servo.py").is_file() or not (sdir / "motor.py").is_file():
            return {"stdout": "", "stderr": "[install] REJECTED: servo.py and motor.py are required.\n", "rc": 1}

        # 3. Commit any uncommitted changes on slot branch
        _git(sdir, "add", "-A")
        st = _git(sdir, "status", "--porcelain")
        if st.stdout.strip():
            cm = _git(sdir, "commit", "-m", message)
            if cm.returncode != 0:
                return {"stdout": "", "stderr": f"[install] git commit failed: {cm.stderr}\n", "rc": 1}

        # 4. Push slot branch to host bare repo
        repo = str(D / "repo.git")
        ps = _git(sdir, "push", repo, f"HEAD:slot-{slot}")
        if ps.returncode != 0:
            return {"stdout": "", "stderr": f"[install] git push slot-{slot} failed: {ps.stderr}\n", "rc": 1}

        # 5. Merge cleanly into main inside a temporary integration clone
        merge_dir = D / "private" / "merge_stage"
        if merge_dir.exists():
            shutil.rmtree(merge_dir)
        cl = subprocess.run(["git", "clone", "-b", "main", repo, str(merge_dir)], capture_output=True, text=True)
        if cl.returncode != 0:
            return {"stdout": "", "stderr": f"[install] stage clone failed: {cl.stderr}\n", "rc": 1}
        _git(merge_dir, "config", "user.name", f"opus-slot-{slot}")
        _git(merge_dir, "config", "user.email", f"slot-{slot}@fresh60.local")
        mg = _git(merge_dir, "merge", "--no-edit", f"origin/slot-{slot}")
        if mg.returncode != 0:
            shutil.rmtree(merge_dir, ignore_errors=True)
            return {
                "stdout": "",
                "stderr": f"[install] REJECTED: merge conflict with origin/main.\nRun: git fetch origin && git rebase origin/main, resolve conflicts, test in sim_run, and retry `install`.\n{mg.stdout}\n{mg.stderr}\n",
                "rc": 1,
            }

        # Double-check merged embody.py and syntax of merged tree
        if sha256(merge_dir / "embody.py") != baseline_embody_sha:
            shutil.rmtree(merge_dir, ignore_errors=True)
            return {"stdout": "", "stderr": "[install] REJECTED: merged embody.py differs from baseline.\n", "rc": 1}
        merged_body = [p for p in sorted(merge_dir.iterdir()) if _is_body_file(p)]
        for pf in merged_body:
            if pf.suffix == ".py":
                try:
                    py_compile.compile(str(pf), doraise=True)
                except py_compile.PyCompileError as exc:
                    shutil.rmtree(merge_dir, ignore_errors=True)
                    return {"stdout": "", "stderr": f"[install] REJECTED post-merge syntax error in {pf.name}: {exc}\n", "rc": 1}

        pm = _git(merge_dir, "push", repo, "main:main")
        if pm.returncode != 0:
            shutil.rmtree(merge_dir, ignore_errors=True)
            return {"stdout": "", "stderr": f"[install] push main failed: {pm.stderr}\n", "rc": 1}
        head_sha = _git(merge_dir, "rev-parse", "--short", "HEAD").stdout.strip()

        # 6. Sync ONLY clean body files into live D/work/
        work = D / "work"
        keep_names = {p.name for p in merged_body}
        for existing in list(work.iterdir()):
            if existing.is_file() and existing.suffix in BODY_EXTS and existing.name not in keep_names:
                existing.unlink(missing_ok=True)
        loc = 0
        for src in merged_body:
            shutil.copy2(src, work / src.name)
            if src.suffix in (".py", ".c", ".h"):
                loc += len(src.read_text(encoding="utf-8", errors="replace").splitlines())
        shutil.rmtree(merge_dir, ignore_errors=True)

        # 7. Trigger live hot-swap on control.py's install.sock
        isock = D / "sock" / "install.sock"
        if not isock.exists():
            return {
                "stdout": f"[install] Merged to main ({head_sha}, {len(merged_body)} files, {loc} LOC). Live bridge offline (will load on next kitchen).\n",
                "stderr": "",
                "rc": 0,
            }
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(25.0)
                c.connect(str(isock))
                c.sendall(b"install\n")
                reply = c.recv(8192).decode("utf-8", errors="replace").strip()
        except Exception as exc:
            return {"stdout": "", "stderr": f"[install] Merged main ({head_sha}) but live install.sock error: {exc}\n", "rc": 1}

        board_post("install", f"slot-{slot} installed main@{head_sha} ({len(merged_body)} files, {loc} LOC): {message} | live: {reply[:200]}")
        say(f"INSTALLED slot-{slot} main@{head_sha} ({len(merged_body)} files, {loc} LOC): {reply[:160]}")
        return {
            "stdout": f"[install] OK main@{head_sha} ({len(merged_body)} body files, {loc} LOC)\n{reply}\n",
            "stderr": "",
            "rc": 0,
        }


def _promote_server() -> None:
    sp = D / "sock" / "promote.sock"
    sp.unlink(missing_ok=True)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sp))
    os.chmod(sp, 0o660)
    srv.listen(16)
    srv.settimeout(1.0)
    while not STOP:
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break

        def _one(c: socket.socket):
            try:
                c.settimeout(10.0)
                buf = b""
                while b"\n" not in buf and len(buf) < 65536:
                    ch = c.recv(8192)
                    if not ch:
                        break
                    buf += ch
                req = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
                rep = _promote_slot(int(req.get("slot", -1)), str(req.get("message", "")))
                c.sendall((json.dumps(rep) + "\n").encode("utf-8"))
            except Exception as exc:
                try:
                    c.sendall((json.dumps({"stdout": "", "stderr": f"[install] error: {exc}\n", "rc": 2}) + "\n").encode("utf-8"))
                except OSError:
                    pass
            finally:
                c.close()

        threading.Thread(target=_one, args=(conn,), daemon=True).start()
    sp.unlink(missing_ok=True)


def _opus_bwrap_cmd(slot: int, role: str, claude_args: list[str]) -> tuple[list[str], int]:
    """Isolated bwrap sandbox for one Opus 5.6 slot with transient access-only OAuth token."""
    creds = json.loads((Path.home() / ".claude/.credentials.json").read_text(encoding="utf-8"))["claudeAiOauth"]
    payload = {k: v for k, v in creds.items() if k not in ("refreshToken", "refreshTokenExpiresAt")}
    fd = os.memfd_create(f"opus-slot-{slot}")
    os.write(fd, json.dumps({"claudeAiOauth": payload}).encode("utf-8"))
    os.lseek(fd, 0, 0)

    slot_dir = D / "slots" / f"slot-{slot}"
    dojo_src = str((D / "dojo_rig").resolve())
    cmd = [
        "bwrap", "--die-with-parent", "--unshare-all", "--share-net", "--hostname", f"fresh60-s{slot}",
        "--ro-bind", "/usr", "/usr",
        "--ro-bind", "/etc", "/etc",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/bin", "/sbin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/dev/shm", "--tmpfs", "/tmp", "--tmpfs", "/home",
        "--dir", "/home/agent/.claude", "--perms", "0600",
        "--file", str(fd), "/home/agent/.claude/.credentials.json",
        "--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve",
        "--ro-bind", str(CLI), "/opt/cli/claude",
        "--ro-bind", str(D / "labtools"), "/opt/labtools",
        "--ro-bind", str(D / "lessons"), "/lessons",
        "--ro-bind", str(D / "kit"), "/kit",
        "--ro-bind", dojo_src, "/dojo",
        "--ro-bind", str(D / "sock"), "/run/robot",
        "--ro-bind", str(D / "view"), "/live",
        "--ro-bind", str(D / "history"), "/history",
        "--ro-bind", str(D / "state"), "/state",
        "--bind", str(D / "state/inbox"), "/state/inbox",
        "--bind", str(D / "board"), "/board",
        "--bind", str(D / "repo.git"), "/repo.git",
        "--bind", str(slot_dir), "/home/agent/work",
        "--chdir", "/home/agent/work",
        "--clearenv",
    ]
    env = {
        "HOME": "/home/agent",
        "USER": "agent",
        "TERM": "dumb",
        "LANG": "C.UTF-8",
        "PATH": "/usr/local/bin:/usr/bin:/opt/labtools",
        "PYTHONDONTWRITEBYTECODE": "1",
        "SELF_HOME": "/state",
        "BOARD_DIR": "/board",
        "OPUS_SLOT": str(slot),
        "OPUS_ROLE": role,
        "DISABLE_AUTOUPDATER": "1",
        "DISABLE_INSTALLATION_CHECKS": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    }
    for k, v in env.items():
        cmd += ["--setenv", k, v]
    return [*cmd, "/opt/cli/claude", *claude_args], fd


def _run_opus_slot(slot: int, role: str, tag: str, prompt: str, visit_cap_s: float = 2700.0) -> dict:
    """Run one Opus 5.6 visit in slot-{slot}. Returns receipt dict."""
    with SLOTS_LOCK:
        SLOTS_STATE[slot].update(role=role, status="running", tag=tag, started=time.time())

    # Sync slot clone with latest main cleanly if no dirty changes
    sdir = D / "slots" / f"slot-{slot}"
    if not _git(sdir, "status", "--porcelain").stdout.strip():
        _git(sdir, "fetch", str(D / "repo.git"), "main")
        _git(sdir, "merge", "--no-edit", "FETCH_HEAD")

    args = [
        "-p", "--model", MODEL, "--effort", "high",
        "--restricted", "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
        "--tools", "Read,Write,Edit,Grep,Glob,Bash",
        "--allowedTools", "Read,Write,Edit,Grep,Glob", "Bash",
        "--add-dir", "/lessons", "/kit", "/dojo", "/live", "/history", "/state", "/board",
        "--output-format", "stream-json", "--verbose",
    ]
    out_path = D / "private" / f"{tag}.jsonl"
    err_path = D / "private" / f"{tag}.err"
    (D / "private" / f"{tag}.prompt").write_text(prompt, encoding="utf-8")

    t0 = time.monotonic()
    rc = -1
    rate_limited = False
    cost_usd = 0.0
    turns = 0
    try:
        cmd, fd = _opus_bwrap_cmd(slot, role, args)
        with out_path.open("wb") as out_f, err_path.open("wb") as err_f:
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=out_f, stderr=err_f, pass_fds=(fd,), start_new_session=True)
            finally:
                os.close(fd)
            proc.stdin.write(prompt.encode("utf-8"))
            proc.stdin.close()
            while proc.poll() is None:
                if STOP or (D / "STOP").exists() or (time.monotonic() - t0) > visit_cap_s:
                    os.killpg(proc.pid, signal.SIGTERM)
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                    break
                time.sleep(1.5)
            rc = int(proc.returncode if proc.returncode is not None else -1)

        # Parse result & rate limit signals
        if out_path.is_file():
            for line in out_path.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if ev.get("type") == "rate_limit_event":
                    info = ev.get("rate_limit_info") or {}
                    if info.get("status") not in (None, "allowed"):
                        rate_limited = True
                elif ev.get("type") == "result":
                    cost_usd = float(ev.get("total_cost_usd") or 0.0)
                    turns = int(ev.get("num_turns") or 0)
                    if ev.get("is_error") and "rate" in str(ev.get("result", "")).lower():
                        rate_limited = True
    except Exception as exc:
        err_path.write_text(f"launch error: {exc}\n", encoding="utf-8")
        rc = 99
    finally:
        dur = round(time.monotonic() - t0, 1)
        with SLOTS_LOCK:
            SLOTS_STATE[slot]["status"] = "idle"
            SLOTS_STATE[slot]["visits"] += 1
            SLOTS_STATE[slot]["last_rc"] = rc
        rec = {"ts": time.time(), "slot": slot, "role": role, "tag": tag, "rc": rc, "dur_s": dur, "cost_usd": round(cost_usd, 4), "turns": turns, "rate_limited": rate_limited}
        append_jsonl(D / "private" / "opus_visits.jsonl", rec)
        say(f"Opus s{slot}/{role} ({tag}) finished rc={rc} dur={dur}s turns={turns} cost=${cost_usd:.2f} rl={rate_limited}")
    return rec


def _launch_wave(kitchen_cfg: dict, reason: str, wave_idx: int, roles: tuple[tuple[str, str], ...], live: dict, holds: dict) -> list[dict]:
    """Launch up to 4 parallel Opus 5.6 sessions concurrently and wait for the wave to finish."""
    mission = (D / "MISSION.md").read_text(encoding="utf-8")
    k = kitchen_cfg["n"]
    rev = read_json(D / "view/status.json").get("revision", "r000")
    ledger_tail = []
    lp = D / "ledger.jsonl"
    if lp.is_file():
        ledger_tail = [json.loads(l) for l in lp.read_text(encoding="utf-8").splitlines()[-6:]]
    board_summary = [
        {"k": r["kitchen"], "held": r["held"], "unassisted": r.get("unassisted_held"), "falls": r.get("falls")}
        for r in ledger_tail
    ]

    results: list[dict] = []
    res_lock = threading.Lock()
    threads: list[threading.Thread] = []

    for slot, (role, mandate) in enumerate(roles[:4]):
        tag = f"k{k:02d}_w{wave_idx:02d}_s{slot}_{role}"
        header = (
            f"\n---\n## Active Assignment — Kitchen {k} (layout={kitchen_cfg['layout']}, style={kitchen_cfg['style']}, seed={kitchen_cfg['seed']}, lane={kitchen_cfg['lane']}) | Wave {wave_idx} | Slot {slot} (`{role}`)\n"
            f"- **Wake reason:** {reason}\n"
            f"- **Live revision:** `{rev}` | **Holds so far (500-valid-tick):** `{len(holds)}/8` ({list(holds.keys())})\n"
            f"- **Live task:** `{live.get('task')}` | **wall_s:** `{live.get('wall_s', 0):.0f}s` | **falls:** `{live.get('fall_count', 0)}` | **invalid:** `{live.get('invalid_ticks', 0)}`\n"
            f"- **Recent kitchens:** `{json.dumps(board_summary)}`\n\n"
            f"### Your Role (`{role}`)\n{mandate}\n\n"
            f"Coordinate with the other 3 parallel slots via `board read` / `board post` / `board claim` and `/repo.git` branches (`slot-0..3`). "
            f"Verify your work in `sim_run` (and `dojo_run` / `gcp_run` as appropriate) before calling `install`. Keep your visit focused (~35 min max).\n"
        )

        def _worker(sl=slot, rl=role, tg=tag, pr=mission + header):
            r = _run_opus_slot(sl, rl, tg, pr, visit_cap_s=2400.0)
            with res_lock:
                results.append(r)

        t = threading.Thread(target=_worker, name=f"opus-s{slot}", daemon=True)
        t.start()
        threads.append(t)
        time.sleep(1.5)  # Stagger startup slightly so initial board reads & auth don't stampede

    for t in threads:
        t.join()
    return results


def _start_world_and_bridge(cfg: dict, duration_s: int):
    for p in (D / "world.ready", D / "holds.json", D / "world_live.json", D / "world_summary.json"):
        p.unlink(missing_ok=True)
    (D / "view/retina").mkdir(parents=True, exist_ok=True)
    (D / "private").mkdir(parents=True, exist_ok=True)

    world_cmd = [
        str(D / "v/bin/python"), "-B", str(D / "observe_world.py"),
        "--seed", str(cfg["seed"]), "--layout", str(cfg["layout"]), "--style", str(cfg["style"]),
        "--duration-s", str(duration_s),
        "--sock", "private/control.sock",
        "--obs-sock", "private/observe.sock",
        "--retina", "view/retina/retina.bin",
        "--retina-state-path", "/live/retina/retina.bin",
        "--spec-out", "view/spec.json",
        "--ready", "world.ready",
        "--live-out", "world_live.json",
        "--summary-out", "world_summary.json",
        "--render-every", "50",
        "--rt-scale", "1",
    ]
    wlog = (D / "private/world.log").open("w", encoding="utf-8")
    cerr = (D / "private/control.err").open("w", encoding="utf-8")
    world = subprocess.Popen(world_cmd, stdout=wlog, stderr=wlog)
    t0 = time.monotonic()
    while not (D / "world.ready").exists():
        if world.poll() is not None:
            wlog.close(); cerr.close()
            raise RuntimeError(f"world exited early ({world.returncode}); check private/world.log")
        if time.monotonic() - t0 > 180:
            world.terminate(); wlog.close(); cerr.close()
            raise RuntimeError("world ready timeout (180s)")
        time.sleep(0.1)

    def start_bridge():
        return subprocess.Popen(["/usr/bin/python3", "-B", str(D / "control.py")], stdout=cerr, stderr=cerr)

    bridge = start_bridge()
    for _ in range(150):
        if (D / "view/status.json").exists():
            break
        time.sleep(0.1)
    return world, bridge, start_bridge, wlog, cerr


def _stop_procs(*procs) -> None:
    for p in procs:
        if p is not None and p.poll() is None:
            p.terminate()
    for p in procs:
        if p is not None and p.poll() is None:
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()


def _check_call_mind(since_tick: int) -> tuple[int, dict | None]:
    """Fixed wake listener: scans recent archive + hot events.jsonl for call_mind strictly after since_tick."""
    files = sorted(glob.glob(str(D / "state/archive/seg-*.jsonl*")))[-2:] + [str(D / "state/events.jsonl")]
    best_tick = since_tick
    found = None
    for f in files:
        if not os.path.isfile(f):
            continue
        try:
            with (gzip.open(f, "rt", encoding="utf-8") if f.endswith(".gz") else open(f, "r", encoding="utf-8")) as fh:
                for line in fh:
                    if "call_mind" not in line:
                        continue
                    ev = json.loads(line)
                    p = ev.get("payload") or {}
                    t = int(p.get("tick") or 0)
                    if ev.get("name") == "embody.wake" and p.get("wake") == "call_mind" and t > best_tick:
                        best_tick = t
                        found = p
        except (OSError, ValueError, EOFError):
            continue
    return best_tick, found


def _archive_kitchen(cfg: dict) -> None:
    """Preserve per-kitchen logs & durable Self memory before advancing to K+1."""
    kdir = D / "kitchens" / f"K{cfg['n']:02d}"
    if kdir.exists():
        shutil.rmtree(kdir)
    kdir.mkdir(parents=True)
    for name in ("holds.json", "world_live.json", "world_summary.json"):
        p = D / name
        if p.exists():
            shutil.copy2(p, kdir / name)
    for sub in ("private/world.log", "private/control.err", "private/episodes.jsonl", "private/clip_resets.jsonl", "private/scenes.jsonl"):
        p = D / sub
        if p.exists():
            shutil.copy2(p, kdir / p.name)
            if p.name.endswith(".jsonl"):
                p.unlink(missing_ok=True)
    if (D / "view/status.json").exists():
        shutil.copy2(D / "view/status.json", kdir / "status.json")

    # Compact durable Self events (preserve intents, findings, accounts across kitchens; drop noisy 500 Hz ticks)
    durable = []
    for f in sorted(glob.glob(str(D / "state/archive/seg-*.jsonl*"))) + [str(D / "state/events.jsonl")]:
        if not os.path.isfile(f):
            continue
        try:
            with (gzip.open(f, "rt", encoding="utf-8") if f.endswith(".gz") else open(f, "r", encoding="utf-8")) as fh:
                for line in fh:
                    s = line.strip()
                    if not s:
                        continue
                    ev = json.loads(s)
                    if ev.get("name") not in DROP_EVENT_NAMES:
                        durable.append(ev)
        except Exception:
            continue
    # Reset per-kitchen state archive & checkpoint, keep durable Self memory
    shutil.rmtree(D / "state/archive", ignore_errors=True)
    (D / "state/archive").mkdir(parents=True, exist_ok=True)
    (D / "state/checkpoint.json").unlink(missing_ok=True)
    with (D / "state/events.jsonl").open("w", encoding="utf-8") as fh:
        for ev in durable[-5000:]:
            fh.write(json.dumps(ev, separators=(",", ":")) + "\n")
    # Also clean stale archive/rNNN from previous kitchen so next kitchen starts at r000 from latest D/work/
    shutil.rmtree(D / "archive", ignore_errors=True)
    (D / "archive").mkdir(parents=True, exist_ok=True)


def _save_status(mode: str, cfg: dict | None = None, extra: dict | None = None) -> None:
    with SLOTS_LOCK:
        slots = [dict(SLOTS_STATE[i]) for i in range(4)]
    obj = {
        "updated": time.time(),
        "mode": mode,
        "current": cfg,
        "slots": slots,
        **(extra or {}),
    }
    write_json(D / "status.json", obj)


def run_kitchen(cfg: dict) -> dict:
    """Run one kitchen live at 500 Hz with up to 4 parallel Opus slots."""
    k = cfg["n"]
    is_bootstrap = cfg["lane"] == "bootstrap"
    # Long world lease (12h for K1 bootstrap, 2h for K2..K60) — no artificial caps!
    world_dur = 12 * 3600 if is_bootstrap else 2 * 3600
    say(f"=== Starting Kitchen {k}/60 (layout={cfg['layout']}, style={cfg['style']}, seed={cfg['seed']}, lane={cfg['lane']}) ===")
    board_post("driver", f"Starting Kitchen {k}/60 (layout={cfg['layout']}, style={cfg['style']}, seed={cfg['seed']}, lane={cfg['lane']})")

    world, bridge, start_bridge, wlog, cerr = _start_world_and_bridge(cfg, world_dur)
    t_start = time.monotonic()
    last_hold_at = t_start
    best_holds = 0
    unassisted_holds: int | None = None
    waves = 0
    seen_call_tick = 0
    last_fall_mark = 0
    last_fall_t = t_start
    reason = "complete"
    max_waves_per_kitchen = 999 if is_bootstrap else 4

    try:
        while not STOP and not (D / "STOP").exists():
            while (D / "PAUSE").exists() and not STOP:
                _save_status("paused", cfg)
                time.sleep(5)
            if world.poll() is not None:
                reason = "world_ended"
                break
            if bridge.poll() is not None:
                say(f"K{k:02d}: restarting bridge")
                bridge = start_bridge()

            live = read_json(D / "world_live.json")
            holds = read_json(D / "holds.json")
            n_held = len(holds)
            now = time.monotonic()

            if n_held > best_holds:
                best_holds = n_held
                last_hold_at = now
                say(f"K{k:02d}: {n_held}/8 holds ({list(holds.keys())})")

            _save_status("running", cfg, {"held": n_held, "waves": waves, "elapsed_s": round(now - t_start, 1)})

            if n_held >= 8:
                if unassisted_holds is None:
                    unassisted_holds = 8
                reason = "all_held"
                say(f"K{k:02d}: ALL 8/8 HELD! (unassisted={unassisted_holds}, waves={waves})")
                break

            # Decide whether to wake the 4-Opus team
            wake_reason = None
            if is_bootstrap and waves == 0:
                wake_reason = "K1 fresh-body bootstrap from blank motor.py (build full refactored stack from /lessons/)"
            elif is_bootstrap and (now - last_hold_at) >= 120:
                wake_reason = f"K1 bootstrap wave {waves + 1}: currently {n_held}/8 holds, continue building/refining until 8/8"
            else:
                # Circuit / Holdout: let body run autonomously first; wake on real trouble
                new_tick, call_ev = _check_call_mind(seen_call_tick)
                if call_ev is not None:
                    seen_call_tick = new_tick  # ONLY advance to the exact tick we are handling (never skip!)
                    wake_reason = f"body call_mind at tick {new_tick}: {json.dumps(call_ev)[:200]}"
                else:
                    falls = int(live.get("fall_count") or 0)
                    if falls - last_fall_mark >= 6 and (now - last_fall_t) <= 180:
                        last_fall_mark = falls
                        last_fall_t = now
                        wake_reason = f"repeated falls ({falls} total, +6 in <=3m) on task {live.get('task')}"
                    elif (now - last_hold_at) >= 240:
                        wake_reason = f"stalled >=4m with no new hold on task {live.get('task')} ({n_held}/8 holds)"

            if wake_reason:
                if unassisted_holds is None:
                    unassisted_holds = n_held
                if waves >= max_waves_per_kitchen:
                    reason = f"max_waves_{waves}"
                    say(f"K{k:02d}: reached {waves} waves at {n_held}/8 holds, advancing to next kitchen")
                    break
                waves += 1
                roles = ROLES_BOOTSTRAP if is_bootstrap else ROLES_CIRCUIT
                say(f"K{k:02d}: launching 4-Opus wave {waves} ({wake_reason})")
                _save_status("opus_wave", cfg, {"held": n_held, "waves": waves, "wake_reason": wake_reason})
                recs = _launch_wave(cfg, wake_reason, waves, roles, live, holds)
                if any(r.get("rate_limited") for r in recs):
                    say("Subscription rate-limit signal detected — backing off 300s before next wave")
                    _save_status("rate_limit_backoff", cfg, {"held": n_held, "waves": waves})
                    for _ in range(60):
                        if STOP or (D / "STOP").exists():
                            break
                        time.sleep(5)
                last_hold_at = time.monotonic()
                last_fall_mark = int(read_json(D / "world_live.json").get("fall_count") or 0)
                last_fall_t = time.monotonic()
                continue

            time.sleep(2.0)
    finally:
        _stop_procs(bridge, world)
        wlog.close()
        cerr.close()

    live = read_json(D / "world_live.json")
    holds = read_json(D / "holds.json")
    if unassisted_holds is None:
        unassisted_holds = len(holds)
    receipt = {
        "kitchen": k,
        "layout": cfg["layout"],
        "style": cfg["style"],
        "seed": cfg["seed"],
        "lane": cfg["lane"],
        "at": time.time(),
        "elapsed_s": round(time.monotonic() - t_start, 1),
        "reason": reason,
        "held": len(holds),
        "unassisted_held": unassisted_holds,
        "first_true": live.get("score", 0),
        "falls": live.get("fall_count", 0),
        "invalid": live.get("invalid_ticks", 0),
        "waves": waves,
        "holds": holds,
        "revision": read_json(D / "view/status.json").get("revision", "r000"),
    }
    append_jsonl(D / "ledger.jsonl", receipt)
    _archive_kitchen(cfg)
    return receipt


def main() -> None:
    signal.signal(signal.SIGTERM, halt)
    signal.signal(signal.SIGINT, halt)

    # Start all 3 tool brokers + internal promote.sock server
    brokers = []
    for name in ("sim_broker.py", "dojo_broker.py", "gcp_broker.py"):
        lf = (D / "private" / (name.replace(".py", ".log"))).open("a", encoding="utf-8")
        brokers.append((name, subprocess.Popen([sys.executable, "-B", "-u", str(D / name)], stdout=lf, stderr=lf), lf))

    threading.Thread(target=_promote_server, name="promote-server", daemon=True).start()
    for _ in range(100):
        if all((D / "sock" / s).exists() for s in ("sim.sock", "dojo.sock", "gcp.sock", "promote.sock")):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("Brokers failed to bind sockets")
    say("All 4 brokers online (sim.sock, dojo.sock, gcp.sock, promote.sock)")

    plan = read_json(D / "plan.json")
    done_kitchens = set()
    if (D / "ledger.jsonl").is_file():
        for line in (D / "ledger.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                done_kitchens.add(json.loads(line)["kitchen"])
            except Exception:
                pass

    try:
        for cfg in plan:
            if STOP or (D / "STOP").exists():
                break
            if cfg["n"] in done_kitchens:
                continue
            run_kitchen(cfg)
    finally:
        _save_status("stopped")
        say("Shutting down brokers (cleaning up any GCP Spot VMs)...")
        for name, p, lf in brokers:
            if p.poll() is None:
                p.terminate()
        for name, p, lf in brokers:
            try:
                p.wait(timeout=30)
            except subprocess.TimeoutExpired:
                p.kill()
            lf.close()
        say("Shutdown complete.")


if __name__ == "__main__":
    main()
