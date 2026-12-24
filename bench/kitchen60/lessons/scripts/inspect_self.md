# `inspect_self.py`

## Role & Problem Solved
Read/write CLI and Python client giving the asynchronous Mind safe access to `Self` while the 500 Hz servo owns `/state/events.jsonl`. Stitches cold archive + hot log + pending inbox for reads, and writes atomic batch files to `/state/inbox` for 1 Hz servo absorption.

## What Actually Worked (Keep the idea)
- **Lock-free single-writer IPC**: writes `{time_ns:020d}-{pid}.jsonl.tmp` and atomically renames (`os.replace`) into `/state/inbox`, guaranteeing chronological ordering without contending with servo offsets or rotation.
- **Read-your-own-writes**: tail-reads pending `/state/inbox` files after `events.jsonl` so back-to-back Mind commands immediately observe their own writes before the servo's 1 Hz drain.
- **Checkpoint fast-path**: validates `checkpoint.json` (`events_ino` + `events_offset`) to initialize `Self` metadata without scanning cold gzip archives; `--hot` gives an explicit hot-only escape hatch.

## What Was Hacky / Broken (Do NOT repeat)
- **TOCTOU race across rotation/drain**: iterating segments -> `events.jsonl` -> inbox without sequence deduplication can drop or duplicate events during rotation or inbox drain.
- **Hidden O(lifetime) cold scan in `brief()`**: invoking `brief=True` views decompressed and re-folded every cold gzip segment from `seg-0001`.
- **Copy-pasted plumbing**: segment regexes and checkpoint validation were duplicated verbatim from `servo.py`.
- **Silent error swallowing & ambiguous CLI**: `_text(arg)` treated any literal string matching an existing filename as a file path.

## Refactor Target
Share one `LogStore` helper between servo and Mind, checkpoint materialized `brief=True` view states inside `checkpoint.json`, deduplicate reads by monotonic writer `seq`, and use explicit CLI flags (`--file` vs literal).
