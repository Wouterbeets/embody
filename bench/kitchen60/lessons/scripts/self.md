# `self.py`

## Role & Problem Solved
Event-sourced state container ("Self") folding an append-only history into live registries (`events`, `commands`, `views`, `intents`), upgraded for 500 Hz execution with warm snapshot restore, `fast=True` non-copying appends, `absorb()` for inbox batches, and `count_raw_events()` for skipped no-ops.

## What Actually Worked (Keep the idea)
- Strict event canonicalization (`^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$`, `by`, `via`, `name`, `payload`) and clean CQRS split: pure fold views (`initial`/`update`/`answer`) vs commands returning `(answer, [events])` committed under `via='command/<name>'`.
- Incremental boot (`snapshot` + `replay_events`) avoids O(N) tick-0 replay on warm restarts while `evolve()` updates metadata incrementally on every append.
- `via == 'account'` isolation prevents foreign `account.received` payloads from registering or retiring local commands, views, or intents.
- `fast=True` bypasses `json.loads(json.dumps(payload))` deep copy on hot 500 Hz telemetry writes.

## What Was Hacky / Broken (Do NOT repeat)
- `PythonViewExecutor` runs `exec()` with full `__builtins__` on every view/command call with zero bytecode caching; `read()` splits globals/locals dicts (breaking recursive/helper calls in Python 3).
- `_clone_state()` only shallow-copies top-level dicts, and `fast=True` leaves caller-owned payload dicts mutable after commit.
- `count_raw_events()` mutates `state['events']` out-of-band, making event totals fragile across checkpoint/replay boundaries.
- `view('log')` materializes the entire cold gzip archive into RAM; `absorb()` fails an entire batch if one event is malformed.

## Refactor Target
Assign monotonic `seq` IDs in the single log writer, keep `evolve()` limited to control-plane events with immutable specs, cache compiled view code in a single namespace, and make `log` windowed/streaming.
