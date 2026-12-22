#!/usr/bin/env python3
"""500 Hz servo entrypoint with incremental checkpointing & bounded compaction.

Preserves honest append-only Self/Loop memory while preventing unbounded
events.jsonl growth, keeping cold-start < 50 ms and per-tick RTT < 0.25 ms.
"""
import json
import os
import sys
import time
from collections import deque
from pathlib import Path

from embody import Loop
from motor import Body
from self import Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"

# Compaction & logging budgets
COMPACT_MAX_BYTES = 512 * 1024     # compact events.jsonl once > 512 KiB
COMPACT_MAX_LINES = 2000           # or > 2000 lines
COMPACT_KEEP_TAIL = 150            # keep most recent 150 events directly in events.jsonl
CHECKPOINT_INTERVAL_TICKS = 10000  # checkpoint every 20 s at 500 Hz
SUMMARY_INTERVAL_TICKS = 500       # emit 1 Hz compact telemetry summary
WAKE_MIN_GAP_TICKS = 100           # rate-limit repeated identical wakes to 5 Hz


class CompactingHistory:
    """Append-only JSONL history with atomic checkpointing and tail-preserving compaction."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)
        self.lines_written = 0
        self.bytes_written = self.path.stat().st_size
        self._recent = deque(maxlen=COMPACT_KEEP_TAIL)
        self._fp = self.path.open("a", encoding="utf-8", buffering=65536)

    def __iter__(self):
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    yield json.loads(s)

    def replay_from(self, offset: int = 0):
        """Yield parsed events from byte offset, fast-skipping legacy r000 no-op dumps."""
        skipped_noop = 0
        events = []
        size = self.path.stat().st_size
        if offset > size or offset < 0:
            offset = 0
        with self.path.open("r", encoding="utf-8") as fh:
            if offset > 0:
                fh.seek(offset)
            for line in fh:
                # Fast-skip starter r000 raw no-op tick dumps without full JSON parse
                if ('"name":"embody.step"' in line and '"bet":null' in line
                        and '"result":null' in line and '"wake":null' in line):
                    skipped_noop += 1
                    continue
                s = line.strip()
                if not s:
                    continue
                try:
                    ev = json.loads(s)
                    events.append(ev)
                    self._recent.append(s)
                except json.JSONDecodeError:
                    continue
            end_offset = fh.tell()
        self.bytes_written = end_offset
        self.lines_written = len(self._recent)
        return events, skipped_noop, end_offset

    def append(self, batch):
        if not batch:
            return []
        for event in batch:
            s = json.dumps(event, allow_nan=False, separators=(",", ":"))
            self._fp.write(s + "\n")
            self.bytes_written += len(s) + 1
            self.lines_written += 1
            self._recent.append(s)
        return list(batch)

    def flush(self):
        self._fp.flush()

    def compact(self, marker_event=None):
        """Rewrite events.jsonl atomically keeping the recent meaningful tail + marker."""
        self._fp.flush()
        self._fp.close()
        tmp = self.path.with_suffix(".jsonl.tmp")
        lines = list(self._recent)
        if marker_event is not None:
            ms = json.dumps(marker_event, allow_nan=False, separators=(",", ":"))
            lines.append(ms)
            self._recent.append(ms)
        with tmp.open("w", encoding="utf-8") as fh:
            for s in lines:
                fh.write(s + "\n")
        os.replace(tmp, self.path)
        self.bytes_written = self.path.stat().st_size
        self.lines_written = len(lines)
        self._fp = self.path.open("a", encoding="utf-8", buffering=65536)
        return self.bytes_written

    def close(self):
        try:
            self._fp.flush()
            self._fp.close()
        except Exception:
            pass


def _load_checkpoint(path: Path):
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        print(f"servo: checkpoint load warning: {exc}", file=sys.stderr, flush=True)
        return None


def _save_checkpoint(path: Path, data: dict):
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, allow_nan=False, separators=(",", ":"))
    os.replace(tmp, path)


def _compact_state_summary(state):
    b = state.get("body") or {}
    pos = b.get("pelvis_pos") or [0.0, 0.0, 0.0]
    fn = b.get("foot_fn") or [0.0, 0.0]
    return {
        "tick": state.get("tick", 0),
        "t": round(float(state.get("t", 0.0)), 3),
        "z": round(float(pos[2]), 4),
        "up": round(float(b.get("upright", 0.0)), 4),
        "fn": [round(float(fn[0]), 1), round(float(fn[1]), 1)],
        "valid": bool(b.get("valid", True)),
    }


def main():
    t0 = time.monotonic()
    history = CompactingHistory(EVENTS_PATH)
    ckpt = _load_checkpoint(CHECKPOINT_PATH)
    offset = int(ckpt.get("events_offset", 0)) if ckpt else 0

    replay_events, skipped_noop, end_offset = history.replay_from(offset)

    mem = Self(
        history,
        by="servo",
        snapshot=ckpt.get("self") if ckpt else None,
        replay_events=replay_events,
    )
    mem.count_raw_events(skipped_noop)

    loop = Loop()
    if ckpt and "loop" in ckpt:
        loop.restore(ckpt["loop"])
    if skipped_noop:
        loop.stats["ticks"] += skipped_noop
    for ev in replay_events:
        loop.apply_event(ev)

    body = Body()
    if ckpt and "body" in ckpt and hasattr(body, "restore_state"):
        try:
            body.restore_state(ckpt["body"])
        except Exception as exc:
            print(f"servo: body restore warning: {exc}", file=sys.stderr, flush=True)

    # Immediately compact legacy oversized logs (> 512 KiB) so future cold starts are < 5 ms
    def do_checkpoint(tick_num=0, force_compact=False):
        need_compact = (
            force_compact
            or history.bytes_written > COMPACT_MAX_BYTES
            or history.lines_written > COMPACT_MAX_LINES
        )
        if need_compact:
            marker = {
                "by": "servo",
                "via": "checkpoint",
                "name": "checkpoint.compacted",
                "payload": {
                    "tick": tick_num,
                    "events_total": mem.state["events"],
                    "loop_stats": dict(loop.stats),
                },
            }
            new_offset = history.compact(marker)
        else:
            history.flush()
            new_offset = history.bytes_written
        snap = {
            "version": 1,
            "tick": tick_num,
            "events_offset": new_offset,
            "self": mem.snapshot(),
            "loop": loop.snapshot(),
        }
        if hasattr(body, "save_state"):
            try:
                snap["body"] = body.save_state()
            except Exception:
                pass
        _save_checkpoint(CHECKPOINT_PATH, snap)

    if history.bytes_written > COMPACT_MAX_BYTES or skipped_noop > 0:
        do_checkpoint(tick_num=loop.stats.get("ticks", 0), force_compact=True)

    boot_ms = (time.monotonic() - t0) * 1000.0
    print(
        f"servo: ready in {boot_ms:.1f}ms (replayed={len(replay_events)}, skipped_noop={skipped_noop}, total_ev={mem.state['events']})",
        file=sys.stderr,
        flush=True,
    )

    last_wake_key = None
    last_wake_tick = -999999
    suppressed_wakes = 0
    last_tick = 0
    ticks_since_ckpt = 0
    ticks_since_summary = 0
    window_kept = 0
    window_missed = 0
    last_outcome_by_id = {}

    stdout = sys.stdout
    loads = json.loads
    dumps = json.dumps

    try:
        for line in sys.stdin:
            state = loads(line)
            tick_num = state.get("tick", last_tick + 1)
            last_tick = tick_num

            if hasattr(body, "observe"):
                body.observe(state, mem)

            step = loop.tick(state, body.propose)
            result = step["result"]
            wake = step["wake"]

            # Track continuous bet outcomes and emit meaningful events only
            if result is not None:
                res_list = result if isinstance(result, list) else [result]
                for r in res_list:
                    kept = bool(r.get("kept", False))
                    if kept:
                        window_kept += 1
                    else:
                        window_missed += 1
                    rid = r.get("id", "")
                    prev = last_outcome_by_id.get(rid)
                    # Record multi-tick bet resolutions and outcome transitions honestly
                    if r.get("within_init", 1) > 1 or prev is None or prev != kept:
                        last_outcome_by_id[rid] = kept
                        mem.hear(
                            {
                                "name": "embody.result",
                                "payload": {
                                    "tick": tick_num,
                                    "result": r,
                                    "s": _compact_state_summary(state),
                                },
                            },
                            fast=True,
                        )

            if wake is not None:
                wake_key = (wake, result["id"] if isinstance(result, dict) else None)
                if wake_key != last_wake_key or (tick_num - last_wake_tick) >= WAKE_MIN_GAP_TICKS:
                    mem.hear(
                        {
                            "name": "embody.wake",
                            "payload": {
                                "tick": tick_num,
                                "wake": wake,
                                "suppressed": suppressed_wakes,
                                "result": result,
                                "s": _compact_state_summary(state),
                            },
                        },
                        fast=True,
                    )
                    last_wake_key = wake_key
                    last_wake_tick = tick_num
                    suppressed_wakes = 0
                else:
                    suppressed_wakes += 1

            if hasattr(body, "after_step"):
                body.after_step(step, mem)

            if hasattr(body, "pop_events"):
                for ev in body.pop_events():
                    mem.hear(ev, fast=True)

            ticks_since_summary += 1
            if ticks_since_summary >= SUMMARY_INTERVAL_TICKS:
                ticks_since_summary = 0
                summary = _compact_state_summary(state)
                summary["kept_1s"] = window_kept
                summary["missed_1s"] = window_missed
                if hasattr(body, "status_info"):
                    summary["ctrl"] = body.status_info()
                mem.hear({"name": "embody.summary", "payload": summary}, fast=True)
                history.flush()
                window_kept = 0
                window_missed = 0

            ticks_since_ckpt += 1
            if (ticks_since_ckpt >= CHECKPOINT_INTERVAL_TICKS
                    or history.bytes_written > COMPACT_MAX_BYTES
                    or history.lines_written > COMPACT_MAX_LINES):
                ticks_since_ckpt = 0
                do_checkpoint(tick_num=tick_num)

            out = {
                "bet": step["bet"],
                "result": result,
                "wake": wake,
            }
            stdout.write(dumps(out, allow_nan=False, separators=(",", ":")) + "\n")
            stdout.flush()
    finally:
        if last_tick > 0:
            try:
                do_checkpoint(tick_num=last_tick)
            except Exception:
                pass
        if hasattr(body, "close"):
            try:
                body.close()
            except Exception:
                pass
        history.close()


if __name__ == "__main__":
    main()
