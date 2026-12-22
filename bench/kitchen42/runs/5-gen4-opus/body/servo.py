#!/usr/bin/env python3
"""500 Hz servo entrypoint with incremental checkpointing & lossless cold gzip rotation.

Preserves honest append-only Self/Loop memory and FULL tick-0 cold replayability
by rotating evicted lines from hot events.jsonl into /state/archive/seg-NNNN.jsonl.gz
(compressed asynchronously in a background thread so 500 Hz ticks never stall),
while keeping hot events.jsonl < 512 KiB, warm boot < 5 ms, and per-tick RTT < 0.20 ms.
"""
import gzip
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

from lean_adapter import LeanLoop as Loop
from motor import Body
from self import PythonViewExecutor, Self

STATE_DIR = Path(os.environ.get("SELF_HOME", "/state"))
EVENTS_PATH = STATE_DIR / "events.jsonl"
CHECKPOINT_PATH = STATE_DIR / "checkpoint.json"
ARCHIVE_DIR = STATE_DIR / "archive"
INBOX_DIR = STATE_DIR / "inbox"    # Mind drops canonical event batches here; servo is the ONLY log writer

# Compaction & logging budgets
COMPACT_MAX_BYTES = 512 * 1024     # rotate hot events.jsonl once > 512 KiB
COMPACT_MAX_LINES = 2000           # or > 2000 lines
COMPACT_KEEP_TAIL = 150            # keep most recent 150 events directly in hot events.jsonl
CHECKPOINT_INTERVAL_TICKS = 10000  # checkpoint every 20 s at 500 Hz
SUMMARY_INTERVAL_TICKS = 500       # emit 1 Hz compact telemetry summary
WAKE_MIN_GAP_TICKS = 100           # rate-limit repeated identical wakes to 5 Hz

_SEG_RE = re.compile(r"^seg-(\d+)\.jsonl(\.gz)?$")


def _is_raw_noop_line(line: str) -> bool:
    return (
        '"name":"embody.step"' in line
        and '"bet":null' in line
        and '"result":null' in line
        and '"wake":null' in line
    )


