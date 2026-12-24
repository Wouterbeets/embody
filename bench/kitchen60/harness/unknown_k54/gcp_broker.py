#!/usr/bin/env python3
"""Dynamic GCP Spot CPU compute broker for fresh60 parallel rollouts & searches.

Uses gcloud configured via GCP_ACCOUNT / GCP_PROJECT environment variables.
Hard €100.00 estimated budget guard, max 24 vCPUs across pool (safe under 32 global quota),
strictly tagged with label managed-by=fresh60-gcp so we never touch existing VMs,
warm Spot VM reuse with 15-min idle auto-reaping, and guaranteed cleanup on SIGTERM.
"""
from __future__ import annotations

import json
import os
import posixpath
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

D = Path(__file__).resolve().parent
SOCK_PATH = D / "sock" / "gcp.sock"
LOG_PATH = D / "private" / "gcp_broker.jsonl"
SPEND_PATH = D / "private" / "gcp_spend.json"

GCLOUD = os.environ.get("GCLOUD_BIN") or shutil.which("gcloud") or "gcloud"
ACCOUNT = os.environ.get("GCP_ACCOUNT", "")
PROJECT = os.environ.get("GCP_PROJECT", "")
SSH_KEY = Path.home() / ".ssh" / "google_compute_engine"
SSH_PUB = Path.home() / ".ssh" / "google_compute_engine.pub"
SSH_USER = "fresh60"

ZONES = ("europe-west4-a", "europe-west4-b", "europe-west1-b", "us-central1-c")
MACHINE_FAMILIES = {
    8: ("c2d-standard-8", "n2-standard-8", "e2-standard-8"),
    16: ("c2d-standard-16", "n2-standard-16", "e2-standard-16"),
}
# Conservative Spot EUR/vCPU-hour estimate (actual Spot c2d/n2 is ~€0.008–0.012/vCPU-hr)
EUR_PER_VCPU_HR = 0.015
BUDGET_EUR = 100.0
SOFT_STOP_EUR = 95.0
MAX_POOL_VCPUS = 24
IDLE_TTL_S = 900.0  # Auto-delete idle VMs after 15 min
LABEL_KEY = "managed-by"
LABEL_VAL = "fresh60-gcp"
MAX_REQ_BYTES = 1024 * 1024
MAX_IO_BYTES = 256 * 1024

LOCK = threading.Lock()
VMS: dict[str, dict] = {}  # name -> {zone, cpus, ip, created, last_used, busy, ready_robocasa, lock}
STOPPING = False


def _log(entry: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, separators=(",", ":")) + "\n")


def _load_spend() -> dict:
    try:
        return json.loads(SPEND_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"spent_eur": 0.0, "vm_hours": 0.0, "jobs": 0, "updated": time.time()}


def _save_spend(data: dict) -> None:
    data["updated"] = time.time()
    tmp = SPEND_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, SPEND_PATH)


def _accrue_spend(vm: dict, until: float | None = None) -> float:
    now = until or time.time()
    dt_hr = max(0.0, (now - vm["billed_at"]) / 3600.0)
    vm["billed_at"] = now
    cost = dt_hr * vm["cpus"] * EUR_PER_VCPU_HR
    sp = _load_spend()
    sp["spent_eur"] = round(sp.get("spent_eur", 0.0) + cost, 5)
    sp["vm_hours"] = round(sp.get("vm_hours", 0.0) + dt_hr * vm["cpus"], 4)
    _save_spend(sp)
    return sp["spent_eur"]


def _gcloud(args: list[str], timeout: float = 120.0) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["CLOUDSDK_CORE_DISABLE_PROMPTS"] = "1"
    cmd = [GCLOUD, "--account", ACCOUNT, "--project", PROJECT, *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)


def _ssh_base(ip: str) -> list[str]:
    return [
        "ssh",
        "-i", str(SSH_KEY),
        "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null",
        "-o", "ConnectTimeout=10",
        "-o", "BatchMode=yes",
        f"{SSH_USER}@{ip}",
    ]


