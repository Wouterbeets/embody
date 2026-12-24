# `rung_sprint.py`

## Role & Problem Solved
Layer 2 track-task supervisor (38 lines) mapping sprint referee states (`line_up`, `armed`, `running`, `stopping`) into `nav_bus` pose, pace, pass-through, and halt commands.

## What Actually Worked (Keep the idea)
- **Decoupled track phases:** lines up `2.36 m` behind `start_x`, gates sprint launch on `|yaw| < 0.10 rad, |py| < 0.20 m`, sprints toward a far virtual carrot (`finish_x + 6.0 m`) so the runner never decelerates before the tape, and cleanly clears state on falls (`z < 0.48` or `upright < 0.65`).

## What Was Hacky / Broken (Do NOT repeat)
- Side-effecting fake rung (`propose()` always returned `{}`), mutating `nav_bus` inside `attach_derived()`.
- Leaked `nav_bus` fields (`pace`, `through`, `halt`) across task transitions (silently muting `CatchReflex`).
- Broken fallback to `PoseWalker`, which ignored `bus["halt"]`.

## Refactor Target
Not needed for the 8 kitchen tasks unless sprinting is explicitly exercised; if present, emit typed, frame-agnostic velocity/path intents with explicit `on_task_exit` cleanup.
