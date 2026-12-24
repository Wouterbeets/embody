#!/usr/bin/env python3
"""OOM-safe host broker for isolated 500 Hz CPU RoboCasa + EGL rollouts (MAX_WORKERS=2 + RAM guard)."""
from __future__ import annotations

import json
import os
import posixpath
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

D = Path(__file__).resolve().parent
SOCK_PATH = D / "sock" / "sim.sock"
LOG_PATH = D / "private" / "sim_broker.jsonl"
MAX_WORKERS = 2
MIN_FREE_MB = 6144
MAX_REQ_BYTES = 1024 * 1024
MAX_IO_BYTES = 256 * 1024
MIN_TIMEOUT = 5.0
MAX_TIMEOUT = 600.0
DEFAULT_TIMEOUT = 180.0

VENV_PY = "/home/wouter/embody/bench/robocasa/.venv/bin/python"
UV_PY_DIR = "/home/wouter/.local/share/uv/python"
VENV_DIR = "/home/wouter/embody/bench/robocasa/.venv"
REPOS_DIR = "/home/wouter/embody/bench/robocasa/repos"
SIM_WORLD_DIR = "/home/wouter/embody-hand-lab/bench/robocasa"

NVIDIA_DEVS = (
    "/dev/nvidia0",
    "/dev/nvidiactl",
    "/dev/nvidia-uvm",
    "/dev/nvidia-uvm-tools",
    "/dev/nvidia-modeset",
    "/dev/nvidia-caps",
)

SEM = threading.Semaphore(MAX_WORKERS)
LOG_LOCK = threading.Lock()


def _mem_avail_mb() -> int:
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 16384


def _wait_ram(deadline: float) -> bool:
    while time.monotonic() < deadline:
        if _mem_avail_mb() >= MIN_FREE_MB:
            return True
        time.sleep(1.5)
    return _mem_avail_mb() >= MIN_FREE_MB


