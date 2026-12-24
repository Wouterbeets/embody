# `lean_adapter.py`

## Role & Problem Solved
Robotics adapter wrapping verbatim `embody.Loop` for 500 Hz continuous control. Adds dot-path/index field lookup, continuous/range/delta predicates, multi-channel routing (`body` vs `async`/non-`body` `owns`), `every` tick-gating, `maintain` invariants, `fail` falsifiers, preemption with hysteresis, `allow_unbet` fallback, and bounded trust decay.

## What Actually Worked (Keep the idea)
- **Clean preemption without trust poisoning**: preempted bets get `obs['void'] = True` (neutral cancel), except `not (now and not o['maintain'])` ensures a bet whose expectation came true on its final/bow-out tick still gets credited as kept.
- **`maintain` + `fail` early exit**: `maintain` latches `broke |= not now`, wins only when unbroken for full `within`, and immediately signals `end = True` on break; non-maintain `fail` predicates (e.g. mid-strategy fall) resolve immediately as a miss instead of burning remaining `within` ticks.
- **Windowed trust (`cap = 20`)**: proportionally rescales `[kept, missed]` (floor `1` each) once total exceeds 20, preventing permanent starvation of repaired skills.
- **Rich predicates**: `>=`, `>`, `<=`, `<`, `==`, `!=`, `approx`/`tol` (`1e-3`), `in`, and `delta_ge`/`delta_le` anchored at bet open; `MARGIN = 0.08` reduces preemption thrashing.

## What Was Hacky / Broken (Do NOT repeat)
- **Preemption asymmetry bug**: non-maintain preemption checked `want * trust(challenger) > o['want']` — comparing challenger's *trust-weighted* value against incumbent's *raw* `want` (ignoring incumbent's low trust), making failing high-`want` skills hard to preempt.
- **Hardcoded sentinel hack in `held()`**: treated `{'valid': True}` and `{'body.valid': True}` as always already-held to force them onto `allow_unbet` fallback (which tie-broke alphabetically and bypassed trust).
- **Replay double-crediting & incompleteness**: `apply_event()` folded both `embody.result` and `embody.wake` (doubling waking misses) and never restored `open` bets or `stats`.

## Refactor Target
Keep wrapping verbatim `embody.py`, but fix preemption to compare symmetric trust-weighted values (`challenger_val > incumbent_val + MARGIN`), replace sentinel `allow_unbet` hacks with explicit fallback modes, and fold only canonical single-settlement events on replay.
