# `prim_wake.py`

## Role & Problem Solved
Last-resort meta-reflex (`WakePrim`) that escalates to the Mind (`embody.wake` with `wake: "call_mind"`) when autonomous skills fail beyond plausible chance, while separately detecting unrecoverable arm-clipping physics jams (`body.arm_jam`).

## What Actually Worked (Keep the idea)
- **Pre-trouble frozen prior**: caches baseline trust at episode trouble start (`min(0.8, loop.trust(id))`) so ongoing misses don't erode trust and deafen the alarm mid-crisis, while capping at `0.8` prevents a single fluke failure from paging the Mind.
- **Bayesian surprise + quadratic restart backoff**: accumulates `luck *= (1 - p)` against `ABSURD = 0.01`, raising the threshold to `0.01 ** (1 + calls)` after each prior unsuccessful Mind wake.
- **Stall & recovery accounting**: penalizes `luck *= 0.5` on `60 s` without a finished task pass, `3` failed nav walks without a finished pass (kept walks do *not* reset `stuck`), and every fall after the first; tracks `get_up` separately (resetting on kept `get_up`).
- **Arm-jam mute**: detects arm joints `15..28` exceeding `[q_min - 0.3, q_max + 0.3]` rad for `> 2.0 s`, emits `body.arm_jam` once, and suppresses `call_mind` while jammed.

## What Was Hacky / Broken (Do NOT repeat)
- **Single-slot `self.p` clobber bug**: `self.p = {bet["id"]: ...}` replaced the whole dict instead of inserting a key, dropping tracked task bets whenever `get_up` ran (and vice versa).
- **Brittle bet & robot hardcoding**: detected task attempts via `"task.idx" in bet["expect"]` and hardcoded joint slice `15..28` and skill names.
- **Conflated fall counting & permanent mute**: counted `bool(r["kept"])` on `get_up` instead of actual falls; `called = True` permanently muted the alarm until restart even after a live Mind install.
- **Hidden disk side-effect**: mutated `task_note(calls=...)` directly inside `step()`.

## Refactor Target
Preserve the frozen-prior surprise math, backoff (`0.01^(1+calls)`), stall penalties, and arm-jam mute; fix `self.p[id] = ...`, tag bets with explicit roles (`attempt`/`recovery`/`nav`), inject persistence cleanly, and re-arm the reflex on explicit Mind-ack / install events.
