# `servo.py`

## Role & Problem Solved
The 500 Hz real-time servo process (`stdin` JSON -> `Body` + `Loop` -> `stdout` JSON) and **sole writer** to `/state/events.jsonl`. Manages warm checkpointing (`checkpoint.json`), lossless cold gzip segment rotation (`archive/seg-NNNN.jsonl.gz`), 1 Hz summaries, wake deduplication, and draining Mind writes from `/state/inbox`.

## What Actually Worked (Keep the idea)
- Single-writer + atomic-rename `/state/inbox` eliminates multi-writer corruption and lock contention on the 500 Hz path (`drain_inbox` absorbs up to 4 files at 1 Hz, 64 at boot; bad files move to `.rejected`).
- Lossless cold archive invariant (`concat(seg-0001..NNNN, hot) == full stream`): background daemon thread compresses rotated segments (`compresslevel=1`, `.tmp` -> `os.replace` -> `unlink`) and recovers leftover raw segments on boot.
- Proven cadences: hot log capped at `512 KiB` or `2000` lines (`COMPACT_KEEP_TAIL = 150`), `SUMMARY_INTERVAL_TICKS = 500` (1 Hz), `CHECKPOINT_INTERVAL_TICKS = 10000` (20 s), `WAKE_MIN_GAP_TICKS = 100` (5 Hz dedup with `suppressed` counter), 64 KiB write buffer flushed at 1 Hz.
- Warm boot verifies `checkpoint.json` (`events_ino` match and `0 <= events_offset <= st_size`) before incremental seek.

## What Was Hacky / Broken (Do NOT repeat)
- **Double-crediting bug**: a waking miss logged `result` in *both* `embody.result` and `embody.wake`; replay folded both, double-counting every waking miss.
- **Dropped outcomes on replay**: suppressing repeated 1-tick `embody.result` outcomes caused cold replay to diverge from live trust scores.
- **500 Hz latency spike + UTF-8 byte-offset bug**: synchronous in-loop hot log rewrite stalls ticks; counting `len(str)` instead of `len(utf8_bytes)` breaks `seek(offset)` on non-ASCII.
- `wake_key` collapsed list-typed `result`s to `None` (suppressing distinct wakes); domain views/intents were hardcoded inside generic servo plumbing.

## Refactor Target
Emit one canonical settlement event per settled bet (never echo `result` into `embody.wake` for replay), track exact UTF-8 byte offsets, rotate via O(1) rename (keep tail in RAM), and separate domain views from servo plumbing.
