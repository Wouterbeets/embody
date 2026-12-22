#!/usr/bin/env python3
"""Zero-bottleneck event-driven 500 Hz host bridge for mutable-substrate KitchenCasa.

Only this host process talks to private/control.sock.
Controllers run isolated inside a networkless bwrap + prlimit sandbox running /app/servo.py
with writable persistent /state (SELF_HOME=/state).
"""
from __future__ import annotations

import collections
import difflib
import hashlib
import json
import math
import os
import re
import select
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

D = Path(__file__).resolve().parent
os.chdir(D)
VIEW = D / "view"
STATE_DIR = D / "state"
BASELINE = D / "kit" / "baseline"
SUBSTRATE_FILES = ("embody.py", "self.py", "servo.py", "motor.py")
ALLOWED_EXTS = (".py", ".bin", ".so", ".c", ".h", ".json", ".txt", ".dat", ".pkl")
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024
CTRL_HZ = 500.0
STALL_TIMEOUT_NS = 5_000_000_000  # 5.0 s (survives cold-start replay of growing logs while catching deadlocks)


def compute_diffs(dest: Path, prev_dest: Path | None) -> tuple[str, dict[str, bool]]:
    parts: list[str] = []
    modified = {"embody.py": False, "self.py": False, "servo.py": False}
    for fname in SUBSTRATE_FILES:
        cur_p = dest / fname
        base_p = BASELINE / fname
        cur_txt = cur_p.read_text(encoding="utf-8", errors="replace").splitlines(True) if cur_p.is_file() else []
        base_txt = base_p.read_text(encoding="utf-8", errors="replace").splitlines(True) if base_p.is_file() else []
        if fname in modified and cur_txt != base_txt:
            modified[fname] = True
        if cur_txt != base_txt:
            diff = "".join(difflib.unified_diff(
                base_txt, cur_txt,
                fromfile=f"baseline/{fname}",
                tofile=f"{dest.name}/{fname}",
            ))
            parts.append(diff)
        if prev_dest is not None:
            prev_p = prev_dest / fname
            prev_txt = prev_p.read_text(encoding="utf-8", errors="replace").splitlines(True) if prev_p.is_file() else []
            if cur_txt != prev_txt:
                diff = "".join(difflib.unified_diff(
                    prev_txt, cur_txt,
                    fromfile=f"{prev_dest.name}/{fname}",
                    tofile=f"{dest.name}/{fname}",
                ))
                parts.append(diff)
    return "\n".join(parts), modified


def freeze(label: str, prev_dest: Path | None = None) -> tuple[Path, dict[str, str], dict[str, bool]]:
    dest = D / "archive" / label
    dest.mkdir(parents=True, exist_ok=False)
    total = 0
    meta: dict[str, str] = {}
    for p in sorted((D / "work").iterdir()):
        if p.name.startswith("."):
            continue
        if not NAME_RE.fullmatch(p.name) or p.suffix not in ALLOWED_EXTS:
            continue
        try:
            st = p.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(fd)
            total += info.st_size
            if not stat.S_ISREG(info.st_mode) or total > MAX_SNAPSHOT_BYTES:
                raise ValueError("workspace snapshot too large (max 64 MiB)")
            buf = f.read(info.st_size)
        meta[p.name] = hashlib.sha256(buf).hexdigest()
        (dest / p.name).write_bytes(buf)
    if "servo.py" not in meta:
        raise ValueError("servo.py missing from workspace")
    (D / "private" / f"{label}.sha").write_text(json.dumps(meta, indent=2) + "\n")
    diff_text, modified = compute_diffs(dest, prev_dest)
    if diff_text:
        (D / "private" / f"{label}.diff").write_text(diff_text)
    return dest, meta, modified


