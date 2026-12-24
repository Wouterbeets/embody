#!/usr/bin/env python3
"""Arrival-awake, rolling 4-parallel-Opus live harness for an unknown held-out kitchen.

- Drops the Fresh60 Champion live at 500 Hz into a truly unseen held-out kitchen (withheld ID).
- Wakes ALL 4 parallel Opus 5.6 slots IMMEDIATELY on arrival (t = 0) — eyes wide open.
- Rolling 4-slot pool: no wave barrier idle time; whenever any slot finishes and holds < 8,
  it respawns fresh with updated live status & git/board continuity until 8/8 honest holds!
- Stops cleanly once all 8/8 honest 500-tick holds land (or on STOP / SIGTERM).
"""
from __future__ import annotations

import hashlib
import json
import os
import py_compile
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

# Truly unseen held-out kitchen (explicitly in train_vision_data.py HELD={6,12,18,24,30,36,42,48,54,60}, never touched!)
SECRET_LAYOUT = 54
SECRET_STYLE = 54
SECRET_SEED = 777
WORLD_DUR_S = 6 * 3600
VISIT_CAP_S = 2400.0  # 40 min rolling context refresh per slot

MODEL = "claude-opus-5-6"
CLI = Path.home() / ".local/opt/claude-code-2.1.354/node_modules/@anthropic-ai/claude-code-linux-x64/claude"
BODY_EXTS = {".py", ".bin", ".so", ".c", ".h", ".json", ".txt", ".dat", ".pkl"}
SCRATCH_PREFIXES = ("test_", "train_", "eval_", "bench_", "tmp_", "scratch_", "drill_", "sweep_", "debug_")

ROLES = (
    ("architect", "Arrival scout & live integrator: IMMEDIATELY snap `/live/retina/retina.bin` to `snap.jpg` and inspect the new room + `/live/status.json` + `/state/events.jsonl`. Watch every task transition live, diagnose stalls/misses on the fly, coordinate the other 3 slots on `board`, verify general hot-patches in `sim_run`, and push live via `install`."),
    ("vision-reflex", "Live eye & room-scanning reflex specialist: inspect `snap.jpg` and live `vision.py` tracks/doubt on this unseen kitchen! Spot any unseen fixture style, lighting/color shift, depth bias, or missed sighting immediately — build tighter online eye-scanning & approach-time visual micro-adjustment reflexes (and fine-tune/adapt cleanly if needed) so the robot locks onto unfamiliar fixtures while walking toward them."),
    ("manip-reflex", "Tight closed-loop manipulation & tactile-adaptation specialist: watch live reaches, probes, hooks, and grasps in `/state/events.jsonl` and `snap.jpg`. Turn failures in this unfamiliar kitchen into tighter online tactile/visual feedback loops (adaptive approach, contact-guided re-aiming, slip recovery, compliant grips) and hot-patch live."),
    ("loco-nav", "Live locomotion, active-viewpoint & obstacle specialist: monitor live walking, stance alignment, falls, snags, and counter clearance. Upgrade approach trajectories and online stance/yaw micro-adjustments (including active camera-aiming viewpoints while walking toward targets) so the body handles unfamiliar room geometry smoothly with 0 falls."),
)

STOP = False
ALL_HELD = False
PROMOTE_LOCK = threading.Lock()
SLOTS_LOCK = threading.Lock()
SLOTS_STATE: dict[int, dict] = {
    i: {"slot": i, "role": ROLES[i][0], "status": "starting", "tag": "", "started": 0.0, "visits": 0, "last_rc": None, "cost_usd": 0.0}
    for i in range(4)
}


def halt(*_):
    global STOP
    STOP = True


