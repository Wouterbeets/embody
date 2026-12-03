#!/usr/bin/env python3
"""Pure-self swarm exchange relay for robo capability swarms.

Watches an exchange directory mounted into every peer robot at /exchange.
Whenever a peer publishes a `self give` account (directory with intent.md or
JSON account file), the relay:
  1. Deposits it into every other peer's live SELF_HOME via `self learn --into peer/<name>`,
     which creates a real `intent.declared` (`intent/peer/<name>`) + inert observations.
  2. Nudges each peer's `runs/embody.sock` (`{"op":"nudge",...}`) so warm minds receive
     the peer intent live and sleeping minds wake with it in `## wanted`.
  3. Logs every diffusion event to `relay.jsonl` for post-run analysis.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SELF_BIN = shutil.which("self") or str(Path.home() / ".self" / "bin" / "self")


def _safe_intent_name(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._/-]+", "-", name).strip("-/.")
    return s[:120] or "share"


def _fingerprint(path: Path) -> tuple[str, float]:
    h = hashlib.sha256()
    newest = 0.0
    if path.is_file():
        st = path.stat()
        h.update(path.read_bytes())
        return h.hexdigest()[:16], st.st_mtime
    for child in sorted(path.rglob("*")):
        if child.is_file():
            st = child.stat()
            newest = max(newest, st.st_mtime)
            h.update(str(child.relative_to(path)).encode())
            h.update(b"\x00")
            h.update(child.read_bytes())
    return h.hexdigest()[:16], newest


def _is_valid_account(path: Path) -> bool:
    if path.name.startswith("."):
        return False
    if path.is_dir():
        imd = path / "intent.md"
        return imd.is_file() and imd.stat().st_size > 0
    if path.is_file() and path.suffix == ".json" and path.stat().st_size > 2:
        try:
            d = json.loads(path.read_text(errors="replace"))
            return isinstance(d, dict) and bool(d.get("intent"))
        except Exception:
            return False
    return False


def _intent_headline(path: Path) -> str:
    txt = ""
    if path.is_dir():
        imd = path / "intent.md"
        if imd.is_file():
            txt = imd.read_text(errors="replace")
    elif path.is_file():
        try:
            txt = str(json.loads(path.read_text(errors="replace")).get("intent", ""))
        except Exception:
            pass
    for ln in txt.splitlines():
        s = ln.strip().lstrip("#").strip()
        if s and not s.lower().startswith("this account carries evidence"):
            return s[:140]
    return path.name


def _guess_sender(path: Path, peer_ids: list[str]) -> str:
    low = path.name.lower()
    for pid in sorted(peer_ids, key=len, reverse=True):
        if low.startswith(pid.lower() + "-") or low == pid.lower() or low.startswith(pid.lower() + "_"):
            return pid
    rec = path / "record.jsonl" if path.is_dir() else None
    if rec and rec.is_file():
        for ln in rec.read_text(errors="replace").splitlines()[:5]:
            try:
                by = json.loads(ln).get("by", "")
                if by in peer_ids:
                    return by
            except Exception:
                pass
    return "peer"


def _nudge_sock(sock_path: Path, source: str, note: str) -> tuple[bool, str]:
    if not sock_path.exists():
        return False, "no-sock"
    old_cwd = os.getcwd()
    try:
        os.chdir(sock_path.parent)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(3.0)
        s.connect(sock_path.name)
        payload = json.dumps({"op": "nudge", "source": source, "note": note}) + "\n"
        s.sendall(payload.encode())
        reply = s.recv(4096).decode(errors="replace").strip()
        s.close()
        return True, reply[:120]
    except Exception as e:
        return False, str(e)[:120]
    finally:
        try:
            os.chdir(old_cwd)
        except OSError:
            pass


def discover_peers(results_dir: Path, tag_prefix: str) -> dict[str, Path]:
    peers: dict[str, Path] = {}
    for d in sorted(results_dir.glob(f"*{tag_prefix}*")):
        home = d / "work" / "agent" / "home"
        if not (home / "events.jsonl").is_file():
            continue
        m = re.search(r"(robo-\d+)", d.name)
        pid = m.group(1) if m else d.name
        peers[pid] = d / "work" / "agent"
    return peers


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exchange-dir", required=True)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--tag-prefix", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--poll-s", type=float, default=1.5)
    ap.add_argument("--settle-s", type=float, default=1.5)
    args = ap.parse_args()

    exch = Path(args.exchange_dir)
    exch.mkdir(parents=True, exist_ok=True)
    res_dir = Path(args.results_dir)
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    delivered: set[tuple[str, str, str]] = set()  # (peer_id, acct_name, fp)

    def log_ev(obj: dict) -> None:
        obj["ts"] = datetime.now(timezone.utc).isoformat()
        with open(log_path, "a") as fh:
            fh.write(json.dumps(obj) + "\n")

    print(f"[relay] watching {exch} for tag={args.tag_prefix}", flush=True)
    while True:
        now = time.time()
        peers = discover_peers(res_dir, args.tag_prefix)
        peer_ids = sorted(peers.keys())
        for entry in sorted(exch.iterdir()):
            if not _is_valid_account(entry):
                continue
            fp, newest = _fingerprint(entry)
            if now - newest < args.settle_s:
                continue
            sender = _guess_sender(entry, peer_ids)
            safe = _safe_intent_name(entry.name)
            intent_name = f"peer/{safe}"
            headline = _intent_headline(entry)

            for pid, agent_dir in peers.items():
                if pid == sender:
                    continue
                key = (pid, entry.name, fp)
                if key in delivered:
                    continue
                home = agent_dir / "home"
                env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="swarm-relay")
                cp = subprocess.run(
                    [SELF_BIN, "learn", "--into", intent_name, str(entry)],
                    env=env, text=True, capture_output=True, timeout=15,
                )
                ok = cp.returncode == 0
                nudged, nmsg = False, ""
                if ok:
                    note = (
                        f"peer {sender} shared {entry.name} ({headline}) -> deposited as intent/{intent_name}. "
                        f"Inspect with: SELF_HOME=$EMBODY_LIVE self brief intent/{intent_name} "
                        f"(and /exchange/{entry.name}/intent.md). Adopt/verify what helps locally, then close the peer intent."
                    )
                    nudged, nmsg = _nudge_sock(agent_dir / "runs" / "embody.sock", intent_name, note)
                    delivered.add(key)
                log_ev({
                    "acct": entry.name,
                    "fp": fp,
                    "sender": sender,
                    "recipient": pid,
                    "intent": intent_name,
                    "headline": headline,
                    "learn_ok": ok,
                    "learn_err": cp.stderr.strip()[:160] if not ok else "",
                    "nudged": nudged,
                    "nudge_msg": nmsg,
                })
                if ok:
                    print(f"[relay] {sender} -> {pid}: intent/{intent_name} (nudged={nudged})", flush=True)
        time.sleep(args.poll_s)


if __name__ == "__main__":
    raise SystemExit(main())