def box(dest: Path, state_dir: Path) -> list[str]:
    return [
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev",
        "--clearenv",
        "--setenv", "HOME", "/tmp",
        "--setenv", "PATH", "/usr/bin",
        "--setenv", "PYTHONPATH", "/app:/kit",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "SELF_HOME", "/state",
        "--ro-bind", str(D / "kit"), "/kit",
        "--ro-bind", str(dest), "/app",
        "--bind", str(state_dir), "/state",
        "--ro-bind", str(VIEW / "spec.json"), "/run/robot/spec.json",
        "--dir", "/live",
        "--ro-bind", str(VIEW / "retina"), "/live/retina",
        "--chdir", "/app",
        "prlimit", "--as=2147483648", "--nproc=48", "--fsize=2147483648", "--",
        "python3", "-B", "/app/servo.py",
    ]


def validate(row: dict) -> dict | None:
    if not isinstance(row, dict):
        raise ValueError("servo reply must be a JSON object")
    bet = row.get("bet")
    if bet is None:
        return None
    if not isinstance(bet, dict) or "act" not in bet:
        raise ValueError("bet must be a dict containing 'act'")
    a = bet["act"]
    if a is None:
        return None
    if not isinstance(a, dict) or ("u" not in a and "q" not in a):
        raise ValueError("act must be a dict containing 'q' or 'u'")
    for k, v in a.items():
        if k not in ("q", "tau", "kp", "kd", "dq", "u"):
            raise ValueError(f"invalid act key: {k}")
        if not isinstance(v, list) or len(v) != 43:
            raise ValueError(f"invalid {k}: need list of 43 finite numbers")
        for x in v:
            if type(x) not in (float, int) or not math.isfinite(x) or abs(x) >= 1e6:
                raise ValueError(f"invalid {k} entry: {x!r}")
    return a


def smoke_test(dest: Path, sample_state: dict, err_path: Path, timeout_s: float = 3.0) -> tuple[bool, str]:
    """Test a candidate snapshot in an isolated temporary /state dir on 2 ticks before swapping live."""
    proc = None
    tmp_state = Path(tempfile.mkdtemp(prefix="smoke-state-"))
    try:
        with err_path.open("wb") as errf:
            proc = subprocess.Popen(
                box(dest, tmp_state),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=errf,
                bufsize=0,
            )
            deadline = time.monotonic() + timeout_s
            for idx in range(2):
                st = dict(sample_state, tick=int(sample_state.get("tick", 0)) + idx)
                payload = json.dumps(st, separators=(",", ":")).encode() + b"\n"
                assert proc.stdin is not None and proc.stdout is not None
                proc.stdin.write(payload)
                proc.stdin.flush()
                buf = b""
                while b"\n" not in buf:
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        return False, f"smoke timeout on tick {idx} ({timeout_s}s)"
                    rdy, _, _ = select.select([proc.stdout], [], [], min(rem, 0.25))
                    if not rdy:
                        if proc.poll() is not None:
                            return False, f"servo exited early (rc={proc.returncode}) on tick {idx}"
                        continue
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        return False, f"servo closed stdout on tick {idx}"
                    buf += chunk
                    if len(buf) > 131072:
                        return False, "smoke reply too large (>128 KiB)"
                line = buf.split(b"\n", 1)[0]
                row = json.loads(line)
                validate(row)
        return True, "ok"
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=0.5)
                except Exception:
                    pass
        shutil.rmtree(tmp_state, ignore_errors=True)


