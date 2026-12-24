# `l1_catch.py`

## Role & Problem Solved
Always-on 500 Hz capture-point fall detector and involuntary capture-step reflex designed to arrest sudden pushes or trips before a fall completes.

## What Actually Worked (Keep the idea)
- **Whole-body capture point vs support convex hull:** `OMEGA = 3.797 s⁻¹` (`z_c ≈ 0.68 m`), horizontal CoM offset (`mass_offset()`), EMA offset velocity (`α=0.12`), `ξ = p_xy + o_xy + (v_pelv + v_o) / ω`. Support hull from 4 sole corners (`heel=-0.05, toe=+0.12, half_w=±0.03 m`) for every foot with `fn > 15 N` or `z < 0.05 m`, giving signed `hull_margin`, outward normal, and `v_out`.
- **Lead-compensated tilt & context-aware debounce gates:** `tilt_pred = hypot(pitch + 0.16*wy, roll + 0.16*wx)` with separate thresholds per context (`stand`, `stop`, `gait`, `transit`, `reach`) and `0.60 s` refractory period (`1.8×` wider gates).
- **Wedge timeout (`GIVE_UP = 5.0 s`, `MUTE = 8.0 s`):** prevents infinite capture stepping when pinned against furniture.

## What Was Hacky / Broken (Do NOT repeat)
- **Catch preemption & dead-zone bug:** `motor.py` dropped ALL other rungs while `catch` was active, blocking `GetUpRung` in `[0.42, 0.55] m` and causing 84/85 fall clips to switch straight to `get_up` without recording a catch settlement.
- **Bet-voiding disabled the `reach` gate:** suppressing task rungs voided their bets, so `motor.py` disabled `catch.task_ids = frozenset()`, leaving manipulation unguarded.
- **Stale state on invalid telemetry:** skipping `catch.propose()` on `valid=False` without calling `catch.reset()` caused stale re-preemption on recovery.
- **Wrong snag vector:** `motor.py` passed vertical `axes[2]` instead of horizontal travel direction to `snags.caught()`.

## Refactor Target
Train push/trip recovery natively inside a unified GPU whole-body locomotion policy (via random impulses & obstacle trips during RL). Keep `ξ` / `hull_margin` / `tilt_pred` strictly as a clean L0 **stability estimator** for mode transitions and telemetry, with zero dead zones (`safe_damp > getup > loco/recovery > task`).
