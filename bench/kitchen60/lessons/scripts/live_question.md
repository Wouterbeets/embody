# `live_question.py`

## Role & Problem Solved
Non-blocking task-boundary adapter (`Ear`) used in the frozen-body circuit to stream scalar incident packets (`/state/signals.jsonl`) to an external stateless LLM and apply bounded `rescan` / `alternate` nudges from `/state/recommendation.json`.

## What Actually Worked (Keep the idea)
- **Fail-closed isolation**: `safe()` catches any exception, latches `faulted = True`, emits `adapter_error`, and disables the adapter so external advisory plumbing can never crash or stall the 500 Hz loop.
- **Physical stability gates**: only intervenes when valid, upright (`>= 0.94`, `z >= 0.66`), not in `step_catch`/`get_up`/`unhook_arms`, and idle between task rungs.
- **Structured incident telemetry**: emitting `invalid`, `fall`, `question`, `jam`, `miss`, and `no_attempt` (`22500` ticks = 45 s) events into a lightweight stream makes post-hoc diagnosis cheap.

## What Was Hacky / Broken (Do NOT repeat)
- **1-tick `choice.changed` illusion (K2 pitfall)**: judged success solely from `nav_bus['goal_key']` on the next tick — never verifying heading change, settling, or actual execution handoff.
- **Ephemeral `tr.blocked` revert race**: bumping `tr.blocked` in `before()` and reverting it in `after()` caused `alternate` to silently evaporate if a nav/balance tick intervened.
- **Attempt-equality self-discard**: discarded slow replies whenever the body started its next retry, starving `alternate` uptake.
- **Deep private coupling**: reached into `task_rungs[:2]` internals (`_snagged`, `_pick_strategy`, `_afresh`, `doubt`, `blocked`, `views`, `judge`).

## Refactor Target
In this fresh 60-kitchen harness, Opus has full code/sim/GPU/install authority rather than 3-button nudges. Keep only the clean **structured incident telemetry stream** (with heading, settling, and handoff outcome fields) so the full Mind wakes with crisp diagnostic facts.
