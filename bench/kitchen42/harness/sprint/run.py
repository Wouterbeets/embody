#!/usr/bin/env python3
"""One 500 Hz sprint-track life for the Kitchen 2 r019 body, with Opus 5.6 visiting."""
from __future__ import annotations

import glob
import gzip
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

D = Path(__file__).resolve().parent
INHERIT_DIR = Path("/home/wouter/.local/state/embody-primitives/accounts/kitchen42-500hz-gen2-20261221")
SRC_ATEAM = Path("/home/wouter/.local/state/embody-primitives/k42-500hz-opus56-20261222T0012Z/view/ateam")
os.chdir(D)

DURATION = 6 * 3600       # 21,600 s (6h)
MAX_VISIT_S = 2700.0             # 45 min cap per visit
CONSOLIDATE_TIMEOUT_S = 120.0
MODEL = "claude-opus-5-6"
CLAUDE_HOST_BIN = Path("/home/wouter/.local/opt/claude-code-2.1.354/node_modules/@anthropic-ai/claude-code-linux-x64/claude")
CLAUDE_BIN = Path("/opt/claude/claude")
DEFAULT_SLEEP_S = 45
MIN_SLEEP_S = 10
MAX_SLEEP_S = 600
IDLE_VISIT_LIMIT_S = 1500.0
IDLE_BROKER_LIMIT_S = 600.0

PROTECTED_ALWAYS = {
    "install",
    "sleep",
    "graduate",
    "state",
    ".sleep_request.json",
    ".graduate_request.json",
}
DROP_EVENT_NAMES = {
    "embody.result",
    "embody.summary",
    "embody.wake",
    "embody.checkpoint",
    "rung.transition",
    "embody.step",
}


def _sync_claude_home() -> tuple[Path, Path]:
    ch = D / "cache" / "claude_home"
    cdir = ch / ".claude"
    cjson = ch / ".claude.json"
    cdir.mkdir(parents=True, exist_ok=True)
    host_creds = Path.home() / ".claude" / ".credentials.json"
    dst_creds = cdir / ".credentials.json"
    if host_creds.is_file():
        need = (not dst_creds.exists()) or (host_creds.stat().st_mtime > dst_creds.stat().st_mtime)
        if need:
            shutil.copy2(host_creds, dst_creds)
            os.chmod(dst_creds, 0o600)
    host_json = Path.home() / ".claude.json"
    if host_json.is_file() and not cjson.exists():
        shutil.copy2(host_json, cjson)
        os.chmod(cjson, 0o600)
    return cdir, cjson


