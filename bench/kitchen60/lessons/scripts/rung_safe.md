# `rung_safe.py`

## Role & Problem Solved
Layer 1 minimal safety floor (15 lines): applies low-stiffness damping (`safe_damp`) on corrupted/invalid telemetry and gentle posture hold (`safe_hold`) when no higher rung proposes.

## What Actually Worked (Keep the idea)
- **Guaranteed bounded 500 Hz output:** `safe_damp` tracks measured `motors.q` (not stale `q_cmd`) at `0.3× kp / 1.5× kd` on `body.valid == False`, preventing violent jumps after telemetry dropouts.

## What Was Hacky / Broken (Do NOT repeat)
- **Fake maintain-bet churn:** `safe_hold` bet `expect: {"body.valid": True}, maintain: True, within: 10`, trivially succeeding every 20 ms and forcing special-case hacks in `lean_adapter.py`.
- **Passive stiff-board in height gaps:** holding stale `q_cmd` when crouched at `z ∈ [0.55, 0.65] m` provided zero CoM stabilization until tipping over.
- **No reset on fault recovery:** transitioning through `safe_damp` didn't reset stateful walkers/reflexes on `valid: False -> True`.

## Refactor Target
Make `safe_damp` a **pre-arbitration L0 hardware-fault guard** outside the bet loop (calling `reset_all()` on `valid: False -> True`), and eliminate `safe_hold` bet churn via a non-betting default actuator path.
