# `rung_task_base.py`

## Role & Problem Solved
Reusable L2 base class `TaskStrategyRung` managing competing per-task manipulation strategies at 500 Hz: goal publication, alignment gating, arm-servo execution, `embody.Loop` trust fallback, snag/blocked-stance penalization, pre-touch visual steering, and cross-restart task persistence.

## What Actually Worked (Keep the idea)
- **Two-channel goal vs. body separation**: while unaligned, emits 10 Hz `goal_{tname}` (`owns=('goal',)`, `every=50`, `within=15000`, `expect: derived.step_aligned == True`); once aligned (`z >= 0.66`, `upright >= 0.90`, `min_fn >= 65.0`, `cooldown == 0`), emits the 500 Hz `body` bet with `within = max(800, int((total_dur + 1.45) * 500))`.
- **Explicit fall-as-miss bet**: `fail: {"derived.task_fell": True}` (when active and `z < 0.55 or upright < 0.72`) forces Loop to record a MISS instead of voiding the bet on recovery preemption.
- **Height-parametric stances & snag-aware ranking**: `stance_of(strat, z)` solves `y = -sqrt(max(0.33^2, r^2 - (z + up - 1.08)^2))`. Strategy score = `want * loop.trust(id) * 0.5**_lost(s)` combining `blocked[place]`, `min(4.0, 16*snags.depth)`, and ring occlusion. `2` unexplained failed walks triggers `doubt()`.
- **Pre-touch visual steering**: glides fixture frame toward live percept (`<= 0.12 m` gap, `0.10 m/s`) only while `yaw_err <= 0.1` and fingertip is `> 0.075 m` away (freezes once the hand starts moving the fixture).
- **Restart survival**: persists spawn frame (`Frame.facing` handles supine `-z_up` vs standing `+x_fwd`) and task metadata atomically to `$SELF_HOME/cortex/task_origin.json`.

## What Was Hacky / Broken (Do NOT repeat)
- **Dead `prep` scaffolding**: `prep_ok`/`prep_reached`/`prep_done_tick` added complex branching yet 0 of 34 strategies used it.
- **Look-search leaked into base class**: `LOOKS`, `look_around()`, and `sid == "look"` branches coupled generic strategy dispatch to fixture-style visual search.
- **Private Loop coupling & snag lock-in**: probed private `loop._eligible` and froze on `bound` whenever `snags.boxes` was non-empty.
- **Double `servo.reset` & redundant `step`**: called `servo.reset()` and `servo.step()` on every tick prior to handoff, then reset again on handoff.
- **Split fall thresholds**: `z < 0.55 / upright < 0.72` for `task_fell` vs `z < 0.48 / upright < 0.65` in `attach_derived`.

## Refactor Target
Delete dead `prep` scaffolding (or model multi-step subgoals cleanly), extract visual search into a dedicated `SearchBehavior` module, unify fall detection into one predicate, formalize Loop eligibility, and reset the arm servo once at handoff.