class ArchivedHistory:
    """Append-only JSONL history with lossless cold gzip segment rotation.

    Exact partition invariant:
      concat(archive/seg-0001..seg-NNNN, hot events.jsonl) == complete event stream
      with ZERO dropped events and ZERO duplicated events.
    """

    def __init__(self, path: Path, archive_dir: Path | None = None):
        self.path = path
        self.archive_dir = archive_dir or (path.parent / "archive")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

        st = self.path.stat()
        self.bytes_written = st.st_size
        self.inode = st.st_ino
        self.lines_written = 0

        self._next_seg = self._scan_next_seg()
        self._fp = self.path.open("a", encoding="utf-8", buffering=65536)

        self._gz_queue: queue.Queue[Path | None] = queue.Queue()
        self._gz_thread = threading.Thread(
            target=self._compress_worker, name="seg-gzip", daemon=True
        )
        self._gz_thread.start()

        # Compress any leftover uncompressed staging segments from a prior crash
        for seg_path in self._list_uncompressed_segments():
            self._gz_queue.put(seg_path)

    def _list_segments(self):
        """Return sorted list of unique segment paths (preferring .jsonl.gz over .jsonl)."""
        by_num: dict[int, Path] = {}
        if not self.archive_dir.exists():
            return []
        for entry in self.archive_dir.iterdir():
            m = _SEG_RE.match(entry.name)
            if not m:
                continue
            num = int(m.group(1))
            is_gz = bool(m.group(2))
            if num not in by_num or is_gz:
                by_num[num] = entry
        return [by_num[k] for k in sorted(by_num)]

    def _list_uncompressed_segments(self):
        out = []
        if not self.archive_dir.exists():
            return out
        for entry in sorted(self.archive_dir.iterdir()):
            m = _SEG_RE.match(entry.name)
            if m and not m.group(2):
                gz_peer = entry.with_suffix(".jsonl.gz")
                if gz_peer.exists():
                    try:
                        entry.unlink()
                    except OSError:
                        pass
                else:
                    out.append(entry)
        return out

    def _scan_next_seg(self) -> int:
        mx = 0
        if self.archive_dir.exists():
            for entry in self.archive_dir.iterdir():
                m = _SEG_RE.match(entry.name)
                if m:
                    num = int(m.group(1))
                    if num > mx:
                        mx = num
        return mx + 1

    def _compress_worker(self):
        while True:
            raw_path = self._gz_queue.get()
            if raw_path is None:
                self._gz_queue.task_done()
                break
            try:
                if raw_path.exists():
                    gz_path = raw_path.with_suffix(".jsonl.gz")
                    tmp_gz = raw_path.with_suffix(".jsonl.gz.tmp")
                    with raw_path.open("rb") as src, gzip.open(tmp_gz, "wb", compresslevel=1) as dst:
                        while True:
                            chunk = src.read(262144)
                            if not chunk:
                                break
                            dst.write(chunk)
                    os.replace(tmp_gz, gz_path)
                    try:
                        raw_path.unlink()
                    except OSError:
                        pass
            except Exception as exc:
                print(f"servo: archive gzip warning ({raw_path.name}): {exc}", file=sys.stderr, flush=True)
            finally:
                self._gz_queue.task_done()

    def _iter_file_lines(self, p: Path):
        if p.name.endswith(".gz"):
            with gzip.open(p, "rt", encoding="utf-8") as fh:
                for line in fh:
                    yield line
        else:
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    yield line

    def __iter__(self):
        """Full tick-0 lossless iteration over all archived segments + hot events.jsonl."""
        self.flush()
        for seg in self._list_segments():
            for line in self._iter_file_lines(seg):
                s = line.strip()
                if s:
                    yield json.loads(s)
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    yield json.loads(s)

    def replay_hot_from(self, offset: int = 0):
        """Incremental replay from byte offset in hot events.jsonl."""
        skipped_noop = 0
        events = []
        hot_lines = 0
        with self.path.open("r", encoding="utf-8") as fh:
            if offset > 0:
                fh.seek(offset)
            for line in fh:
                hot_lines += 1
                if _is_raw_noop_line(line):
                    skipped_noop += 1
                    continue
                s = line.strip()
                if not s:
                    continue
                try:
                    events.append(json.loads(s))
                except json.JSONDecodeError:
                    continue
            end_offset = fh.tell()
        st = self.path.stat()
        self.bytes_written = end_offset
        self.inode = st.st_ino
        if offset == 0:
            self.lines_written = hot_lines
        else:
            # Estimate total hot lines conservatively when starting mid-file
            self.lines_written = COMPACT_KEEP_TAIL + hot_lines
        return events, skipped_noop, end_offset

    def replay_cold_all(self):
        """Full tick-0 cold replay from all archive segments + hot events.jsonl.

        Returns (events, total_skipped_noop, hot_skipped_noop, end_offset).
        """
        arch_skipped = 0
        events = []
        for seg in self._list_segments():
            for line in self._iter_file_lines(seg):
                if _is_raw_noop_line(line):
                    arch_skipped += 1
                    continue
                s = line.strip()
                if not s:
                    continue
                try:
                    events.append(json.loads(s))
                except json.JSONDecodeError:
                    continue
        hot_ev, hot_skip, end_offset = self.replay_hot_from(0)
        events.extend(hot_ev)
        return events, arch_skipped + hot_skip, hot_skip, end_offset

    def append(self, batch):
        if not batch:
            return []
        for event in batch:
            s = json.dumps(event, allow_nan=False, separators=(",", ":"))
            self._fp.write(s + "\n")
            self.bytes_written += len(s) + 1
            self.lines_written += 1
        return list(batch)

    def flush(self):
        self._fp.flush()

    def rotate_compact(self, evict_all: bool = False):
        """Move evicted hot lines into a crash-safe archive segment and shrink hot events.jsonl.

        Returns the rotated segment number (or None if nothing was evicted).
        Does NOT fabricate or append any marker event; caller appends checkpoint via Self.hear().
        """
        self._fp.flush()
        self._fp.close()
        seg_num = None
        try:
            if evict_all:
                if self.path.stat().st_size > 0:
                    seg_num = self._next_seg
                    self._next_seg += 1
                    raw_seg = self.archive_dir / f"seg-{seg_num:04d}.jsonl"
                    os.replace(self.path, raw_seg)
                    self.path.touch()
                    self._gz_queue.put(raw_seg)
                self.lines_written = 0
            else:
                with self.path.open("r", encoding="utf-8") as fh:
                    lines = fh.readlines()
                if len(lines) > COMPACT_KEEP_TAIL:
                    cut = len(lines) - COMPACT_KEEP_TAIL
                    evicted = lines[:cut]
                    kept = lines[cut:]

                    seg_num = self._next_seg
                    self._next_seg += 1
                    raw_seg = self.archive_dir / f"seg-{seg_num:04d}.jsonl"
                    tmp_seg = self.archive_dir / f"seg-{seg_num:04d}.jsonl.tmp"
                    with tmp_seg.open("w", encoding="utf-8") as sfh:
                        sfh.writelines(evicted)
                    os.replace(tmp_seg, raw_seg)

                    tmp_hot = self.path.with_suffix(".jsonl.tmp")
                    with tmp_hot.open("w", encoding="utf-8") as hfh:
                        hfh.writelines(kept)
                    os.replace(tmp_hot, self.path)

                    self._gz_queue.put(raw_seg)
                    self.lines_written = len(kept)
                else:
                    self.lines_written = len(lines)
        finally:
            st = self.path.stat()
            self.bytes_written = st.st_size
            self.inode = st.st_ino
            self._fp = self.path.open("a", encoding="utf-8", buffering=65536)
        return seg_num

    def wait_archive(self, timeout: float = 3.0):
        """Wait briefly for background gzip jobs to complete."""
        deadline = time.monotonic() + timeout
        while self._gz_queue.unfinished_tasks > 0 and time.monotonic() < deadline:
            time.sleep(0.01)

    def close(self):
        try:
            self._fp.flush()
            self._fp.close()
        except Exception:
            pass
        try:
            self._gz_queue.put(None)
            self._gz_thread.join(timeout=2.0)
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