def say(msg: str) -> None:
    print(f"{time.strftime('%F %T')} [unknown-k] {msg}", flush=True)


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


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)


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
    if not (0 <= slot < 4):
        return {"stdout": "", "stderr": f"[install] invalid slot {slot}\n", "rc": 2}
    sdir = D / "slots" / f"slot-{slot}"
    baseline_embody_sha = sha256(D / "kit/baseline/embody.py")

    with PROMOTE_LOCK:
        emp = sdir / "embody.py"
        if not emp.is_file() or sha256(emp) != baseline_embody_sha:
            return {"stdout": "", "stderr": "[install] REJECTED: embody.py was modified or missing.\n", "rc": 1}

        body_files = [p for p in sorted(sdir.iterdir()) if _is_body_file(p)]
        for pf in body_files:
            if pf.suffix == ".py":
                try:
                    py_compile.compile(str(pf), doraise=True)
                except py_compile.PyCompileError as exc:
                    return {"stdout": "", "stderr": f"[install] REJECTED syntax error in {pf.name}: {exc}\n", "rc": 1}

        if not (sdir / "servo.py").is_file() or not (sdir / "motor.py").is_file():
            return {"stdout": "", "stderr": "[install] REJECTED: servo.py and motor.py required.\n", "rc": 1}

        _git(sdir, "add", "-A")
        if _git(sdir, "status", "--porcelain").stdout.strip():
            cm = _git(sdir, "commit", "-m", message)
            if cm.returncode != 0:
                return {"stdout": "", "stderr": f"[install] git commit failed: {cm.stderr}\n", "rc": 1}

        repo = str(D / "repo.git")
        ps = _git(sdir, "push", repo, f"HEAD:slot-{slot}")
        if ps.returncode != 0:
            return {"stdout": "", "stderr": f"[install] git push slot-{slot} failed: {ps.stderr}\n", "rc": 1}

        merge_dir = D / "private" / "merge_stage"
        if merge_dir.exists():
            shutil.rmtree(merge_dir)
        cl = subprocess.run(["git", "clone", "-b", "main", repo, str(merge_dir)], capture_output=True, text=True)
        if cl.returncode != 0:
            return {"stdout": "", "stderr": f"[install] stage clone failed: {cl.stderr}\n", "rc": 1}
        _git(merge_dir, "config", "user.name", f"opus-slot-{slot}")
        _git(merge_dir, "config", "user.email", f"slot-{slot}@unknown-k.local")
        mg = _git(merge_dir, "merge", "--no-edit", f"origin/slot-{slot}")
        if mg.returncode != 0:
            shutil.rmtree(merge_dir, ignore_errors=True)
            return {
                "stdout": "",
                "stderr": f"[install] REJECTED: merge conflict with origin/main.\nRun: git fetch origin && git rebase origin/main, resolve, test, and retry `install`.\n{mg.stdout}\n{mg.stderr}\n",
                "rc": 1,
            }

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

        isock = D / "sock" / "install.sock"
        if not isock.exists():
            return {"stdout": f"[install] Merged main@{head_sha} ({len(merged_body)} files, {loc} LOC), bridge offline.\n", "stderr": "", "rc": 0}
        try:
            with socket.socket(socket.AF_UNIX) as c:
                c.settimeout(25.0)
                c.connect(str(isock))
                c.sendall(b"install\n")
                reply = c.recv(8192).decode("utf-8", errors="replace").strip()
        except Exception as exc:
            return {"stdout": "", "stderr": f"[install] Merged main@{head_sha} but live install.sock error: {exc}\n", "rc": 1}

        board_post("install", f"slot-{slot} installed main@{head_sha} ({len(merged_body)} files, {loc} LOC): {message} | live: {reply[:200]}")
        say(f"INSTALLED slot-{slot} main@{head_sha} ({len(merged_body)} files, {loc} LOC): {reply[:160]}")
        return {"stdout": f"[install] OK main@{head_sha} ({len(merged_body)} body files, {loc} LOC)\n{reply}\n", "stderr": "", "rc": 0}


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
    creds = json.loads((Path.home() / ".claude/.credentials.json").read_text(encoding="utf-8"))["claudeAiOauth"]
    payload = {k: v for k, v in creds.items() if k not in ("refreshToken", "refreshTokenExpiresAt")}
    fd = os.memfd_create(f"unk-slot-{slot}")
    os.write(fd, json.dumps({"claudeAiOauth": payload}).encode("utf-8"))
    os.lseek(fd, 0, 0)

    slot_dir = D / "slots" / f"slot-{slot}"
    dojo_src = str((D / "dojo_rig").resolve())
    cmd = [
        "bwrap", "--die-with-parent", "--unshare-all", "--share-net", "--hostname", f"unk-s{slot}",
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
        # /opt/labtools FIRST so bare `install`, `board`, `sim_run`, `dojo_run`, `gcp_run` resolve directly!
        "PATH": "/opt/labtools:/usr/local/bin:/usr/bin",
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


def _rolling_slot_loop(slot: int) -> None:
    """Independent rolling Opus 5.6 worker for slot 0..3. Zero wave barrier!"""
    role, mandate = ROLES[slot]
    visit_n = 0
    time.sleep(slot * 1.5)  # Gentle startup stagger
    while not STOP and not ALL_HELD and not (D / "STOP").exists():
        while (D / "PAUSE").exists() and not STOP and not ALL_HELD:
            with SLOTS_LOCK:
                SLOTS_STATE[slot]["status"] = "paused"
            time.sleep(3)
        if STOP or ALL_HELD:
            break

        visit_n += 1
        tag = f"unk_v{visit_n:02d}_s{slot}_{role}"
        mission = (D / "MISSION.md").read_text(encoding="utf-8")
        live = read_json(D / "world_live.json")
        holds = read_json(D / "holds.json")
        vs = read_json(D / "view/status.json")
        rev = vs.get("revision", "r000")

        # Sync clean slot with main before starting visit
        sdir = D / "slots" / f"slot-{slot}"
        if not _git(sdir, "status", "--porcelain").stdout.strip():
            _git(sdir, "fetch", str(D / "repo.git"), "main")
            _git(sdir, "merge", "--no-edit", "FETCH_HEAD")

        arrival_note = (
            "**ARRIVAL WAKE (t = 0):** The body JUST entered this unknown held-out kitchen! "
            "Snap `/live/retina/retina.bin` immediately, watch it live, and hot-patch tight closed-loop visual/tactile reflexes on the fly."
            if visit_n == 1
            else f"**ROLLING CONTINUATION (visit {visit_n}):** Check `board read` and live `snap.jpg` + `/live/status.json` for where the body is right now."
        )
        header = (
            f"\n---\n## Live Unknown Kitchen — Slot {slot} (`{role}`) | Visit {visit_n}\n"
            f"- {arrival_note}\n"
            f"- **Live revision:** `{rev}` | **Honest 500-tick holds:** `{len(holds)}/8` ({list(holds.keys())})\n"
            f"- **Live task:** `{live.get('task')}` | **wall_s:** `{live.get('wall_s', 0):.0f}s` | **falls:** `{live.get('fall_count', 0)}` | **invalid:** `{live.get('invalid_ticks', 0)}`\n\n"
            f"### Your Role (`{role}`)\n{mandate}\n"
        )
        prompt = mission + header

        with SLOTS_LOCK:
            SLOTS_STATE[slot].update(status="running", tag=tag, started=time.time())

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
        cost_usd = 0.0
        turns = 0
        rate_limited = False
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
                    if STOP or ALL_HELD or (D / "STOP").exists() or (time.monotonic() - t0) > VISIT_CAP_S:
                        os.killpg(proc.pid, signal.SIGTERM)
                        try:
                            proc.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            os.killpg(proc.pid, signal.SIGKILL)
                        break
                    time.sleep(1.5)
                rc = int(proc.returncode if proc.returncode is not None else -1)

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
        except Exception as exc:
            err_path.write_text(f"launch error: {exc}\n", encoding="utf-8")
            rc = 99
        finally:
            dur = round(time.monotonic() - t0, 1)
            with SLOTS_LOCK:
                SLOTS_STATE[slot]["status"] = "idle"
                SLOTS_STATE[slot]["visits"] += 1
                SLOTS_STATE[slot]["last_rc"] = rc
                SLOTS_STATE[slot]["cost_usd"] = round(SLOTS_STATE[slot]["cost_usd"] + cost_usd, 4)
            rec = {"ts": time.time(), "slot": slot, "role": role, "tag": tag, "rc": rc, "dur_s": dur, "cost_usd": round(cost_usd, 4), "turns": turns, "rate_limited": rate_limited}
            append_jsonl(D / "private" / "opus_visits.jsonl", rec)
            say(f"Opus s{slot}/{role} ({tag}) done rc={rc} dur={dur}s turns={turns} cost=${cost_usd:.2f} rl={rate_limited}")

        if rate_limited:
            with SLOTS_LOCK:
                SLOTS_STATE[slot]["status"] = "rate_limit_backoff"
            for _ in range(60):
                if STOP or ALL_HELD:
                    break
                time.sleep(5)
        else:
            for _ in range(5):
                if STOP or ALL_HELD:
                    break
                time.sleep(2)


def _start_world_and_bridge():
    for p in (D / "world.ready", D / "holds.json", D / "world_live.json", D / "world_summary.json"):
        p.unlink(missing_ok=True)
    (D / "view/retina").mkdir(parents=True, exist_ok=True)
    (D / "private").mkdir(parents=True, exist_ok=True)

    world_cmd = [
        str(D / "v/bin/python"), "-B", str(D / "observe_world.py"),
        "--seed", str(SECRET_SEED), "--layout", str(SECRET_LAYOUT), "--style", str(SECRET_STYLE),
        "--duration-s", str(WORLD_DUR_S),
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


def _save_status(mode: str, t0: float, extra: dict | None = None) -> None:
    with SLOTS_LOCK:
        slots = [dict(SLOTS_STATE[i]) for i in range(4)]
    holds = read_json(D / "holds.json")
    write_json(D / "status.json", {
        "updated": time.time(),
        "mode": mode,
        "elapsed_s": round(time.monotonic() - t0, 1),
        "held": len(holds),
        "slots": slots,
        **(extra or {}),
    })


def main() -> None:
    global ALL_HELD, STOP
    signal.signal(signal.SIGTERM, halt)
    signal.signal(signal.SIGINT, halt)

    # Start all 3 tool brokers + internal promote.sock
    brokers = []
    for name in ("sim_broker.py", "dojo_broker.py", "gcp_broker.py"):
        lf = (D / "private" / name.replace(".py", ".log")).open("a", encoding="utf-8")
        brokers.append((name, subprocess.Popen([sys.executable, "-B", "-u", str(D / name)], stdout=lf, stderr=lf), lf))

    threading.Thread(target=_promote_server, name="promote-server", daemon=True).start()
    for _ in range(300):
        if all((D / "sock" / s).exists() for s in ("sim.sock", "dojo.sock", "gcp.sock", "promote.sock")):
            break
        time.sleep(0.1)
    else:
        raise RuntimeError("Brokers failed to bind sockets")
    say("All 4 brokers online (OOM-safe sim_broker MAX_WORKERS=2, dojo, gcp, promote)")

    t0 = time.monotonic()
    world, bridge, start_bridge, wlog, cerr = _start_world_and_bridge()
    say("LIVE unknown held-out kitchen booted at 500 Hz! Waking all 4 parallel Opus 5.6 slots IMMEDIATELY on arrival!")
    board_post("driver", "ARRIVED in a brand-new unknown held-out kitchen! All 4 minds awake at t=0 — snap /live/retina/retina.bin and watch live!")

    # Spawn 4 independent rolling Opus slots immediately on arrival (t=0)!
    slot_threads = []
    for i in range(4):
        th = threading.Thread(target=_rolling_slot_loop, args=(i,), name=f"rolling-s{i}", daemon=True)
        th.start()
        slot_threads.append(th)

    best_holds = 0
    reason = "complete"
    try:
        while not STOP and not (D / "STOP").exists():
            if world.poll() is not None:
                reason = "world_ended"
                break
            if bridge.poll() is not None:
                say("Restarting bridge")
                bridge = start_bridge()

            holds = read_json(D / "holds.json")
            n_held = len(holds)
            if n_held > best_holds:
                best_holds = n_held
                live = read_json(D / "world_live.json")
                say(f"UNKNOWN KITCHEN HOLD {n_held}/8 ({list(holds.keys())}) at {time.monotonic()-t0:.1f}s | falls={live.get('fall_count',0)} invalid={live.get('invalid_ticks',0)}")
                board_post("driver", f"LIVE HOLD {n_held}/8 ({list(holds.keys())}) at {time.monotonic()-t0:.1f}s!")

            _save_status("live_assisted", t0)

            if n_held >= 8:
                ALL_HELD = True
                reason = "all_held"
                say(f"ALL 8/8 HELD IN UNKNOWN HELD-OUT KITCHEN in {time.monotonic()-t0:.1f}s!!")
                board_post("driver", f"ALL 8/8 HELD in {time.monotonic()-t0:.1f}s! Wrapping up cleanly.")
                break

            time.sleep(2.0)
    finally:
        STOP = True
        for th in slot_threads:
            th.join(timeout=20)
        live = read_json(D / "world_live.json")
        holds = read_json(D / "holds.json")
        receipt = {
            "at": time.time(),
            "elapsed_s": round(time.monotonic() - t0, 1),
            "reason": reason,
            "held": len(holds),
            "first_true": live.get("score", 0),
            "falls": live.get("fall_count", 0),
            "invalid": live.get("invalid_ticks", 0),
            "holds": holds,
            "revision": read_json(D / "view/status.json").get("revision", "r000"),
        }
        write_json(D / "receipt.json", receipt)
        _save_status(reason, t0, {"receipt": receipt})
        _stop_procs(bridge, world)
        wlog.close()
        cerr.close()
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
        say(f"Finished: {reason} ({len(holds)}/8 holds in {receipt['elapsed_s']}s)")


if __name__ == "__main__":
    main()
