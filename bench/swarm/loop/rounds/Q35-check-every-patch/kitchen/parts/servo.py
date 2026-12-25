#!/usr/bin/env python3
"""Clean 500 Hz starter servo. Single-writer event log, atomic inbox drain, fast log rotation.
No double-crediting, exact UTF-8 byte offsets, zero legacy domain coupling.

The process that is launched: `python servo.py`. Contract
  Inputs   One JSON state per line on stdin; SELF_HOME (else /state) for log, checkpoint and inbox.
  Outputs  One JSON line per state on stdout: {"bet", "result", "wake"}; bet.act is the motor command.
  Per tick body.observe -> loop.tick(state, body.propose) -> body.after_step -> log results and wakes -> answer.
  Start    Restores the checkpoint, replays results logged after it. End: stdin closes; the log is flushed.
  Failure  A checkpoint that cannot be read is ignored, with a line on stderr.
  Parts    `servo_log.py` (event log), `servo_store.py` (inbox, checkpoint, summary), `motor.py` (the body), `self.py`, `embody.py`.
  Numbers  SUMMARY_EVERY, CHECKPOINT_EVERY, RECORD_EVERY, WAKE_MIN_GAP: ticks.
"""
from __future__ import annotations

import json
import sys
import time

from embody import Loop
from motor import Body
from self import Self
from servo_log import (
    ARCHIVE_DIR, EVENTS_PATH, FastHistory, ROTATE_MAX_BYTES, STATE_DIR, _SEG_RE, _gzip_async, _next_seg_num, replay_results,
)
from servo_store import CHECKPOINT_PATH, INBOX_DIR, _compact_summary, _save_checkpoint, drain_inbox

SUMMARY_EVERY = 500
CHECKPOINT_EVERY = 10000
RECORD_EVERY = 250          # look this often whether the body's record changed, and save it if so
WAKE_MIN_GAP = 100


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