def bwrap_claude_cmd(
    work_dir: Path,
    include_live: bool = True,
    mount_sock: bool = False,
) -> list[str]:
    uid = os.getuid()
    bus = f"/run/user/{uid}/bus"
    cdir, cjson = _sync_claude_home()
    dojo_src = str((D / "dojo_rig").resolve())
    cmd = [
        "bwrap", "--die-with-parent",
        "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
        "--unshare-cgroup-try", "--share-net", "--hostname", "robo-ops",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/bin", "/sbin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--ro-bind", "/etc", "/etc",
        "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/dev/shm", "--tmpfs", "/tmp", "--tmpfs", "/run",
        "--ro-bind", "/run/systemd/resolve", "/run/systemd/resolve",
        "--dir", "/run/user", "--dir", f"/run/user/{uid}", "--bind", bus, bus,
        "--ro-bind", str(D / "kit"), "/kit",
        "--ro-bind", dojo_src, "/dojo",
        "--ro-bind", str(INHERIT_DIR), "/inherit",
        "--bind", str(D / "state"), "/state",
    ]
    if include_live or mount_sock:
        cmd += ["--ro-bind", str(D / "sock"), "/run/robot"]
    if include_live:
        view_src = str((D / "view").resolve())
        cmd += [
            "--ro-bind", str(D / "history"), "/history",
            "--ro-bind", view_src, "/live",
        ]
        if SRC_ATEAM.is_dir():
            cmd += ["--ro-bind", str(SRC_ATEAM), "/live/ateam"]
    cmd += [
        "--tmpfs", "/home",
        "--dir", "/home/agent",
        "--bind", str(work_dir), "/home/agent/work",
        "--ro-bind", str(D / "labtools"), "/opt/bench/labtools",
        "--ro-bind", str(CLAUDE_HOST_BIN), str(CLAUDE_BIN),
    ]
    if include_live:
        cmd += [
            "--bind", str(D / "state"), "/home/agent/work/state",
            "--ro-bind", str(D / "labtools" / "install"), "/home/agent/work/install",
            "--ro-bind", str(D / "labtools" / "sleep"), "/home/agent/work/sleep",
            "--ro-bind", str(D / "labtools" / "graduate"), "/home/agent/work/graduate",
        ]
    add_dirs = ["/state", "/kit", "/inherit", "/dojo"]
    if include_live:
        add_dirs += ["/live", "/history"]
    cmd += [
        "--bind", str(cdir), "/home/agent/.claude",
        "--bind", str(cjson), "/home/agent/.claude.json",
        "--chdir", "/home/agent/work",
        "--clearenv",
        "--setenv", "HOME", "/home/agent",
        "--setenv", "USER", "agent",
        "--setenv", "TERM", "dumb",
        "--setenv", "LANG", "C.UTF-8",
        "--setenv", "PATH", "/usr/local/bin:/usr/bin:/opt/bench/labtools",
        "--setenv", "PYTHONPATH", "/kit",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "SELF_HOME", "/state",
        "--setenv", "SELF_RECALL_SKIP", "1",
        "--setenv", "DISABLE_UPDATES", "1",
        "--setenv", "DISABLE_INSTALLATION_CHECKS", "1",
        "--setenv", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1",
        "--setenv", "XDG_RUNTIME_DIR", f"/run/user/{uid}",
        "--setenv", "DBUS_SESSION_BUS_ADDRESS", f"unix:path={bus}",
        str(CLAUDE_BIN),
        "-p",
        "--model", MODEL,
        "--dangerously-skip-permissions",
        "--disable-slash-commands",
        "--output-format", "stream-json",
        "--verbose",
        "--add-dir", *add_dirs,
    ]
    return cmd


def _terminate_pg(proc: subprocess.Popen) -> int:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return int(proc.returncode or 0)
    try:
        return int(proc.wait(timeout=10))
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return int(proc.wait())


def _latest_broker_mtime() -> float:
    mt = 0.0
    for name in ("sim_broker.jsonl", "dojo_broker.jsonl"):
        p = D / "private" / name
        if p.exists():
            try:
                mt = max(mt, p.stat().st_mtime)
            except OSError:
                pass
    return mt


