"""The event log on disk: append, rotate, compress, replay.

Contract
  Inputs   Events (dicts) from `self.py`; the folder SELF_HOME, else /state.
  Outputs  events.jsonl, one event per line; archive/seg-NNNN.jsonl.gz after a rotation; replay_results(history, offset, loop): number of results credited.
  When     append on every event; rotate_if_needed when `servo.py` saves a checkpoint; replay_results once at start.
  Failure  A torn line settles nothing; a failed compression leaves the raw segment for the next start.
  Used by  `servo.py`, `self.py` (as its history), `servo_store.py` (STATE_DIR).
  Numbers  ROTATE_MAX_BYTES (bytes).
"""
from __future__ import annotations

import gzip
import json
import os
import re
import threading
from pathlib import Path

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
ARCHIVE_DIR = STATE_DIR / "archive"
ROTATE_MAX_BYTES = 512 * 1024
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
