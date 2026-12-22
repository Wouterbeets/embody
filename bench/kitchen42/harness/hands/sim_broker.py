#!/usr/bin/env python3
"""Host broker allowing parallel isolated 500 Hz RoboCasa simulator rollouts (K2-Gen + EGL).

Listens on D/sock/sim.sock (mounted read-only at /run/robot inside the agent sandbox).
Each request spawns a networkless nice-10 bwrap worker with an ephemeral tmp-overlay
over robocasa/repos and NVIDIA EGL device bindings so render=True works safely across
Kitchen 1 and Kitchen 2 without touching the live 500 Hz world or live servo /state.
"""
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
INHERIT_DIR = Path("/home/wouter/.local/state/embody-primitives/accounts/kitchen42-500hz-gen2-20261221")
SRC_ATEAM = Path("/home/wouter/.local/state/embody-primitives/k42-500hz-opus56-20261222T0012Z/view/ateam")
SOCK_PATH = D / "sock" / "sim.sock"
LOG_PATH = D / "private" / "sim_broker.jsonl"
MAX_WORKERS = 2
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


def _log_entry(entry: dict) -> None:
    with LOG_LOCK, LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")


def _resolve_script(raw: str) -> str:
    if not raw or "\x00" in raw:
        raise ValueError("invalid script path")
    p = raw if raw.startswith("/") else posixpath.join("/home/agent/work", raw)
    norm = posixpath.normpath(p)
    if norm != "/home/agent/work" and not norm.startswith("/home/agent/work/"):
        raise ValueError(f"script must live under /home/agent/work (got {raw!r})")
    return norm


def _bwrap_worker_cmd(py_args: list[str]) -> list[str]:
    cmd = [
        "nice", "-n", "10",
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
    view_src = str((D / "view").resolve())
    cmd += [
        "--ro-bind", UV_PY_DIR, UV_PY_DIR,
        "--ro-bind", VENV_DIR, VENV_DIR,
        "--overlay-src", REPOS_DIR, "--tmp-overlay", REPOS_DIR,
        "--ro-bind", SIM_WORLD_DIR, "/opt/sim/robocasa",
        "--ro-bind", str(D / "kit"), "/kit",
        "--ro-bind", dojo_src, "/dojo",
        "--ro-bind", str(INHERIT_DIR), "/inherit",
        "--ro-bind", view_src, "/live",
    ]
    if SRC_ATEAM.is_dir():
        cmd += ["--ro-bind", str(SRC_ATEAM), "/live/ateam"]
    cmd += [
        "--ro-bind", str(D / "history"), "/history",
        "--ro-bind", str(D / "state"), "/state",
        "--bind", str(D / "work"), "/home/agent/work",
        "--chdir", "/home/agent/work",
        "--clearenv",
        "--setenv", "HOME", "/home/agent",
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


def _truncate_tail(data: bytes) -> str:
    if len(data) > MAX_IO_BYTES:
        data = b"...[truncated]...\n" + data[-MAX_IO_BYTES:]
    return data.decode("utf-8", errors="replace")


def _send_reply(conn: socket.socket, obj: dict) -> None:
    try:
        conn.sendall((json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8"))
    except OSError:
        pass


def _handle(conn: socket.socket) -> None:
    t_req = time.monotonic()
    label = "unknown"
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
        if not isinstance(req, dict):
            raise ValueError("request must be a JSON object")

        raw_timeout = req.get("timeout", DEFAULT_TIMEOUT)
        timeout = max(MIN_TIMEOUT, min(MAX_TIMEOUT, float(raw_timeout)))
        args = req.get("args") or []
        if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
            raise ValueError("args must be a list of strings")

        if "code" in req and req["code"] is not None:
            code = req["code"]
            if not isinstance(code, str):
                raise ValueError("code must be a string")
            py_args = ["-c", code, *args]
            label = f"inline:{len(code)}b"
        elif "script" in req and req["script"] is not None:
            script = _resolve_script(str(req["script"]))
            py_args = [script, *args]
            label = script
        else:
            raise ValueError("request must specify 'code' or 'script'")

        acquired = SEM.acquire(timeout=300.0)
        if not acquired:
            _send_reply(conn, {"rc": 124, "dur_s": round(time.monotonic() - t_req, 2), "stdout": "", "stderr": "sim_broker: queue wait timeout (300s)\n"})
            return
        try:
            t0 = time.monotonic()
            proc = subprocess.Popen(
                _bwrap_worker_cmd(py_args),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
            try:
                out_b, err_b = proc.communicate(timeout=timeout)
                rc = int(proc.returncode or 0)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    out_b, err_b = proc.communicate(timeout=5.0)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    out_b, err_b = proc.communicate()
                err_b = (err_b or b"") + f"\nsim_broker: timeout after {timeout:.1f}s\n".encode()
                rc = 124
            dur = round(time.monotonic() - t0, 2)
        finally:
            SEM.release()

        _log_entry({"ts": round(time.time(), 2), "job": label, "rc": rc, "dur_s": dur})
        conn.settimeout(30.0)
        _send_reply(conn, {
            "rc": rc,
            "dur_s": dur,
            "stdout": _truncate_tail(out_b or b""),
            "stderr": _truncate_tail(err_b or b""),
        })
    except Exception as exc:
        _log_entry({"ts": round(time.time(), 2), "job": label, "rc": 2, "err": str(exc)[:300]})
        _send_reply(conn, {"rc": 2, "dur_s": round(time.monotonic() - t_req, 2), "stdout": "", "stderr": f"sim_broker error: {exc}\n"})
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main() -> int:
    SOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOCK_PATH.unlink(missing_ok=True)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    os.chdir(D)
    srv.bind("sock/sim.sock")
    os.chmod(SOCK_PATH, 0o666)
    srv.listen(64)
    print(f"{time.strftime('%F %T')} sim_broker (K2-Gen + EGL) listening on {SOCK_PATH} (max_workers={MAX_WORKERS}, inherit={INHERIT_DIR})", flush=True)

    def _stop(_sig, _frame):
        try:
            srv.close()
        except OSError:
            pass
        SOCK_PATH.unlink(missing_ok=True)
        sys.exit(0)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    while True:
        try:
            conn, _ = srv.accept()
        except OSError:
            break
        threading.Thread(target=_handle, args=(conn,), daemon=True).start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
