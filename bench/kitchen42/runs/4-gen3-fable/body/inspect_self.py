#!/usr/bin/env python3
"""The Mind's handle on Self. Reads fold hot + cold archive + pending inbox; writes go ONLY through
/state/inbox (atomic rename), which the 500 Hz servo drains at 1 Hz as the single log writer.

  inspect_self.py [--hot]                      brief(): commands, views, intents, projected brief views
  inspect_self.py view NAME [ARGS..]           fold a view
  inspect_self.py run NAME [ARGS..]            run a stored command; its events are appended via inbox
  inspect_self.py show NAME                    print a stored spec's source (command/view) or intent
  inspect_self.py make view|command NAME SUMMARY FILE|- [--brief]
  inspect_self.py retire view|command NAME
  inspect_self.py want NAME SUMMARY [DETAIL]   /  close NAME OUTCOME [REASON]
  inspect_self.py hear NAME JSON|-             append one event (evidence / finding / verdict)
  inspect_self.py grep NAME_PREFIX [N]         last N events whose name starts with the prefix
"""
import gzip
import json
import os
import re
import sys
import time
from pathlib import Path

from self import PythonViewExecutor, Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"
ARCHIVE_DIR = STATE_DIR / "archive"
INBOX_DIR = STATE_DIR / "inbox"
_SEG_RE = re.compile(r"^seg-(\d+)\.jsonl(\.gz)?$")


def _is_raw_noop(line: str) -> bool:
    return (
        '"name":"embody.step"' in line
        and '"bet":null' in line
        and '"result":null' in line
        and '"wake":null' in line
    )


def _lines(path: Path):
    try:
        if path.name.endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                yield from fh
        else:
            with path.open("r", encoding="utf-8") as fh:
                yield from fh
    except (OSError, EOFError):
        return


def _events(path: Path, offset: int = 0):
    it = _lines(path)
    if offset:
        def it_from():
            with path.open("r", encoding="utf-8") as fh:
                fh.seek(offset)
                yield from fh
        it = it_from()
    for line in it:
        if _is_raw_noop(line):
            continue
        s = line.strip()
        if s:
            try:
                yield json.loads(s)
            except json.JSONDecodeError:
                pass


def _pending():
    try:
        return [INBOX_DIR / n for n in sorted(os.listdir(INBOX_DIR)) if n.endswith(".jsonl")]
    except OSError:
        return []


class MindHistory:
    """Read: cold segments + hot log + not-yet-drained inbox. Append: atomic batch file in the inbox."""

    def __init__(self, hot_only: bool = False):
        self.hot_only = hot_only

    def _list_segments(self):
        by_num = {}
        if not ARCHIVE_DIR.exists():
            return []
        for entry in ARCHIVE_DIR.iterdir():
            m = _SEG_RE.match(entry.name)
            if m and (int(m.group(1)) not in by_num or bool(m.group(2))):
                by_num[int(m.group(1))] = entry
        return [by_num[k] for k in sorted(by_num)]

    def __iter__(self):
        if not self.hot_only:
            for seg in self._list_segments():
                yield from _events(seg)
        yield from _events(EVENTS_PATH)
        for p in _pending():
            yield from _events(p)

    def append(self, batch):
        if not batch:
            return []
        INBOX_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{time.time_ns():020d}-{os.getpid()}.jsonl"
        tmp = INBOX_DIR / (name + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            for event in batch:
                fh.write(json.dumps(event, allow_nan=False, separators=(",", ":")) + "\n")
        os.replace(tmp, INBOX_DIR / name)
        return list(batch)


def open_self(hot_only: bool = False, by: str = "mind"):
    hist = MindHistory(hot_only=hot_only)
    ckpt = None
    if CHECKPOINT_PATH.exists():
        try:
            ckpt = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            ckpt = None
    if ckpt and ckpt.get("self"):
        off = int(ckpt.get("events_offset", 0))
        try:
            same = ckpt.get("events_ino") in (None, EVENTS_PATH.stat().st_ino) and 0 <= off <= EVENTS_PATH.stat().st_size
        except OSError:
            same = False
        if same:
            replay = list(_events(EVENTS_PATH, off))
            for p in _pending():
                replay.extend(_events(p))
            return Self(hist, execute=PythonViewExecutor(), by=by, snapshot=ckpt["self"], replay_events=replay)
    return Self(hist, execute=PythonViewExecutor(), by=by)


def _text(arg):
    if arg == "-":
        return sys.stdin.read()
    p = Path(arg)
    return p.read_text(encoding="utf-8") if p.exists() else arg


def main(argv):
    hot_only = "--hot" in argv
    brief_flag = "--brief" in argv
    argv = [a for a in argv if a not in ("--hot", "--brief")]
    mem = open_self(hot_only=hot_only)
    cmd = argv[0] if argv else "brief"
    a = argv[1:]
    if cmd == "brief":
        out = mem.brief()
    elif cmd == "view":
        out = mem.view(a[0], *a[1:])
    elif cmd == "run":
        out = mem.run(a[0], *a[1:])
    elif cmd == "show":
        hit = mem.brief(a[0])
        print(hit.get("source") or json.dumps(hit, indent=2))
        return
    elif cmd == "make":
        out = mem.make(a[0], a[1], a[2], _text(a[3]), brief=brief_flag)
        out = {"made": a[1], "bytes": len(out[0]["payload"]["source"])}
    elif cmd == "retire":
        mem.retire(a[0], a[1]); out = {"retired": a[1]}
    elif cmd == "want":
        mem.want(a[0], a[1], a[2] if len(a) > 2 else ""); out = {"want": a[0]}
    elif cmd == "close":
        mem.close(a[0], a[1], a[2] if len(a) > 2 else ""); out = {"closed": a[0]}
    elif cmd == "hear":
        mem.hear({"name": a[0], "payload": json.loads(_text(a[1]))}); out = {"heard": a[0]}
    elif cmd == "grep":
        n = int(a[1]) if len(a) > 1 else 10
        out = [e for e in mem.history if e.get("name", "").startswith(a[0])][-n:]
    else:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    print(out if isinstance(out, str) else json.dumps(out, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