def _rsync_to(ip: str, src: Path, dst_remote: str, excludes: tuple[str, ...] = ()) -> None:
    cmd = [
        "rsync", "-az", "--delete",
        "-e", f"ssh -i {SSH_KEY} -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes",
    ]
    for ex in excludes:
        cmd += ["--exclude", ex]
    cmd += [str(src).rstrip("/") + "/", f"{SSH_USER}@{ip}:{dst_remote}/"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if p.returncode != 0:
        raise RuntimeError(f"rsync to {ip}:{dst_remote} failed: {p.stderr[-400:]}")


def _rsync_from(ip: str, remote_glob: str, dst_local: Path) -> None:
    cmd = [
        "rsync", "-az",
        "-e", f"ssh -i {SSH_KEY} -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes",
        f"{SSH_USER}@{ip}:{remote_glob}", str(dst_local) + "/",
    ]
    subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def _delete_vm(name: str, zone: str) -> None:
    try:
        _gcloud(["compute", "instances", "delete", name, "--zone", zone, "--quiet"], timeout=90)
        _log({"ts": time.time(), "event": "vm_deleted", "name": name, "zone": zone})
    except Exception as exc:
        _log({"ts": time.time(), "event": "vm_delete_error", "name": name, "err": str(exc)})


def _cleanup_orphans() -> None:
    """Delete any leftover VMs created by this broker from a prior crash."""
    p = _gcloud([
        "compute", "instances", "list",
        f"--filter=labels.{LABEL_KEY}={LABEL_VAL}",
        "--format=json(name,zone)",
    ], timeout=30)
    if p.returncode != 0:
        return
    try:
        rows = json.loads(p.stdout or "[]")
    except ValueError:
        return
    for r in rows:
        name = r.get("name")
        zone = (r.get("zone") or "").rsplit("/", 1)[-1]
        if name and zone:
            _delete_vm(name, zone)


def _bootstrap_vm(vm: dict) -> None:
    ip = vm["ip"]
    # Wait for SSH
    t0 = time.monotonic()
    while time.monotonic() - t0 < 120:
        r = subprocess.run([*_ssh_base(ip), "echo READY"], capture_output=True, text=True, timeout=15)
        if r.returncode == 0 and "READY" in r.stdout:
            break
        time.sleep(3)
    else:
        raise RuntimeError(f"SSH timeout on {vm['name']} ({ip})")

    setup = (
        "set -e; "
        "mkdir -p ~/work ~/kit ~/dojo ~/out; "
        "if [ ! -x ~/venv/bin/python ]; then "
        "  sudo apt-get update -qq && sudo apt-get install -y -qq python3-venv python3-dev gcc g++ rsync curl libgl1 libosmesa6 libglfw3 >/dev/null 2>&1; "
        "  curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; "
        "  ~/.local/bin/uv venv ~/venv --python 3.11 >/dev/null 2>&1 || python3 -m venv ~/venv; "
        "  ~/.local/bin/uv pip install --python ~/venv/bin/python -q mujoco==3.3.1 numpy scipy pillow >/dev/null 2>&1 || "
        "    ~/venv/bin/pip install -q mujoco==3.3.1 numpy scipy pillow >/dev/null 2>&1; "
        "fi; echo BOOTSTRAP_OK"
    )
    r = subprocess.run([*_ssh_base(ip), setup], capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or "BOOTSTRAP_OK" not in r.stdout:
        raise RuntimeError(f"VM bootstrap failed: {r.stderr[-600:]}")
    # Sync lightweight /kit and /dojo models+physics once
    _rsync_to(ip, D / "kit", "~/kit", excludes=("__pycache__",))
    dojo_dir = (D / "dojo_rig").resolve()
    if dojo_dir.is_dir():
        _rsync_to(ip, dojo_dir, "~/dojo", excludes=("__pycache__", "*.npz"))
    vm["bootstrapped"] = True


def _create_vm(cpus: int) -> dict:
    cpus = 16 if cpus >= 12 else 8
    sp = _load_spend()
    if sp.get("spent_eur", 0.0) >= SOFT_STOP_EUR:
        raise RuntimeError(f"GCP budget limit reached (€{sp['spent_eur']:.2f} / €{BUDGET_EUR:.0f})")
    with LOCK:
        in_use = sum(v["cpus"] for v in VMS.values())
        if in_use + cpus > MAX_POOL_VCPUS:
            raise RuntimeError(f"GCP pool vCPU cap ({in_use}+{cpus} > {MAX_POOL_VCPUS})")

    pub = SSH_PUB.read_text(encoding="utf-8").strip()
    meta_file = D / "private" / "gcp_ssh_keys.txt"
    meta_file.write_text(f"{SSH_USER}:{pub}\n", encoding="utf-8")

    name = f"fresh60-w-{int(time.time()) % 100000}-{cpus}c"
    last_err = ""
    for zone in ZONES:
        for mtype in MACHINE_FAMILIES[cpus]:
            r = _gcloud([
                "compute", "instances", "create", name,
                "--zone", zone,
                "--machine-type", mtype,
                "--provisioning-model=SPOT",
                "--instance-termination-action=DELETE",
                "--image-family=debian-12",
                "--image-project=debian-cloud",
                "--boot-disk-size=40GB",
                "--boot-disk-type=pd-balanced",
                f"--labels={LABEL_KEY}={LABEL_VAL}",
                f"--metadata-from-file=ssh-keys={meta_file}",
                "--format=json(networkInterfaces[0].accessConfigs[0].natIP)",
            ], timeout=120)
            if r.returncode == 0:
                info = json.loads(r.stdout)
                ip = info[0]["networkInterfaces"][0]["accessConfigs"][0]["natIP"]
                now = time.time()
                vm = {
                    "name": name, "zone": zone, "machine": mtype, "cpus": cpus, "ip": ip,
                    "created": now, "billed_at": now, "last_used": now,
                    "busy": True, "bootstrapped": False, "lock": threading.Lock(),
                }
                with LOCK:
                    VMS[name] = vm
                _log({"ts": now, "event": "vm_created", "name": name, "zone": zone, "machine": mtype, "ip": ip})
                try:
                    _bootstrap_vm(vm)
                except Exception:
                    with LOCK:
                        VMS.pop(name, None)
                    _accrue_spend(vm)
                    _delete_vm(name, zone)
                    raise
                return vm
            last_err = r.stderr[-300:]
    raise RuntimeError(f"Failed to provision Spot {cpus}-vCPU VM: {last_err}")


def _acquire_vm(cpus: int) -> dict:
    cpus = 16 if cpus >= 12 else 8
    with LOCK:
        for vm in VMS.values():
            if not vm["busy"] and vm["cpus"] >= cpus and vm.get("bootstrapped"):
                vm["busy"] = True
                vm["last_used"] = time.time()
                return vm
    return _create_vm(cpus)


def _reaper_loop() -> None:
    while not STOPPING:
        time.sleep(30)
        now = time.time()
        to_kill = []
        with LOCK:
            for name, vm in list(VMS.items()):
                spent = _accrue_spend(vm, now)
                if spent >= BUDGET_EUR - 1.0 or (not vm["busy"] and now - vm["last_used"] > IDLE_TTL_S):
                    to_kill.append(VMS.pop(name))
        for vm in to_kill:
            _delete_vm(vm["name"], vm["zone"])


def _slot_work(slot: int | None) -> Path:
    if slot is None or slot == -1:
        return D / "work"
    if not isinstance(slot, int) or not (0 <= slot < 4):
        raise ValueError(f"invalid slot {slot!r}")
    return D / "slots" / f"slot-{slot}"


def _trunc(s: str) -> str:
    b = s.encode("utf-8", errors="replace")
    if len(b) > MAX_IO_BYTES:
        return "...[truncated]...\n" + b[-MAX_IO_BYTES:].decode("utf-8", errors="replace")
    return s


def _send(conn: socket.socket, obj: dict) -> None:
    try:
        conn.sendall((json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8"))
    except OSError:
        pass


def _handle(conn: socket.socket) -> None:
    vm = None
    try:
        conn.settimeout(15.0)
        buf = b""
        while b"\n" not in buf and len(buf) < MAX_REQ_BYTES:
            chunk = conn.recv(65536)
            if not chunk:
                break
            buf += chunk
        if not buf:
            return
        req = json.loads(buf.split(b"\n", 1)[0].decode("utf-8"))
        action = req.get("action", "run")

        if action == "status":
            sp = _load_spend()
            with LOCK:
                pool = [
                    {k: v[k] for k in ("name", "zone", "machine", "cpus", "ip", "busy")}
                    for v in VMS.values()
                ]
            out = json.dumps({
                "budget_eur": BUDGET_EUR,
                "spent_eur": sp.get("spent_eur", 0.0),
                "remaining_eur": round(BUDGET_EUR - sp.get("spent_eur", 0.0), 3),
                "jobs": sp.get("jobs", 0),
                "active_vms": pool,
            }, indent=2) + "\n"
            _send(conn, {"stdout": out, "stderr": "", "rc": 0})
            return

        if action == "stop-all":
            with LOCK:
                victims = list(VMS.values())
                VMS.clear()
            for v in victims:
                _accrue_spend(v)
                _delete_vm(v["name"], v["zone"])
            _send(conn, {"stdout": f"Stopped {len(victims)} GCP Spot VM(s).\n", "stderr": "", "rc": 0})
            return

        slot = req.get("slot")
        work_dir = _slot_work(slot)
        cpus = int(req.get("cpus", 8))
        timeout = max(10.0, min(1800.0, float(req.get("timeout", 300.0))))
        args = req.get("args") or []
        sync_back = req.get("sync_back") or []

        vm = _acquire_vm(cpus)
        t0 = time.monotonic()
        _rsync_to(vm["ip"], work_dir, "~/work", excludes=(".git", "__pycache__"))

        if req.get("code") is not None:
            py_cmd = f"~/venv/bin/python -B -c {shlex.quote(str(req['code']))}"
        elif req.get("script") is not None:
            sc = posixpath.normpath(str(req["script"]).lstrip("/"))
            if sc.startswith("home/agent/work/"):
                sc = sc[len("home/agent/work/"):]
            if sc.startswith(".."):
                raise ValueError("invalid script path")
            py_cmd = f"~/venv/bin/python -B {shlex.quote(sc)}"
        else:
            raise ValueError("must supply code or script")
        if args:
            py_cmd += " " + " ".join(shlex.quote(str(a)) for a in args)

        remote = (
            f"cd ~/work && export PYTHONPATH=~/work:~/kit:~/dojo "
            f"OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
            f"GCP_CPUS={vm['cpus']} && {py_cmd}"
        )
        try:
            r = subprocess.run([*_ssh_base(vm["ip"]), remote], capture_output=True, text=True, timeout=timeout)
            rc, out, err = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired as exc:
            rc = 124
            out = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err = ((exc.stderr or b"").decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")) + f"\n[gcp_broker] timed out after {timeout:.0f}s\n"

        for pat in sync_back:
            clean = str(pat).lstrip("/")
            if ".." not in clean:
                _rsync_from(vm["ip"], f"~/work/{clean}", work_dir)

        sp = _load_spend()
        sp["jobs"] = sp.get("jobs", 0) + 1
        _save_spend(sp)
        spent = _accrue_spend(vm)
        _log({"ts": time.time(), "event": "job", "slot": slot, "vm": vm["name"], "rc": rc, "dur_s": round(time.monotonic() - t0, 1), "spent_eur": spent})
        _send(conn, {"stdout": _trunc(out), "stderr": _trunc(err), "rc": rc})
    except Exception as exc:
        _log({"ts": time.time(), "event": "error", "err": str(exc)})
        _send(conn, {"stdout": "", "stderr": f"[gcp_broker] error: {exc}\n", "rc": 2})
    finally:
        if vm is not None:
            with LOCK:
                vm["busy"] = False
                vm["last_used"] = time.time()
        conn.close()


def main() -> None:
    global STOPPING
    SOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    SOCK_PATH.unlink(missing_ok=True)
    threading.Thread(target=_cleanup_orphans, daemon=True).start()

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK_PATH))
    os.chmod(SOCK_PATH, 0o660)
    srv.listen(16)

    def _shutdown(*_):
        global STOPPING
        STOPPING = True
        SOCK_PATH.unlink(missing_ok=True)
        with LOCK:
            victims = list(VMS.values())
            VMS.clear()
        for v in victims:
            _accrue_spend(v)
            _delete_vm(v["name"], v["zone"])
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    threading.Thread(target=_reaper_loop, daemon=True).start()
    print(f"[gcp_broker] listening on {SOCK_PATH} (project={PROJECT}, budget=€{BUDGET_EUR:.0f}, max_vcpus={MAX_POOL_VCPUS})", flush=True)
    while True:
        conn, _ = srv.accept()
        threading.Thread(target=_handle, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    main()
