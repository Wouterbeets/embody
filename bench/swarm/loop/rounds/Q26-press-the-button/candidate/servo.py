#!/usr/bin/env python3
"""Clean 500 Hz starter servo. Single-writer event log, atomic inbox drain, fast log rotation.
No double-crediting, exact UTF-8 byte offsets, zero legacy domain coupling."""
from __future__ import annotations

import gzip
import json
import os
import re
import sys
import threading
import time
from pathlib import Path

from embody import Loop
from motor import Body
from self import Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"
ARCHIVE_DIR = STATE_DIR / "archive"
INBOX_DIR = STATE_DIR / "inbox"

ROTATE_MAX_BYTES = 512 * 1024
SUMMARY_EVERY = 500
CHECKPOINT_EVERY = 10000
RECORD_EVERY = 250          # look this often whether the body's record changed, and save it if so
WAKE_MIN_GAP = 100
_SEG_RE = re.compile(r"^seg-(\d+)\.jsonl(?:\.gz)?$")


def _next_seg_num() -> int:
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    hi = 0
    for name in os.listdir(ARCHIVE_DIR):
        m = _SEG_RE.match(name)
        if m:
            hi = max(hi, int(m.group(1)))
    return hi + 1


def _gzip_async(raw_path: Path) -> None:
    def _worker():
        gz = raw_path.with_suffix(".jsonl.gz")
        tmp = raw_path.with_suffix(".jsonl.gz.tmp")
        try:
            with raw_path.open("rb") as src, gzip.open(tmp, "wb", compresslevel=1) as dst:
                while True:
                    buf = src.read(262144)
                    if not buf:
                        break
                    dst.write(buf)
            os.replace(tmp, gz)
            raw_path.unlink(missing_ok=True)
        except OSError:
            tmp.unlink(missing_ok=True)

    threading.Thread(target=_worker, name="seg-gzip", daemon=True).start()


