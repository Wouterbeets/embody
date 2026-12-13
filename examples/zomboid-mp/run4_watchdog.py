#!/usr/bin/env python3
"""Quota watchdog for Run 4 (single Day-1 survivor on fresh Muldraugh world + 12h metis + field)."""
from __future__ import annotations

import json
import os
import signal
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from PIL import Image

MP_DIR = Path("/home/wouter/embody/examples/zomboid-mp")
LOG_FILE = MP_DIR / "run4_watchdog.log"
REPORT_FILE = MP_DIR / "run4_report.txt"
SNAP_FILE = MP_DIR / "run4_final.png"
FLOOR = float(os.environ.get("PZ_KILL_FLOOR", "0.15"))
MAX_HOURS = float(os.environ.get("PZ_MAX_HOURS", "12.0"))
POLL_S = float(os.environ.get("PZ_POLL_S", "60"))
AID = "survivor"

HEADER_FMT = "<IIQIIIIQ24s"
HEADER_SIZE = struct.calcsize(HEADER_FMT)


def log(msg: str) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


def check_quota() -> tuple[float | None, float | None]:
    try:
        r = subprocess.run(["agy", "usage", "--json"], capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            return None, None
        data = json.loads(r.stdout)
        groups = ((data.get("command") or {}).get("data") or {}).get("groups") or []
        weekly = fiveh = None
        for g in groups:
            if "gemini" in (g.get("name") or "").lower():
                for b in g.get("buckets") or []:
                    bid = (b.get("id") or "").lower()
                    rem = b.get("remaining_fraction")
                    if isinstance(rem, (int, float)):
                        if "weekly" in bid:
                            weekly = float(rem)
                        elif "5h" in bid:
                            fiveh = float(rem)
        return weekly, fiveh
    except Exception as e:
        log(f"quota check error: {e}")
        return None, None


def capture_snap() -> None:
    shm = Path(f"/dev/shm/pz_retina_{AID}.bin")
    if shm.exists():
        raw = shm.read_bytes()
        if len(raw) >= HEADER_SIZE + 1280 * 720 * 3:
            im = Image.frombytes("RGB", (1280, 720), raw[HEADER_SIZE : HEADER_SIZE + 1280 * 720 * 3])
            im.save(SNAP_FILE)
            log(f"Saved {SNAP_FILE}")


def kill_matching(patterns: list[str], grace: float = 4.0) -> None:
    my_pid = os.getpid()
    out = subprocess.check_output(["ps", "-eo", "pid,args"], text=True)
    pids = []
    for line in out.splitlines()[1:]:
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        pid, cmd = int(parts[0]), parts[1]
        if pid == my_pid or "run4_watchdog.py" in cmd:
            continue
        if any(p in cmd for p in patterns):
            pids.append((pid, cmd[:95]))
    for pid, cmd in pids:
        try:
            os.kill(pid, signal.SIGTERM)
            log(f"  SIGTERM {pid}: {cmd}")
        except ProcessLookupError:
            pass
    if pids:
        time.sleep(grace)
    for pid, _ in pids:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def write_report(trigger: str, weekly: float | None, fiveh: float | None) -> None:
    adir = MP_DIR / "agents" / AID
    evp = adir / "home" / "events.jsonl"
    wakes = sleeps = installs = withdrawn = 0
    cmds = set()
    if evp.exists():
        for ln in evp.read_text(errors="replace").splitlines():
            try:
                e = json.loads(ln)
            except Exception:
                continue
            n = e.get("name")
            if n == "embody.woke":
                wakes += 1
            elif n == "embody.slept":
                sleeps += 1
            elif n == "embody.installed":
                installs += 1
            elif n == "embody.withdrawn":
                withdrawn += 1
            elif n == "command.declared":
                cmds.add((e.get("payload") or {}).get("name", ""))
    lines = [
        f"RUN 4 DAY-1 SURVIVOR REPORT — {datetime.now().isoformat()}",
        f"Trigger: {trigger} (gemini-weekly={(weekly or 0)*100:.2f}%, 5h={(fiveh or 0)*100:.2f}%)",
        f"[SURVIVOR] wakes={wakes} sleeps={sleeps} installs={installs} withdrawn={withdrawn} commands({len(cmds)})={sorted(cmds)}",
    ]
    tsum = adir / "runs" / "tissue_summary.json"
    if tsum.exists():
        lines.append("tissue_summary: " + tsum.read_text().strip())
    r = subprocess.run(["self", "view", "ledger"], capture_output=True, text=True, timeout=10,
                       env=dict(os.environ, SELF_HOME=str(adir / "home")))
    if r.stdout.strip():
        lines.append(r.stdout.strip())
    REPORT_FILE.write_text("\n".join(lines) + "\n")
    log(f"Wrote {REPORT_FILE}")


def main() -> int:
    t0 = time.monotonic()
    log(f"Run 4 Watchdog started (kill floor={FLOOR*100:.1f}%, max_hours={MAX_HOURS:.1f}h)")
    while True:
        w, f5 = check_quota()
        elapsed_h = (time.monotonic() - t0) / 3600.0
        if w is not None:
            log(f"check t={elapsed_h:.2f}h: weekly={w*100:.2f}% 5h={(f5*100 if f5 is not None else -1):.2f}%")
        trigger = ""
        if w is not None and w <= FLOOR:
            trigger = f"quota weekly={w*100:.2f}% <= {FLOOR*100:.1f}%"
        elif elapsed_h >= MAX_HOURS:
            trigger = f"duration {elapsed_h:.2f}h >= {MAX_HOURS:.1f}h"
        if trigger:
            log(f"TRIGGERED ({trigger}) — snapshotting & shutting down cleanly!")
            capture_snap()
            kill_matching(["embody run /home/wouter/embody/examples/zomboid-mp/agents/survivor"], grace=5.0)
            write_report(trigger, w, f5)
            kill_matching([
                "examples/zomboid-mp/agents/survivor",
                "examples/zomboid-mp/server_home_run4",
                "examples/zomboid-mp/hud_daemon.py",
                "pz_daemon_survivor.pid",
            ], grace=3.0)
            log("Run 4 stack stopped cleanly.")
            return 0
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())