def run_visit(
    tag: str,
    work_dir: Path,
    prompt: str,
    timeout_s: float,
    include_live: bool = True,
    mount_sock: bool = False,
) -> tuple[int, float, bool]:
    (D / "private" / f"{tag}.prompt").write_text(prompt, encoding="utf-8")
    out_path = D / "private" / f"{tag}.jsonl"
    err_path = D / "private" / f"{tag}.err"
    cmd = bwrap_claude_cmd(work_dir, include_live=include_live, mount_sock=mount_sock)
    t0 = time.monotonic()
    last_out_size = -1
    last_out_grow = t0
    last_broker_mtime = _latest_broker_mtime()
    last_broker_wall = t0
    watchdog_fired = False

    print(f"{time.strftime('%F %T')} [{tag}] start model={MODEL} timeout={round(timeout_s)}s", flush=True)
    with out_path.open("w") as out, err_path.open("w") as err:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        assert proc.stdin is not None
        proc.stdin.write(prompt.encode("utf-8"))
        proc.stdin.close()
        while True:
            rc = proc.poll()
            if rc is not None:
                break
            now = time.monotonic()
            if now - t0 >= max(10.0, timeout_s):
                print(f"{time.strftime('%F %T')} [{tag}] timeout reached; terminating", flush=True)
                rc = _terminate_pg(proc)
                break
            if include_live:
                try:
                    sz = out_path.stat().st_size
                except OSError:
                    sz = 0
                if sz != last_out_size:
                    last_out_size = sz
                    last_out_grow = now
                mt = _latest_broker_mtime()
                if mt > last_broker_mtime:
                    last_broker_mtime = mt
                    last_broker_wall = now
                if (now - last_out_grow) >= IDLE_VISIT_LIMIT_S and (now - last_broker_wall) >= IDLE_BROKER_LIMIT_S:
                    watchdog_fired = True
                    print(
                        f"{time.strftime('%F %T')} [{tag}] deadlock watchdog triggered "
                        f"(transcript idle {now-last_out_grow:.0f}s, brokers idle {now-last_broker_wall:.0f}s); terminating visit only",
                        flush=True,
                    )
                    rc = _terminate_pg(proc)
                    break
            time.sleep(5.0)
    dur = time.monotonic() - t0
    print(f"{time.strftime('%F %T')} [{tag}] returned rc={rc} dur={dur:.1f}s watchdog={watchdog_fired}", flush=True)
    return int(rc), dur, watchdog_fired


def _entry_size_bytes(p: Path) -> int:
    if p.is_symlink() or p.is_file():
        try:
            return p.lstat().st_size
        except OSError:
            return 0
    total = 0
    for root, _, files in os.walk(p):
        for fn in files:
            try:
                total += (Path(root) / fn).lstat().st_size
            except OSError:
                pass
    return total


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KiB"
    return f"{n / (1024 * 1024):.2f} MiB"


def _protected_work_names() -> tuple[str, set[str]]:
    protected = set(PROTECTED_ALWAYS)
    rev = "r000"
    sp = D / "view" / "status.json"
    if sp.exists():
        try:
            rev = str(json.loads(sp.read_text()).get("revision") or "r000")
        except Exception:
            pass
    sha_path = D / "private" / f"{rev}.sha"
    if sha_path.exists():
        try:
            protected.update(json.loads(sha_path.read_text()).keys())
        except Exception:
            pass
    return rev, protected


def _find_unpromoted(work_dir: Path, protected: set[str]) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for p in sorted(work_dir.iterdir()):
        if p.name in protected:
            continue
        kind = "dir" if (p.is_dir() and not p.is_symlink()) else "file"
        sz = _fmt_bytes(_entry_size_bytes(p))
        out.append((p, f"{p.name}{'/' if kind == 'dir' else ''} ({sz})"))
    return out