class FastHistory:
    """Single-writer append-only JSONL log with exact UTF-8 byte tracking and O(1) rotation."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)
        self._fp = self.path.open("ab", buffering=65536)
        st = os.fstat(self._fp.fileno())
        self.inode = st.st_ino
        self.bytes_written = st.st_size
        self.seq = 0

    def __iter__(self):
        self.flush()
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    yield json.loads(s)

    def append(self, batch):
        out = []
        for ev in batch:
            self.seq += 1
            raw = (json.dumps(ev, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
            self._fp.write(raw)
            self.bytes_written += len(raw)
            out.append(ev)
        return out

    def flush(self):
        self._fp.flush()

    def rotate_if_needed(self) -> int | None:
        if self.bytes_written < ROTATE_MAX_BYTES:
            return None
        self.flush()
        self._fp.close()
        seg_num = _next_seg_num()
        seg_raw = ARCHIVE_DIR / f"seg-{seg_num:04d}.jsonl"
        os.replace(self.path, seg_raw)
        self.path.touch(exist_ok=True)
        self._fp = self.path.open("ab", buffering=65536)
        st = os.fstat(self._fp.fileno())
        self.inode = st.st_ino
        self.bytes_written = st.st_size
        _gzip_async(seg_raw)
        return seg_num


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


def replay_results(history: FastHistory, offset: int, loop) -> int:
    """Fold results settled after the last checkpoint. embody.result is the only settlement event."""
    n = 0
    with history.path.open("rb") as fh:
        fh.seek(offset if offset <= history.bytes_written else 0)
        for line in fh:
            if b'"embody.result"' not in line:
                continue
            try:
                result = json.loads(line)["payload"]["result"]
                loop.credit(result)
                n += 1
            except (ValueError, KeyError, TypeError):
                continue    # a line torn by a crash settles nothing
    return n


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


def main():
    t0 = time.monotonic()
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    # Compress any leftover uncompressed rotated segments from prior crash
    for p in sorted(ARCHIVE_DIR.glob("seg-*.jsonl")):
        _gzip_async(p)

    history = FastHistory(EVENTS_PATH)
    mem = Self(history, by="servo")
    drain_inbox(mem, limit=64)
    history.flush()

    # Allow body to supply a custom loop adapter (e.g. BetLoop wrapping embody.Loop)
    body = Body()
    loop = getattr(body, "loop", None)
    if loop is None:
        loop = Loop()
        body.loop = loop

    # Replay canonical result events (single-settlement, no double-crediting)
    tail_from = 0
    if CHECKPOINT_PATH.is_file() and hasattr(loop, "restore"):
        try:
            ck = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
            if "loop" in ck:
                loop.restore(ck["loop"])
            if ck.get("body") and hasattr(body, "restore"):
                body.restore(ck["body"])
            if ck.get("events_ino") == history.inode:
                tail_from = int(ck.get("events_offset", 0))
        except Exception as err:
            print(f"servo: checkpoint ignored: {err}", file=sys.stderr, flush=True)
    if hasattr(loop, "credit"):
        replay_results(history, tail_from, loop)

    print(f"servo: ready in {(time.monotonic() - t0) * 1000:.1f}ms", file=sys.stderr, flush=True)

    last_wake_tick = -999999
    last_wake_key = None
    suppressed = 0
    known = None                        # the body record as last saved
    ticks = 0
    loads = json.loads
    dumps = json.dumps
    stdout = sys.stdout

    try:
        for line in sys.stdin:
            state = loads(line)
            ticks += 1
            tick_num = state.get("tick", ticks)

            if hasattr(body, "observe"):
                body.observe(state, mem)

            step = loop.tick(state, body.propose)
            if hasattr(body, "after_step"):
                body.after_step(step, mem)      # may escalate step["wake"]
            result = step.get("result")
            wake = step.get("wake")

            if result is not None:
                res_list = result if isinstance(result, list) else [result]
                for r in res_list:
                    mem.hear({"name": "embody.result", "payload": {"tick": tick_num, "result": r}})

            if wake is not None:
                wkey = str(wake)
                if wkey != last_wake_key or (tick_num - last_wake_tick) >= WAKE_MIN_GAP:
                    # Do NOT echo result inside wake (prevents double-crediting on replay)
                    mem.hear({
                        "name": "embody.wake",
                        "payload": {"tick": tick_num, "wake": wake, "suppressed": suppressed, "s": _compact_summary(state)},
                    })
                    last_wake_key = wkey
                    last_wake_tick = tick_num
                    suppressed = 0
                else:
                    suppressed += 1

            if hasattr(body, "pop_events"):
                for ev in body.pop_events() or ():
                    if isinstance(ev, dict) and "name" in ev:
                        mem.hear(ev)

            if ticks % SUMMARY_EVERY == 0:
                mem.hear({"name": "embody.summary", "payload": _compact_summary(state)})
                drain_inbox(mem, tell=getattr(body, "hear", None))
                history.flush()

            due = ticks % CHECKPOINT_EVERY == 0
            if ticks % RECORD_EVERY == 0 and hasattr(body, "snapshot"):
                now = dumps(body.snapshot())    # what a swap cannot see again (where this scene laid us down) is saved within half a second
                due, known = due or now != known, now
            if due or history.bytes_written >= ROTATE_MAX_BYTES:
                seg = history.rotate_if_needed()
                snap = {
                    "version": 3,
                    "tick": tick_num,
                    "events_ino": history.inode,
                    "events_offset": history.bytes_written,
                    "seg": seg,
                }
                if hasattr(loop, "snapshot"):
                    snap["loop"] = loop.snapshot()
                if hasattr(body, "snapshot"):
                    snap["body"] = body.snapshot()
                _save_checkpoint(snap)

            out = {"bet": step.get("bet"), "result": result, "wake": wake}
            stdout.write(dumps(out, allow_nan=False, separators=(",", ":")) + "\n")
            stdout.flush()
    finally:
        history.flush()


if __name__ == "__main__":
    main()