def _log(entry: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_LOCK, LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")


def _slot_work(slot: int | None) -> Path:
    if slot is None or slot == -1:
        return D / "work"
    if not isinstance(slot, int) or not (0 <= slot < 4):
        raise ValueError(f"invalid slot {slot!r}")
    p = D / "slots" / f"slot-{slot}"
    if not p.is_dir():
        raise ValueError(f"slot directory missing: {p}")
    return p


def _resolve_script(raw: str) -> str:
    if not raw or "\x00" in raw:
        raise ValueError("invalid script path")
    p = raw if raw.startswith("/") else posixpath.join("/home/agent/work", raw)
    norm = posixpath.normpath(p)
    if norm != "/home/agent/work" and not norm.startswith("/home/agent/work/"):
        raise ValueError(f"script must live under /home/agent/work (got {raw!r})")
    return norm


def _bwrap_cmd(work_dir: Path, py_args: list[str]) -> list[str]:
    cmd = [
        "nice", "-n", "12",
        "bwrap", "--unshare-all", "--die-with-parent",
        "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/bin", "/sbin",
        "--symlink", "usr/lib", "/lib",
        "--symlink", "usr/lib", "/lib64",
        "--ro-bind", "/etc", "/etc",
        "--ro-bind", "/sys", "/sys",
        "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp",
        "--tmpfs", "/home", "--dir", "/home/agent",
    ]
    for dev in NVIDIA_DEVS:
        if os.path.exists(dev):
            cmd += ["--dev-bind", dev, dev]
    dojo_src = str((D / "dojo_rig").resolve())
    cmd += [
        "--ro-bind", UV_PY_DIR, UV_PY_DIR,
        "--ro-bind", VENV_DIR, VENV_DIR,
        "--overlay-src", REPOS_DIR, "--tmp-overlay", REPOS_DIR,
        "--ro-bind", SIM_WORLD_DIR, "/opt/sim/robocasa",
        "--ro-bind", str(D / "kit"), "/kit",
        "--ro-bind", str(D / "lessons"), "/lessons",
        "--ro-bind", dojo_src, "/dojo",
        "--ro-bind", str(D / "view"), "/live",
        "--ro-bind", str(D / "history"), "/history",
        "--ro-bind", str(D / "state"), "/state",
        "--bind", str(D / "state/inbox"), "/state/inbox",
        "--bind", str(D / "board"), "/board",
        "--bind", str(work_dir), "/home/agent/work",
        "--chdir", "/home/agent/work",
        "--clearenv",
        "--setenv", "HOME", "/home/agent",
        "--setenv", "SELF_HOME", "/state",
        "--setenv", "PATH", "/usr/local/bin:/usr/bin",
        "--setenv", "PYTHONPATH", "/home/agent/work:/kit:/opt/sim/robocasa",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
        "--setenv", "MUJOCO_GL", "egl",
        "--setenv", "OMP_NUM_THREADS", "1",
        "--setenv", "OPENBLAS_NUM_THREADS", "1",
        "--setenv", "MKL_NUM_THREADS", "1",
        "--", VENV_PY, "-B", *py_args,
    ]
    return cmd


def _trunc(data: bytes) -> str:
    if len(data) > MAX_IO_BYTES:
        data = b"...[truncated]...\n" + data[-MAX_IO_BYTES:]
    return data.decode("utf-8", errors="replace")


def _send(conn: socket.socket, obj: dict) -> None:
    try:
        conn.sendall((json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8"))
    except OSError:
        pass


def _handle(conn: socket.socket) -> None:
    label = "unknown"
    slot = None
    try:
        conn.settimeout(10.0)
        buf = b""
        while b"\n" not in buf and len(buf) < MAX_REQ_BYTES:
            chunk = conn.recv(65536)
            if not chunk:
                break
            buf += chunk
        if not buf:
            return
        req = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
        slot = req.get("slot")
        work_dir = _slot_work(slot)
        timeout = max(MIN_TIMEOUT, min(MAX_TIMEOUT, float(req.get("timeout", DEFAULT_TIMEOUT))))
        args = req.get("args") or []
        if req.get("code") is not None:
            py_args = ["-c", str(req["code"]), *args]
            label = "-c"
        elif req.get("script") is not None:
            sc = _resolve_script(str(req["script"]))
            py_args = [sc, *args]
            label = sc
        else:
            raise ValueError("must supply code or script")

        with SEM:
            if not _wait_ram(time.monotonic() + 60.0):
                raise RuntimeError(f"host RAM guard (<{MIN_FREE_MB} MiB free)")
            t_run = time.monotonic()
            proc = subprocess.Popen(
                _bwrap_cmd(work_dir, py_args),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            try:
                out, err = proc.communicate(timeout=timeout)
                rc = int(proc.returncode)
                timed_out = False
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                out, err = proc.communicate()
                err += f"\n[sim_broker] timed out after {timeout:.1f}s\n".encode()
                rc = 124
                timed_out = True
        dur = round(time.monotonic() - t_run, 2)
        _log({"ts": time.time(), "slot": slot, "label": label, "rc": rc, "dur_s": dur, "timeout": timed_out})
        _send(conn, {"stdout": _trunc(out), "stderr": _trunc(err), "rc": rc})
    except Exception as exc:
        _log({"ts": time.time(), "slot": slot, "label": label, "err": str(exc)})
        _send(conn, {"stdout": "", "stderr": f"[sim_broker] error: {exc}\n", "rc": 2})
    finally:
        conn.close()


def main() -> None:
    SOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOCK_PATH.unlink(missing_ok=True)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK_PATH))
    os.chmod(SOCK_PATH, 0o660)
    srv.listen(32)

    def _stop(*_):
        SOCK_PATH.unlink(missing_ok=True)
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    print(f"[sim_broker] listening on {SOCK_PATH} (MAX_WORKERS={MAX_WORKERS}, MIN_FREE_MB={MIN_FREE_MB})", flush=True)
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=_handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