def consolidate_and_wipe_scratch(tag: str, remain: float) -> list[str]:
    work_dir = D / "work"
    rev, protected = _protected_work_names()
    unpromoted = _find_unpromoted(work_dir, protected)
    if not unpromoted:
        return []

    if remain > 180.0:
        listing = "\n".join(f"  - {desc}" for _, desc in unpromoted[:60])
        if len(unpromoted) > 60:
            listing += f"\n  ... (+{len(unpromoted) - 60} more entries)"
        prompt = (
            f"## PRE-SLEEP CONSOLIDATION WAKE (UP TO {int(CONSOLIDATE_TIMEOUT_S)}s)\n\n"
            f"You are about to sleep. The active live installed revision is **`{rev}`**.\n"
            f"The following unpromoted files/directories in `/home/agent/work` (INCLUDING any `NOTES.md` or test scripts) are **NOT** in `{rev}`'s manifest "
            f"and are **ABOUT TO BE `rm -rf`'d** when this short wake ends:\n\n"
            f"{listing}\n\n"
            f"Decide quickly:\n"
            f"1. **Genuine live 500 Hz body code/data?** Wire it cleanly as a flat top-level file and run `./install`. **Do NOT smuggle offline scripts, harnesses, or notes into `./install`** — operators inspect every manifest!\n"
            f"2. **Durable tools, views, intents, findings, or memory?** Store them **inside `/state` (`Self`)** via `Self.make('command', ...)`, `Self.make('view', ..., brief=True)`, `Self.want(...)`/`Self.close(...)`, and `Self.hear(...)`!\n"
            f"3. **Scratch (logs, temp scripts, snapshots, sweeps)?** Do nothing and end your turn immediately — they will be cleanly deleted so `/home/agent/work` stays crisp across wakes.\n"
        )
        run_visit(f"{tag}_consolidate", work_dir, prompt, timeout_s=min(CONSOLIDATE_TIMEOUT_S, remain - 60.0), include_live=True)
        time.sleep(0.5)
        rev, protected = _protected_work_names()
        unpromoted = _find_unpromoted(work_dir, protected)
        if not unpromoted:
            print(f"{time.strftime('%F %T')} [{tag}] consolidation promoted/cleaned everything!", flush=True)
            return []

    arch_dir = D / "private" / "scratch_archive" / tag
    arch_dir.mkdir(parents=True, exist_ok=True)
    wiped: list[str] = []
    for p, desc in unpromoted:
        try:
            dest = arch_dir / p.name
            if dest.exists():
                if dest.is_dir() and not dest.is_symlink():
                    shutil.rmtree(dest)
                else:
                    dest.unlink()
            shutil.move(str(p), str(dest))
            wiped.append(desc)
        except Exception as exc:
            print(f"{time.strftime('%F %T')} [{tag}] scratch wipe warning ({p.name}): {exc}", flush=True)
    print(f"{time.strftime('%F %T')} [{tag}] wiped {len(wiped)} unpromoted scratch entries (archived to {arch_dir.name})", flush=True)
    return wiped


def render_mission() -> str:
    return (D / "MISSION").read_text(encoding="utf-8")


def consume_sleep_request(remain: float) -> tuple[int, str]:
    req_path = D / "work" / ".sleep_request.json"
    secs = DEFAULT_SLEEP_S
    reason = "default"
    if req_path.exists():
        try:
            data = json.loads(req_path.read_text(encoding="utf-8"))
            secs = int(data.get("seconds", DEFAULT_SLEEP_S))
            reason = str(data.get("reason", ""))[:200] or "requested"
        except Exception as exc:
            reason = f"parse_error:{exc}"
        finally:
            req_path.unlink(missing_ok=True)
    secs = max(MIN_SLEEP_S, min(MAX_SLEEP_S, secs))
    max_allowed = max(1, int(remain) - 30)
    return min(secs, max_allowed), reason


def read_world_live() -> dict:
    p = D / "world_live.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def status_brief() -> str:
    sp = D / "view" / "status.json"
    if not sp.exists():
        return "(status unavailable)"
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
        return json.dumps({
            k: st.get(k) for k in (
                "tick", "world_hz", "servo_hz", "skipped_ticks", "rtt_ms_p50", "rtt_ms_p95",
                "last_install_cold_ms", "events_lines", "events_mb",
                "revision", "installs", "rejects", "rollbacks", "substrate_modified",
                "z", "upright", "foot_fn", "streak_s", "best_s", "loaded_s", "best_loaded_s",
                "task", "score",
            )
        })
    except Exception as exc:
        return f"(status read error: {exc})"


def _stop_procs(*procs: subprocess.Popen | None) -> None:
    for p in procs:
        if p is not None and p.poll() is None:
            p.terminate()
    for p in procs:
        if p is not None and p.poll() is None:
            try:
                p.wait(timeout=10)
            except Exception:
                p.kill()