_VIEW_TASK_PROGRESS = """
def initial():
    return {
        "inherited_from": None,
        "tasks_seen": {},
        "last_task": None,
        "last_phase": None,
        "peak_z": 0.0,
        "peak_up": 0.0,
        "best_stand_s": 0.0,
        "milestones": [],
        "jepa": {},
    }

def update(k, ev):
    name = ev.get("name", "")
    p = ev.get("payload")
    if not isinstance(p, dict):
        return k
    if name == "account.received":
        k["inherited_from"] = p.get("from")
    elif name == "embody.milestone":
        ph = p.get("phase")
        k["last_phase"] = ph
        k["milestones"].append({"tick": p.get("tick"), "phase": ph, "note": p.get("note", "")})
        if len(k["milestones"]) > 12:
            k["milestones"] = k["milestones"][-12:]
    elif name == "embody.summary":
        z = float(p.get("z", 0.0))
        up = float(p.get("up", 0.0))
        if z > k["peak_z"]:
            k["peak_z"] = round(z, 4)
        if up > k["peak_up"]:
            k["peak_up"] = round(up, 4)
        ctrl = p.get("ctrl")
        if isinstance(ctrl, dict):
            t = ctrl.get("task")
            if t:
                k["last_task"] = t
                k["tasks_seen"][t] = max(int(k["tasks_seen"].get(t, 0)), int(ctrl.get("t_att", 0)) + 1)
            if ctrl.get("phase"):
                k["last_phase"] = ctrl["phase"]
            bs = float(ctrl.get("best_st", 0.0))
            if bs > k["best_stand_s"]:
                k["best_stand_s"] = round(bs, 1)
            if "jc" in ctrl or "jag" in ctrl:
                k["jepa"] = {"competence": ctrl.get("jc"), "action_gain": ctrl.get("jag")}
    return k
"""

_VIEW_SUBSTRATE_HEALTH = """
def initial():
    return {
        "summaries": 0,
        "valid_summaries": 0,
        "kept_ticks": 0,
        "missed_ticks": 0,
        "wakes": 0,
        "checkpoints": 0,
        "last_archived_seg": 0,
    }

def update(k, ev):
    name = ev.get("name", "")
    p = ev.get("payload")
    if not isinstance(p, dict):
        return k
    if name == "embody.summary":
        k["summaries"] += 1
        if p.get("valid", True):
            k["valid_summaries"] += 1
        k["kept_ticks"] += int(p.get("kept_1s", 0))
        k["missed_ticks"] += int(p.get("missed_1s", 0))
    elif name == "embody.wake":
        k["wakes"] += 1 + int(p.get("suppressed", 0))
    elif name in ("embody.checkpoint", "checkpoint.compacted"):
        k["checkpoints"] += 1
        seg = p.get("archived_seg")
        if isinstance(seg, int) and seg > k["last_archived_seg"]:
            k["last_archived_seg"] = seg
    return k
"""