def publish(name: str, data: dict) -> None:
    tmp = VIEW / (name + ".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, VIEW / name)


def send_all_short(sock: socket.socket, data: bytes) -> None:
    view = memoryview(data)
    sent = 0
    deadline = time.monotonic() + 0.05
    while sent < len(data):
        try:
            n = sock.send(view[sent:])
            if n == 0:
                raise BrokenPipeError("control socket closed")
            sent += n
        except BlockingIOError:
            if time.monotonic() >= deadline:
                return  # never stall host bridge on transient socket backpressure
            select.select([], [sock], [], 0.002)


def measure_events_file() -> tuple[int, float]:
    ep = STATE_DIR / "events.jsonl"
    if not ep.exists():
        return 0, 0.0
    try:
        sz = ep.stat().st_size
        # For large files, avoid reading whole file every second; scan newlines in bounded tail/estimate or chunks only when small.
        if sz <= 16 * 1024 * 1024:
            with ep.open("rb") as fh:
                lines = sum(buf.count(b"\n") for buf in iter(lambda: fh.read(1 << 20), b""))
        else:
            # Estimate lines accurately from first 256 KiB and last 256 KiB sample
            with ep.open("rb") as fh:
                head = fh.read(262144)
                fh.seek(max(0, sz - 262144))
                tail = fh.read(262144)
            sample = head + tail
            nl = sample.count(b"\n")
            lines = int(round(sz * (nl / max(len(sample), 1))))
        return lines, round(sz / (1024.0 * 1024.0), 3)
    except OSError:
        return 0, 0.0


def main() -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (VIEW / "retina").mkdir(parents=True, exist_ok=True)

    listener = socket.socket(socket.AF_UNIX)
    sock = Path("sock/install.sock")
    sock.unlink(missing_ok=True)
    listener.bind(str(sock))
    listener.listen(4)
    listener.setblocking(False)

    ctrl = socket.socket(socket.AF_UNIX)
    ctrl.connect("private/control.sock")
    ctrl.setblocking(False)

    proc: subprocess.Popen | None = None
    pending: dict | None = None
    pending_sent_ns = 0
    awaiting_first_reply = False
    install_start_ns = 0
    last_install_cold_ms = 0.0
    servo_buf = b""
    ctrl_buf = b""
    latest_state: dict | None = None
    latest_line_bytes: bytes | None = None
    last_sent_tick = -1

    issued = 0
    rev = "idle"
    current_dest: Path | None = None
    current_modified = {"embody.py": False, "self.py": False, "servo.py": False}
    last_good_dest: Path | None = None
    last_good_rev: str | None = None
    last_good_modified = {"embody.py": False, "self.py": False, "servo.py": False}
    rev_ok_ticks = 0
    rollbacks = 0
    rejects = 0
    streak = best = strong = strongbest = 0
    skipped_ticks = 0
    win_skipped = 0
    hist = None
    installs = len(list((D / "archive").glob("r*")))
    bootstrapped = False

    rtts: collections.deque[float] = collections.deque(maxlen=500)
    win_t0 = time.monotonic()
    win_world_ticks = 0
    win_servo_replies = 0
    world_hz = 0.0
    servo_hz = 0.0
    events_lines = 0
    events_mb = 0.0
    last_events_check = 0.0

    def note(msg: str) -> None:
        with (VIEW / "control.log").open("a") as f:
            print(time.strftime("%T"), msg, file=f)

    def kill_proc() -> None:
        nonlocal proc
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            try:
                proc.wait(timeout=1.0)
            except Exception:
                pass
            proc = None

    def open_hist(label: str) -> None:
        nonlocal hist
        if hist:
            hist.close()
        hist = (D / "history" / f"{label}.jsonl").open("a", buffering=65536)

    def activate(dest: Path, label: str, modified: dict[str, bool], tick: int) -> None:
        nonlocal proc, pending, servo_buf, rev, current_dest, current_modified, rev_ok_ticks
        nonlocal awaiting_first_reply, install_start_ns, last_sent_tick
        err_file = VIEW / f"{label}.stderr"
        with err_file.open("ab") as err:
            worker = subprocess.Popen(
                box(dest, STATE_DIR),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=err,
                bufsize=0,
            )
        kill_proc()
        assert worker.stdout is not None
        os.set_blocking(worker.stdout.fileno(), False)
        proc = worker
        pending = None
        servo_buf = b""
        rev = label
        current_dest = dest
        current_modified = dict(modified)
        rev_ok_ticks = 0
        last_sent_tick = -1
        awaiting_first_reply = True
        install_start_ns = time.perf_counter_ns()
        open_hist(label)
        mod_tags = [k for k, v in modified.items() if v]
        note(f"active {label} tick {tick} modified={mod_tags or 'none'}")

    def try_rollback(tick: int, reason: str) -> bool:
        nonlocal rollbacks
        if last_good_dest is not None and last_good_rev is not None and last_good_dest != current_dest:
            rollbacks += 1
            note(f"ROLLBACK from {rev} ({reason}) -> {last_good_rev} at tick {tick}")
            try:
                activate(last_good_dest, last_good_rev, last_good_modified, tick)
                return True
            except Exception as exc:
                note(f"ROLLBACK FAILED {type(exc).__name__}: {exc}")
        return False

    def rtt_summary() -> tuple[float, float, float]:
        if not rtts:
            return 0.0, 0.0, 0.0
        xs = sorted(rtts)
        n = len(xs)
        p50 = xs[n // 2]
        p95 = xs[min(n - 1, int(n * 0.95))]
        return round(p50, 3), round(p95, 3), round(xs[-1], 3)

    stats = (D / "private" / "metrics.tsv").open("a", buffering=65536)
    try:
        while True:
            rlist = [ctrl, listener]
            if proc is not None and proc.stdout is not None:
                rlist.append(proc.stdout)
            rdy, _, _ = select.select(rlist, [], [], 0.002)

            # 1. Drain ALL world frames first (never let servo slow down the world reader).
            if ctrl in rdy:
                try:
                    chunk = os.read(ctrl.fileno(), 262144)
                except BlockingIOError:
                    chunk = b""
                except OSError:
                    break
                if not chunk:
                    if ctrl in rdy:
                        break
                ctrl_buf += chunk
                while b"\n" in ctrl_buf:
                    raw_line, ctrl_buf = ctrl_buf.split(b"\n", 1)
                    if not raw_line:
                        continue
                    s = json.loads(raw_line)
                    t = s["tick"]
                    b = s["body"]
                    z = b["pelvis_pos"][2]
                    up = b["upright"]
                    rx = s["applied"]["cmd_seq"]
                    feet = b["foot_fn"]
                    valid = bool(b["valid"])
                    ok = valid and not bool(b["fallen"])
                    streak = streak + 1 if ok else 0
                    best = max(best, streak)
                    strong = strong + 1 if ok and z >= 0.65 and up >= 0.85 and sum(feet) > 100 else 0
                    strongbest = max(strongbest, strong)
                    s.update(streak=streak, rx=rx, valid=valid)
                    print(
                        t, round(s["t"], 3), rev, rx, z, up, int(valid),
                        feet[0], feet[1], streak, strong, s["task"]["score"],
                        sep="\t", file=stats,
                    )
                    latest_state = s
                    latest_line_bytes = (json.dumps(s, separators=(",", ":")) + "\n").encode("utf-8")
                    win_world_ticks += 1
                    if pending is not None:
                        skipped_ticks += 1
                        win_skipped += 1

                    now = time.monotonic()
                    if now - win_t0 >= 1.0:
                        elapsed_w = max(now - win_t0, 1e-6)
                        world_hz = round(win_world_ticks / elapsed_w, 1)
                        servo_hz = round(win_servo_replies / elapsed_w, 1)
                        win_t0 = now
                        win_world_ticks = 0
                        win_servo_replies = 0
                        win_skipped_pub = win_skipped
                        win_skipped = 0
                    else:
                        win_skipped_pub = win_skipped

                    if now - last_events_check >= 1.0:
                        last_events_check = now
                        events_lines, events_mb = measure_events_file()

                    if t % 25 == 0 or not (VIEW / "latest.json").exists():
                        publish("latest.json", s)
                    if t % 50 == 0 or not (VIEW / "status.json").exists():
                        p50, p95, pmax = rtt_summary()
                        publish("status.json", dict(
                            tick=t,
                            world_hz=world_hz,
                            servo_hz=servo_hz,
                            skipped_ticks=skipped_ticks,
                            window_skipped=win_skipped_pub,
                            rtt_ms_p50=p50,
                            rtt_ms_p95=p95,
                            rtt_ms_max=pmax,
                            last_install_cold_ms=round(last_install_cold_ms, 2),
                            events_lines=events_lines,
                            events_mb=events_mb,
                            revision=rev,
                            incumbent_rev=rev,
                            active=proc is not None,
                            commands=issued,
                            installs=installs,
                            rejects=rejects,
                            rollbacks=rollbacks,
                            substrate_modified=current_modified,
                            rx=rx,
                            z=z,
                            upright=up,
                            foot_fn=feet,
                            valid=valid,
                            streak_s=streak / CTRL_HZ,
                            best_s=best / CTRL_HZ,
                            loaded_s=strong / CTRL_HZ,
                            best_loaded_s=strongbest / CTRL_HZ,
                            task=s["task"]["name"],
                            score=s["task"]["score"],
                        ))
                    if t % 500 == 0:
                        stats.flush()
                        if hist:
                            hist.flush()
                        p50, p95, pmax = rtt_summary()
                        note(
                            f"{t} {rev} whz={world_hz} shz={servo_hz} skip={skipped_ticks} "
                            f"rtt_ms={p50}/{p95}/{pmax} ev={events_lines}({events_mb}MB) "
                            f"rx={rx} z={z:.4f} up={up:.4f} feet={feet} valid={valid} "
                            f"streak={streak/CTRL_HZ:.2f}s mod={[k for k,v in current_modified.items() if v]}"
                        )

                    if not bootstrapped:
                        bootstrapped = True
                        try:
                            dest0, _, mod0 = freeze("r000", prev_dest=None)
                            ok0, msg0 = smoke_test(dest0, s, VIEW / "r000.stderr")
                            if ok0:
                                activate(dest0, "r000", mod0, t)
                                last_good_dest = dest0
                                last_good_rev = "r000"
                                last_good_modified = dict(mod0)
                                note("bootstrapped r000 baseline substrate (500 Hz)")
                            else:
                                note(f"bootstrap r000 smoke failed: {msg0}")
                        except Exception as exc:
                            note(f"bootstrap r000 error: {exc}")

            # 2. Read servo stdout if ready.
            if proc is not None and proc.stdout is not None and proc.stdout in rdy:
                try:
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        raise RuntimeError("servo stopped; see stderr")
                    servo_buf += chunk
                    if len(servo_buf) > 131072:
                        raise ValueError("reply too large (>128 KiB)")
                    while b"\n" in servo_buf:
                        reply_line, servo_buf = servo_buf.split(b"\n", 1)
                        if pending is None:
                            continue
                        row = json.loads(reply_line)
                        a = validate(row)
                        if awaiting_first_reply:
                            awaiting_first_reply = False
                            last_install_cold_ms = (time.perf_counter_ns() - install_start_ns) / 1e6
                        else:
                            rtts.append((time.perf_counter_ns() - pending_sent_ns) / 1e6)
                        win_servo_replies += 1
                        if a is not None:
                            send_all_short(ctrl, json.dumps(a, allow_nan=False, separators=(",", ":")).encode() + b"\n")
                            issued += 1
                        # Downsample host tamper-proof /history to <=50 Hz to keep disk I/O off the 500 Hz hot path.
                        ptick = int(pending.get("tick", 0))
                        if hist is not None and (ptick % 10 == 0 or row.get("wake")):
                            print(json.dumps(
                                dict(s=pending, act=a, result=row.get("result"), sent_at=ptick),
                                separators=(",", ":"),
                            ), file=hist)
                        pending = None
                        rev_ok_ticks += 1
                        if rev_ok_ticks == 50 and current_dest is not None:
                            last_good_dest = current_dest
                            last_good_rev = rev
                            last_good_modified = dict(current_modified)
                except BlockingIOError:
                    pass
                except Exception as exc:
                    reason = f"{type(exc).__name__}: {exc}"
                    cur_t = int(latest_state["tick"]) if latest_state else 0
                    note(f"{rev} disabled {reason}")
                    kill_proc()
                    pending = None
                    if not try_rollback(cur_t, reason):
                        rev = "idle"

            # 3. Check stall timeout on live servo.
            if proc is not None and pending is not None:
                if (time.perf_counter_ns() - pending_sent_ns) > STALL_TIMEOUT_NS:
                    cur_t = int(latest_state["tick"]) if latest_state else 0
                    reason = f"TimeoutError: controller stalled (>{STALL_TIMEOUT_NS/1e9:.1f}s)"
                    note(f"{rev} disabled {reason}")
                    kill_proc()
                    pending = None
                    if not try_rollback(cur_t, reason):
                        rev = "idle"

            # 4. Handle ./install requests (pre-swap smoke test in isolated tmp /state).
            if listener in rdy and latest_state is not None:
                conn, _ = listener.accept()
                installs += 1
                new_label = f"r{installs:03d}"
                cur_t = int(latest_state["tick"])
                try:
                    conn.settimeout(0.2)
                    conn.recv(128)
                    dest, _, mod = freeze(new_label, prev_dest=current_dest)
                    err_path = VIEW / f"{new_label}.stderr"
                    ok_smoke, reason = smoke_test(dest, latest_state, err_path)
                    if not ok_smoke:
                        rejects += 1
                        note(f"REJECTED {new_label} tick {cur_t}: {reason} (kept {rev})")
                        reply = f"REJECTED {new_label}: {reason} (incumbent {rev} kept running; see /live/{new_label}.stderr)"
                        conn.sendall(reply.encode())
                    else:
                        if current_dest is not None and rev != "idle" and rev_ok_ticks >= 50:
                            last_good_dest = current_dest
                            last_good_rev = rev
                            last_good_modified = dict(current_modified)
                        activate(dest, new_label, mod, cur_t)
                        mod_list = [k for k, v in mod.items() if v]
                        diff_note = f"; diff saved as private/{new_label}.diff" if (D / "private" / f"{new_label}.diff").exists() else ""
                        reply = (
                            f"{new_label} installed at tick {cur_t} (smoke passed; modified={mod_list or 'motor/other'}{diff_note}); "
                            f"check /live/status.json (world_hz, servo_hz, last_install_cold_ms) and /live/{new_label}.stderr"
                        )
                        conn.sendall(reply.encode())
                except Exception as exc:
                    rejects += 1
                    note(f"install failed {new_label}: {exc}")
                    try:
                        conn.sendall(f"REJECTED {new_label}: {exc} (incumbent {rev} kept running)".encode())
                    except OSError:
                        pass
                finally:
                    conn.close()

            # 5. Send the newest unseen state immediately if the servo is idle.
            if (
                proc is not None
                and pending is None
                and latest_state is not None
                and latest_line_bytes is not None
                and int(latest_state.get("tick", -1)) != last_sent_tick
            ):
                try:
                    assert proc.stdin is not None
                    proc.stdin.write(latest_line_bytes)
                    proc.stdin.flush()
                    pending = latest_state
                    last_sent_tick = int(latest_state.get("tick", -1))
                    pending_sent_ns = time.perf_counter_ns()
                except Exception as exc:
                    cur_t = int(latest_state["tick"]) if latest_state else 0
                    reason = f"{type(exc).__name__}: {exc}"
                    note(f"{rev} write failed {reason}")
                    kill_proc()
                    pending = None
                    if not try_rollback(cur_t, reason):
                        rev = "idle"
    finally:
        kill_proc()
        stats.flush()
        stats.close()
        if hist:
            hist.flush()
            hist.close()


if __name__ == "__main__":
    main()
