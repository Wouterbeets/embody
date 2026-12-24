# `prim_balance_reflex.py`

## Role & Problem Solved
The `prim_*`/`rung_*` copy of 500 Hz `squat_manifold`, `balance_reflex`, and `unhook_arms_overlay` (used by `rung_balance.py` and `rung_transit.py`), plus a lateral one-leg `counterweight()` catch reflex.

## What Actually Worked (Keep the idea)
- Same verified `squat_manifold` and `balance_reflex` PD/momentum-arm law as `l0_balance.py`.
- Good biomechanics idea in `counterweight()`: as lateral capture point `cp_l` nears foot half-width `cp_hw - 0.045` (`gain 20.0`), rapidly shorten the opposite leg (`knee +0.5*e`, `hip_p/ank_p -0.25*e`, `hip_r ±0.30*e`) and abduct its arm (`sh_r ±1.0*e`, `elb -0.4*e`) to shift CoP onto the stance foot early.

## What Was Hacky / Broken (Do NOT repeat)
- Divergent duplicate of `l0_balance.py` (`l1_catch.py` called `l0_balance` while `rung_balance`/`rung_transit` called `prim_balance_reflex`).
- **`counterweight()` was dead code at runtime**: checked `derived.get("cp_l")` and `derived["cp_hw"]`, which were never populated anywhere.
- Zeroed-out dead knobs (`ank: 0.0`, `wr: 0.0`) and duplicated kitchen-specific `unhook_arms_overlay` in L0.

## Refactor Target
Merge with `l0_balance.py` into `whole_body.py`; if lateral counterweight is kept, compute `(cp_l, cp_hw)` in `DerivedState` and verify it explicitly.
