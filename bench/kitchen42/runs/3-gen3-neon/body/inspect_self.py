#!/usr/bin/env python3
"""Read-only Self inspector: queries Self.brief() and registered Self views over hot + cold archive."""
import gzip
import json
import os
import re
import sys
from pathlib import Path

from self import PythonViewExecutor, Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"
ARCHIVE_DIR = STATE_DIR / "archive"
_SEG_RE = re.compile(r"^seg-(\d+)\.jsonl(\.gz)?$")


def _is_raw_noop(line: str) -> bool:
    return (
        '"name":"embody.step"' in line
        and '"bet":null' in line
        and '"result":null' in line
        and '"wake":null' in line
    )


class ReadOnlyArchivedHistory:
    def __init__(self, path: Path, archive_dir: Path, hot_only: bool = False):
        self.path = path
        self.archive_dir = archive_dir
        self.hot_only = hot_only

    def _list_segments(self):
        by_num = {}
        if not self.archive_dir.exists():
            return []
        for entry in self.archive_dir.iterdir():
            m = _SEG_RE.match(entry.name)
            if not m:
                continue
            num = int(m.group(1))
            if num not in by_num or bool(m.group(2)):
                by_num[num] = entry
        return [by_num[k] for k in sorted(by_num)]

    def __iter__(self):
        if not self.hot_only:
            for seg in self._list_segments():
                opener = (lambda p: gzip.open(p, "rt", encoding="utf-8")) if seg.name.endswith(".gz") else (lambda p: p.open("r", encoding="utf-8"))
                with opener(seg) as fh:
                    for line in fh:
                        if _is_raw_noop(line):
                            continue
                        s = line.strip()
                        if s:
                            try:
                                yield json.loads(s)
                            except json.JSONDecodeError:
                                pass
        if self.path.exists():
            with self.path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if _is_raw_noop(line):
                        continue
                    s = line.strip()
                    if s:
                        try:
                            yield json.loads(s)
                        except json.JSONDecodeError:
                            pass


def main():
    hot_only = "--hot" in sys.argv
    hist = ReadOnlyArchivedHistory(EVENTS_PATH, ARCHIVE_DIR, hot_only=hot_only)
    ckpt = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8")) if CHECKPOINT_PATH.exists() else None
    replay_ev = []
    if ckpt and ckpt.get("self"):
        # Load incremental events since checkpoint offset for instant state metadata
        with EVENTS_PATH.open("r", encoding="utf-8") as fh:
            off = int(ckpt.get("events_offset", 0))
            if 0 <= off <= EVENTS_PATH.stat().st_size:
                fh.seek(off)
            for line in fh:
                s = line.strip()
                if s and not _is_raw_noop(s):
                    try:
                        replay_ev.append(json.loads(s))
                    except json.JSONDecodeError:
                        pass
        mem = Self(hist, execute=PythonViewExecutor(), by="inspector", snapshot=ckpt["self"], replay_events=replay_ev)
    else:
        mem = Self(hist, execute=PythonViewExecutor(), by="inspector")
    print(json.dumps(mem.brief(), indent=2))


if __name__ == "__main__":
    main()