_VIEW_RUNG_TRUST = """
def initial():
    return {
        "rungs": {},
        "transitions": [],
        "fallback_count": 0,
        "last_active": None,
    }

def update(k, ev):
    name = ev.get("name", "")
    p = ev.get("payload")
    if not isinstance(p, dict):
        return k
    if name in ("embody.result", "embody.wake"):
        res = p.get("result")
        items = res if isinstance(res, list) else ([res] if isinstance(res, dict) else [])
        for r in items:
            rid = r.get("id")
            if not rid:
                continue
            row = k["rungs"].get(rid) or {"kept": 0, "missed": 0, "trust": 0.5}
            if r.get("kept"):
                row["kept"] += 1
            else:
                row["missed"] += 1
            if "trust" in r:
                row["trust"] = round(float(r["trust"]), 3)
            k["rungs"][rid] = row
    elif name == "rung.transition":
        k["last_active"] = p.get("to")
        if p.get("wake") == "miss":
            k["fallback_count"] += 1
        k["transitions"].append({
            "tick": p.get("tick", 0),
            "from": p.get("from"),
            "to": p.get("to"),
            "wake": p.get("wake"),
            "mm": p.get("mm"),
            "z": p.get("z"),
        })
        if len(k["transitions"]) > 15:
            k["transitions"] = k["transitions"][-15:]
    elif name == "embody.summary":
        tr = p.get("rung_trust")
        if isinstance(tr, dict):
            for rid, row in tr.items():
                if isinstance(row, dict) and "trust" in row:
                    cur = k["rungs"].get(rid) or {"kept": 0, "missed": 0, "trust": 0.5}
                    cur["trust"] = row["trust"]
                    k["rungs"][rid] = cur
    return k
"""


def drain_inbox(mem: Self, limit: int = 4):
    """Single-writer concurrency: the Mind never appends to events.jsonl (that would desync
    bytes_written / checkpoint offsets / rotation). It atomically renames *.jsonl batches into
    /state/inbox; the servo absorbs them here at 1 Hz, in name order, then unlinks them."""
    try:
        names = sorted(n for n in os.listdir(INBOX_DIR) if n.endswith(".jsonl"))
    except OSError:
        return 0
    done = 0
    for name in names[:limit]:
        p = INBOX_DIR / name
        try:
            events = [json.loads(s) for s in p.read_text(encoding="utf-8").splitlines() if s.strip()]
            mem.absorb(*events)
            done += len(events)
        except Exception as exc:
            print(f"servo: inbox reject {name}: {exc}", file=sys.stderr, flush=True)
            try:
                os.replace(p, INBOX_DIR / (name + ".rejected"))
            except OSError:
                pass
            continue
        mem.history.flush()
        try:
            os.unlink(p)
        except OSError:
            pass
    return done


def _ensure_self_views_and_intents(mem: Self):
    """Idempotently register core Self views and mission intents in append-only history."""
    if "task_progress" not in mem.views:
        mem.make(
            "view",
            "task_progress",
            "Fold milestones and 1 Hz summaries into per-task attempts, posture peaks, and JEPA metrics",
            _VIEW_TASK_PROGRESS,
            brief=True,
        )
    if "substrate_health" not in mem.views:
        mem.make(
            "view",
            "substrate_health",
            "Fold checkpoints, wakes, and summaries into 500 Hz substrate and archive integrity metrics",
            _VIEW_SUBSTRATE_HEALTH,
            brief=True,
        )
    if "rung_trust" not in mem.views:
        mem.make(
            "view",
            "rung_trust",
            "Fold embody.result, embody.wake, and rung.transition into per-rung trust and conditional fallback history",
            _VIEW_RUNG_TRUST,
            brief=True,
        )
    if "substrate_500hz" not in mem.intents:
        mem.want(
            "substrate_500hz",
            "Maintain 500 Hz servo with bounded hot log and lossless cold gzip replayability",
        )
    if "stand_unsupported" not in mem.intents:
        mem.want(
            "stand_unsupported",
            "Achieve and sustain valid feet-only unsupported standing under real gravity",
        )
    if "solve_kitchen_8" not in mem.intents:
        mem.want(
            "solve_kitchen_8",
            "Complete all 8 RoboCasa kitchen tasks cleanly from unsupported standing",
        )


