"""Inbox, checkpoint and the short summary of a state.

Contract
  Inputs   inbox/*.jsonl files with events for the body; a snapshot dict; a state.
  Outputs  drain_inbox: events heard, number of files done, files removed. _save_checkpoint: checkpoint.json, replaced in one step. _compact_summary: a small dict.
  When     Inbox at start and every SUMMARY_EVERY ticks; checkpoint as `servo.py` decides.
  Failure  A file that is not JSON lines is renamed to *.rejected.
  Used by  `servo.py`.
  Numbers  limit: files per call.
"""
from __future__ import annotations

import json
import os

from self import Self
from servo_log import STATE_DIR

CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"
INBOX_DIR = STATE_DIR / "inbox"


def drain_inbox(mem: Self, limit: int = 8, tell=None) -> int:
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    try:
        names = sorted(n for n in os.listdir(INBOX_DIR) if n.endswith(".jsonl"))
    except OSError:
        return 0
    done = 0
    for name in names[:limit]:
        p = INBOX_DIR / name
        batch = []
        bad = False
        try:
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    s = line.strip()
                    if s:
                        batch.append(json.loads(s))
        except Exception:
            bad = True
        if bad:
            try:
                os.replace(p, INBOX_DIR / (name + ".rejected"))
            except OSError:
                pass
            continue
        for ev in batch:
            try:
                mem.hear(ev, via=ev.get("via", "inbox"))
                if tell:
                    tell(ev)
            except Exception:
                pass
        try:
            p.unlink()
        except OSError:
            pass
        done += 1
    return done


def _save_checkpoint(snap: dict) -> None:
    tmp = CHECKPOINT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(snap, separators=(",", ":")) + "\n", encoding="utf-8")
    os.replace(tmp, CHECKPOINT_PATH)


def _compact_summary(state: dict) -> dict:
    b = state.get("body") or {}
    t = state.get("task") or {}
    p = b.get("pelvis_pos") or [0.0, 0.0, 0.0]
    fn = b.get("foot_fn") or [0.0, 0.0]
    return {
        "tick": state.get("tick", 0),
        "ep": state.get("ep", 0),
        "task": t.get("name", ""),
        "score": t.get("score", 0),
        "ok": bool(t.get("success", False)),
        "valid": bool(b.get("valid", True)),
        "fallen": bool(b.get("fallen", False)),
        "z": round(float(p[2]), 3) if len(p) >= 3 else 0.0,
        "fn": [round(float(fn[0]), 1), round(float(fn[1]), 1)] if len(fn) >= 2 else [0.0, 0.0],
    }
