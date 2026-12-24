# `embody.py`

## Role & Problem Solved
Minimal 95-line bet-arbitration kernel ("one observation in, at most one action out"). Evaluates pending action bets against observations, maintains Laplace-smoothed per-skill trust, picks the highest expected-value unsatisfied proposal per subject, and raises `miss` or `empty` wakes using the event log as checkpoint.

## What Actually Worked (Keep the idea)
- Four clean bet primitives: `expect` (nonempty dict), `within` (int ticks `>= 1`), `until` (forces `within = 1` so `expect` is judged immediately), and `void` (cancels bet without mutating score).
- Type-strict equality in `holds()` (`type(a) is type(b) and a == b`) avoids Python `True == 1` / `False == 0` bugs.
- Per-`subject` `pending` map lets independent channels arbitrate concurrently; Laplace prior `[1, 1]` starts every skill at trust `0.5` with value `want * kept / (kept + missed)` (`0 <= want <= 1`).
- Clean completion semantics: `propose(state) is None` means "job done" (no wake), distinct from `{}` / no winner (`wake = 'empty'`).

## What Was Hacky / Broken (Do NOT repeat)
- Per-tick CLI harness spawns two `subprocess` calls per tick — unusable inside a 2 ms (500 Hz) servo budget.
- Unbounded `[kept, missed]` counts accumulate forever with no decay, starving repaired skills and slowing detection of newly broken ones.
- Flat exact-equality `holds()` forced building a synthetic boolean-projection shim (`lean_adapter.py`) just to keep `embody.py` untouched.
- `replay()` assigns `step['bet']` without `.copy()` (mutating event payloads in-place).
- Strict `value > best` with `best = 0` silently rejects `want == 0` fallback bets and tie-breaks implicitly by dict insertion order.

## Refactor Target
Keep the verbatim 95-line `embody.py` kernel intact as the immutable arbitration core (it is part of the baseline contract), and wrap it with a clean, bug-free robotics adapter (no double-crediting, symmetric preemption, bounded trust decay).