def main():
    t0 = time.monotonic()
    history = ArchivedHistory(EVENTS_PATH, ARCHIVE_DIR)
    ckpt = _load_checkpoint(CHECKPOINT_PATH)

    # Validate warm checkpoint against current hot events.jsonl inode & size;
    # fall back cleanly to lossless cold replay from archive/seg-* + hot events.jsonl.
    warm_ok = False
    if ckpt is not None:
        ckpt_offset = int(ckpt.get("events_offset", -1))
        ckpt_ino = ckpt.get("events_ino")
        if (
            0 <= ckpt_offset <= history.bytes_written
            and (ckpt_ino is None or ckpt_ino == history.inode)
        ):
            warm_ok = True

    exec_impl = PythonViewExecutor()
    if warm_ok:
        replay_events, skipped_noop, _ = history.replay_hot_from(int(ckpt["events_offset"]))
        hot_skipped_noop = skipped_noop
        mem = Self(
            history,
            execute=exec_impl,
            by="servo",
            snapshot=ckpt.get("self"),
            replay_events=replay_events,
        )
        mode_tag = "warm"
    else:
        replay_events, skipped_noop, hot_skipped_noop, _ = history.replay_cold_all()
        mem = Self(
            history,
            execute=exec_impl,
            by="servo",
            snapshot=None,
            replay_events=replay_events,
        )
        mode_tag = "cold"

    mem.count_raw_events(skipped_noop)
    _ensure_self_views_and_intents(mem)
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    drain_inbox(mem, limit=64)
    history.flush()

    loop = Loop()
    if warm_ok and "loop" in ckpt:
        loop.restore(ckpt["loop"])
    if skipped_noop:
        loop.stats["ticks"] += skipped_noop
    for ev in replay_events:
        loop.apply_event(ev)

    body = Body()
    body.loop = loop
    if ckpt and "body" in ckpt and hasattr(body, "restore_state"):
        try:
            body.restore_state(ckpt["body"])
        except Exception as exc:
            print(f"servo: body restore warning: {exc}", file=sys.stderr, flush=True)

    def do_checkpoint(tick_num=0, force_compact=False, evict_all=False):
        need_compact = (
            force_compact
            or history.bytes_written > COMPACT_MAX_BYTES
            or history.lines_written > COMPACT_MAX_LINES
        )
        if need_compact:
            seg_num = history.rotate_compact(evict_all=evict_all)
            if seg_num is not None or evict_all:
                mem.hear(
                    {
                        "name": "embody.checkpoint",
                        "payload": {
                            "tick": tick_num,
                            "archived_seg": seg_num,
                            "events_total": mem.state["events"] + 1,
                            "loop": loop.snapshot(),
                        },
                    },
                    via="checkpoint",
                    fast=True,
                )
        history.flush()
        snap = {
            "version": 2,
            "tick": tick_num,
            "events_ino": history.inode,
            "events_offset": history.bytes_written,
            "self": mem.snapshot(),
            "loop": loop.snapshot(),
        }
        if hasattr(body, "save_state"):
            try:
                snap["body"] = body.save_state()
            except Exception:
                pass
        _save_checkpoint(CHECKPOINT_PATH, snap)

    # Immediately archive oversized legacy r000 log into seg-0001.jsonl.gz (lossless!)
    if history.bytes_written > COMPACT_MAX_BYTES or hot_skipped_noop > 0:
        do_checkpoint(
            tick_num=loop.stats.get("ticks", 0),
            force_compact=True,
            evict_all=(hot_skipped_noop > 0),
        )

    boot_ms = (time.monotonic() - t0) * 1000.0
    print(
        f"servo: ready ({mode_tag}) in {boot_ms:.1f}ms "
        f"(replayed={len(replay_events)}, skipped_noop={skipped_noop}, total_ev={mem.state['events']}, hot_bytes={history.bytes_written})",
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
                if hasattr(loop, "trust_summary"):
                    summary["rung_trust"] = loop.trust_summary()
                mem.hear({"name": "embody.summary", "payload": summary}, fast=True)
                drain_inbox(mem)
                history.flush()
                window_kept = 0
                window_missed = 0

            ticks_since_ckpt += 1
            if (
                ticks_since_ckpt >= CHECKPOINT_INTERVAL_TICKS
                or history.bytes_written > COMPACT_MAX_BYTES
                or history.lines_written > COMPACT_MAX_LINES
            ):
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
