# `rung_balance.py`

## Role & Problem Solved
Layer 1 unsupported feet-only balance hold (`balance_stand`, `want=0.25`, `maintain=True` over 50 ticks = 0.1 s) and counter/sink arm-clearance recovery (`unhook_arms`, `want=0.93`, `within=1100` = 2.2 s).

## What Actually Worked (Keep the idea)
- **Continuous squat-to-stand recovery on handoff:** infers initial `squat_s` from measured knee angle on entry, rising smoothly at `0.28 /s` only while `upright > 0.88` and `min_fn >= 35 N`, preventing stand-up jolts after crouched landings.
- **Single-support-tolerant standing invariant:** uses total vertical GRF (`sum_fn >= 150 N`, `z >= 0.65 m`, `upright >= 0.88`) plus `0.35 s` fall grace timer so brief foot unloads don't drop balance bets.
- **Arm auto-tuck near counters:** tucks arms when `min_m < 0.33 m` so elbows don't catch counter lips.

## What Was Hacky / Broken (Do NOT repeat)
- Duplicated balance primitives (`prim_balance_reflex` vs `l0_balance`).
- Arbitration hack in `motor.py`: manually clamped `balance_stand["want"] = 0.01` whenever any `task_strategy` proposed.
- Blind open-loop `unhook_arms` blasted `5×` arm stiffness with no jam feedback and unconditionally marked `unhook_done = True` at `2.1 s`.
- **Unprotected `[0.55, 0.65] m` height gap:** `balance_stand` required `z >= 0.65` while `GetUpRung` fired at `z <= 0.55`, leaving intermediate crouches dropping to passive `safe_hold`.

## Refactor Target
Fold quiet standing (`v_cmd = 0`) and lateral push stability into the unified whole-body locomotion policy (keeping `ReachBalance` CoM trim for manipulation), make idle standing a structural default tier (no `want` monkey-patching), and close the `[0.55, 0.65] m` height gap.