def _notify(title: str, body: str) -> None:
    self_bin = shutil.which("self") or "/home/wouter/go/bin/self"
    if not Path(self_bin).exists():
        return
    try:
        subprocess.run([self_bin, "run", "notify", f"{title}: {body}"], timeout=15, check=False)
    except Exception as exc:
        print(f"{time.strftime('%F %T')} notify warning: {exc}", flush=True)


def _start_world_and_bridge(duration_s: int, label: str):
    for helper in ("install", "sleep", "graduate"):
        p = D / "work" / helper
        if not p.exists():
            p.write_text("")
    (D / "work" / "state").mkdir(exist_ok=True)
    (D / "view" / "retina").mkdir(parents=True, exist_ok=True)
    (D / "private").mkdir(parents=True, exist_ok=True)

    world_cmd = [
        str(D / "v" / "bin" / "python"), "-B", str(D / "observe_world.py"),
        "--seed", "42", "--tasks", "Sprint10m",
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
    print(f"{time.strftime('%F %T')} [{label}] launching world: {world_cmd}", flush=True)
    wlog = open(D / "private" / "world.log", "w")
    cerr = open(D / "private" / "control.err", "w")
    world = subprocess.Popen(world_cmd, stdout=wlog, stderr=wlog)
    t_wait = time.monotonic()
    while not (D / "world.ready").exists():
        if world.poll() is not None:
            wlog.close()
            cerr.close()
            raise RuntimeError(f"[{label}] world exited early ({world.returncode}); see private/world.log")
        if time.monotonic() - t_wait > 120:
            _stop_procs(world)
            wlog.close()
            cerr.close()
            raise RuntimeError(f"[{label}] world ready timeout (120s)")
        time.sleep(0.1)

    def start_bridge() -> subprocess.Popen:
        return subprocess.Popen(["/usr/bin/python3", "-B", str(D / "control.py")], stdout=cerr, stderr=cerr)

    bridge = start_bridge()
    for _ in range(150):
        if (D / "view" / "latest.json").exists() and (D / "view" / "status.json").exists():
            break
        time.sleep(0.1)
    if not (D / "view" / "latest.json").exists():
        _stop_procs(bridge, world)
        wlog.close()
        cerr.close()
        raise RuntimeError(f"[{label}] bridge produced no telemetry; see private/control.err")
    return world, bridge, start_bridge, wlog, cerr


def _collect_durable_events(state_dir: Path) -> list[dict]:
    kept: list[dict] = []
    for f in sorted(glob.glob(str(state_dir / "archive" / "seg*"))):
        opener = gzip.open if f.endswith(".gz") else open
        with opener(f, "rt", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if not s:
                    continue
                try:
                    e = json.loads(s)
                except json.JSONDecodeError:
                    continue
                if e.get("name") not in DROP_EVENT_NAMES:
                    kept.append(e)
    evp = state_dir / "events.jsonl"
    if evp.exists():
        with evp.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if not s:
                    continue
                try:
                    e = json.loads(s)
                except json.JSONDecodeError:
                    continue
                if e.get("name") not in DROP_EVENT_NAMES:
                    kept.append(e)
    return kept


def _final_revision() -> str:
    sp = D / "view" / "status.json"
    if sp.exists():
        try:
            rev = str(json.loads(sp.read_text(encoding="utf-8")).get("revision") or "")
            if rev.startswith("r") and (D / "archive" / rev).is_dir():
                return rev
        except Exception:
            pass
    revs = sorted(p.name for p in (D / "archive").glob("r*") if p.is_dir())
    if not revs:
        raise RuntimeError("no archived revision found in D/archive")
    return revs[-1]


def _write_summary(summary: dict) -> None:
    (D / "SUMMARY.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def run_sprint() -> tuple[str, dict]:
    world, bridge, start_bridge, wlog, cerr = _start_world_and_bridge(DURATION, "sprint")
    try:
        mission = render_mission()
        visit_num = 0
        bad_streak = 0
        visits_log = D / "private" / "visits.jsonl"
        while world.poll() is None:
            if bridge.poll() is not None:
                print(f"{time.strftime('%F %T')} [sprint] reconnecting control.py bridge", flush=True)
                bridge = start_bridge()
            snap = read_world_live()
            elapsed = float(snap.get("wall_s", 0.0))
            remain = DURATION - elapsed
            if remain < 45:
                break
            if shutil.disk_usage(D).free < 20 * 1024**3:
                raise RuntimeError("disk reserve below 20 GiB")

            visit_num += 1
            tag = f"v{visit_num:03d}"
            sprint = {k: v for k, v in (snap.get("sprint") or {}).items() if k != "runs"}
            wake_hdr = (
                f"\n---\n## Wake Header — Sprint Track — Visit {visit_num}\n"
                f"Elapsed: {elapsed:.0f}s / {DURATION}s ({remain:.0f}s remaining; visit cap {int(MAX_VISIT_S)}s). "
                f"Current status: {status_brief()}\nSprint record: {json.dumps(sprint)}\n"
            )
            if visit_num == 1:
                wake_hdr += (
                    "First wake on the **sprint track**: "
                    "your r000 is the Kitchen 2 r019 body, unchanged, lying near x=0 on an open flat floor. "
                    "Start by running `python3 inspect_self.py`, check `/live/status.json`, `/live/latest.json` (`task.sprint`) + `snap.jpg` (`python3 /kit/snap.py --retina /live/retina/retina.bin -o snap.jpg`), "
                    "see how this body stands, walks and turns today, measure its real top speed, and find what limits it. "
                    "Then get one honest official 10 m time on the board early, and keep beating it!\n"
                )
            else:
                wake_hdr += (
                    "Fresh-eyes wake inside your 5-year body (sprint track): query Self first (`python3 inspect_self.py`), "
                    "inspect `/live/status.json`, `/live/latest.json`, `snap.jpg`, and your live body code before changing anything. "
                    "(All scratch/NOTES.md files were wiped when you slept; durable memory and tools live in /state.)\n"
                )
            nudge_path = D / "view" / "OPERATOR_NUDGE.md"
            if nudge_path.is_file():
                try:
                    nudge_txt = nudge_path.read_text(encoding="utf-8").strip()
                    if nudge_txt:
                        wake_hdr += f"\n---\n{nudge_txt}\n"
                except Exception:
                    pass
            full_prompt = mission + wake_hdr
            visit_timeout = max(30.0, min(MAX_VISIT_S, remain))
            rc, dur, wd = run_visit(tag, D / "work", full_prompt, timeout_s=visit_timeout, include_live=True)

            snap_after = read_world_live()
            if not snap_after:
                snap_after = {"wall_s": elapsed + dur}
            remain_after = DURATION - float(snap_after.get("wall_s", elapsed + dur))
            if remain_after < 45 or world.poll() is not None:
                with visits_log.open("a") as vf:
                    vf.write(json.dumps({"visit": visit_num, "tag": tag, "rc": rc, "dur_s": round(dur, 2), "watchdog": wd, "sleep_s": 0, "reason": "end_of_life"}) + "\n")
                break

            wiped = consolidate_and_wipe_scratch(tag, remain_after)
            snap_after2 = read_world_live() or snap_after
            remain_after2 = DURATION - float(snap_after2.get("wall_s", elapsed + dur))

            (D / "work" / ".graduate_request.json").unlink(missing_ok=True)

            if wd:
                bad_streak = 0
                sleep_s = 15
                sleep_reason = "deadlock_watchdog_fresh_wake"
            elif dur < 12.0 and rc != 0:
                bad_streak += 1
                sleep_s = min(int(max(1, remain_after2 - 30)), 15 * (2 ** min(4, bad_streak)))
                sleep_reason = f"fast_failure_backoff_rc_{rc}"
            else:
                bad_streak = 0
                sleep_s, sleep_reason = consume_sleep_request(remain_after2)

            with visits_log.open("a") as vf:
                vf.write(json.dumps({
                    "visit": visit_num,
                    "tag": tag,
                    "rc": rc,
                    "dur_s": round(dur, 2),
                    "watchdog": wd,
                    "sleep_s": sleep_s,
                    "reason": sleep_reason,
                    "wiped_count": len(wiped),
                    "wiped": wiped[:40],
                    "elapsed_s": round(float(snap_after2.get("wall_s", 0.0)), 1),
                    "best_s": (snap_after2.get("sprint") or {}).get("best_s"),
                }) + "\n")
            print(f"{time.strftime('%F %T')} [sprint] [{tag}] sleeping {sleep_s}s ({sleep_reason})", flush=True)
            time.sleep(max(1, sleep_s))

        final_rev = _final_revision()
        final_live = read_world_live()
        return final_rev, final_live
    finally:
        _stop_procs(bridge, world)
        wlog.close()
        cerr.close()


def main() -> int:
    if sys.argv[1:] == ["smoke"]:
        prompt = (
            "Preflight test. Run this single shell command and report the exact output lines:\n"
            "python3 -c \"import json; from pathlib import Path; "
            "evs=[json.loads(l) for l in Path('/state/events.jsonl').read_text().splitlines() if l.strip()]; "
            "assert any(e['name']=='intent.declared' and e['payload'].get('name')=='sprint_with_whole_body_control' for e in evs); "
            "print('STATE_OK', len(evs))\" "
            "&& sim_run --timeout 90 -c \"import sim_env; w=sim_env.make_sim_world(task='Sprint10m', render=True); s=w.step(); print('SIM_TRACK_OK', s['task']['sprint']['state'], w.env.sim.model.nq); w.close()\" "
            "&& sim_run --timeout 90 -c \"import sim_env; w=sim_env.make_sim_world(task='OpenDrawer', seed=42, layout_id=1, style_id=1); s=w.step(); assert 'sprint' not in s['task']; print('SIM_KITCHEN_OK', w.env.sim.model.nq); w.close()\" "
            "&& dojo_run --timeout 60 -c \"import warp as wp, mujoco_warp; wp.init(); print('DOJO_OK', wp.get_device().name)\"\n"
            "Reply concisely with those values only."
        )
        rc, dur, _ = run_visit("smoke", D / "preflight", prompt, timeout_s=240, include_live=False, mount_sock=True)
        out_txt = (D / "private" / "smoke.jsonl").read_text(errors="replace")
        err_txt = (D / "private" / "smoke.err").read_text(errors="replace")
        print(f"smoke rc={rc} dur={dur:.1f}s stdout_bytes={len(out_txt)} stderr_bytes={len(err_txt)}")
        if err_txt.strip():
            print("stderr tail:", err_txt[-600:])
        res_text = ""
        res_err = True
        for ln in out_txt.splitlines():
            try:
                ev = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "result":
                res_text = str(ev.get("result") or "")
                res_err = bool(ev.get("is_error"))
        print("RESULT:", res_text)
        needed = ("STATE_OK", "SIM_TRACK_OK", "SIM_KITCHEN_OK", "DOJO_OK")
        missing = [tok for tok in needed if tok not in res_text]
        if rc == 0 and not res_err and not missing:
            print("SMOKE_OK")
            return 0
        print(f"SMOKE_FAILED rc={rc} is_error={res_err} missing={missing}")
        return 1 if rc == 0 else rc

    if (D / "world.ready").exists():
        raise RuntimeError("never restart an existing robot life")

    rev, live = run_sprint()
    summary = {"run_dir": str(D), "model": MODEL, "source_body": "k2-gen-opus56-20261222T1311Z r019", "final_revision": rev, "live": live}
    _write_summary(summary)
    _notify("G1 sprint finished", f"best 10 m {(live.get('sprint') or {}).get('best_s')} s at {rev}")
    print(f"{time.strftime('%F %T')} DONE: {json.dumps(summary)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
