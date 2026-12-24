# `l0_balance.py`

## Role & Problem Solved
Standing posture family (`squat_manifold`), closed-loop free-standing reflex (`balance_reflex` / `stand_hold`), CoM-referenced manipulation stance feedback (`ReachBalance`), and sink/countertop arm clearance (`unhook_arms_overlay`).

## What Actually Worked (Keep the idea)
- **`squat_manifold(s ∈ [0, 1])`**: 2-segment continuous squat-to-stand curve:
  - `s=0.0` (deep squat): `hp=-2.05, kn=2.45, ap=-0.84, wp=0.42, hr=0.14, sp=-1.55, el=1.45`
  - `s=0.5` (mid): `hp=-1.45, kn=1.90, ap=-0.80, wp=0.35, hr=0.08, sp=-1.20, el=1.20`
  - `s=1.0` (stand): `hp=-0.32, kn=0.65, ap=-0.36, wp=0.03, hr=0.03`, arms `sp=0.05/0.18, el=1.25/0.60`, `sh_r=±0.22`, `ank_r=∓0.25*hr`.
- **`balance_reflex` (500 Hz, local `pelvis_angvel`)**:
  - `sag = 0.55*pitch + 0.12*ang_y + 0.90*(rel_fwd + 0.02*(1-s)) + 0.25*v_fwd`
  - `lat = 0.45*roll + 0.10*ang_x - 0.80*rel_left - 0.22*v_left - 0.10*(fn_l - fn_r)/(fn_l + fn_r + 30)`
  - Allocation: `ank_p 1.0*sag (±0.35)`, `hip_p 0.35*sag (±0.25)`, `sh_p 1.10*sag (±0.75)` momentum counter-swing, `waist_p -0.30*sag (±0.22)`; `ank_r 1.0*lat (±0.20)`, `hip_r -0.35*lat (±0.18)`, `waist_r -0.30*lat (±0.20)`.
- **`ReachBalance` manipulation gains**: stiffer sagittal (`3.80*(fwd-lean) + 0.65*v_fwd + 0.62*pitch + 0.12*ang_y`) and lateral (`0.78*roll + 0.12*ang_x - 2.30*left - 0.60*v_left - 0.16*dfn/sfn`) allocation.
- **`unhook_arms_overlay`**: 3-phase escape (`<0.65s` wide abduct `sh_r=±2.05`, `<1.35s` overhead fold `sh_p=-1.75, el=1.45`, `<2.0s` side tuck).

## What Was Hacky / Broken (Do NOT repeat)
- **Frame-mixing bug in `ReachBalance.sense()`**: crossed **body-local** `pelvis_angvel` with **world-frame** `(com_w - pelvis_w)` — wrong whenever pelvis yaw ≠ 0! Always rotate `ω_world = R · ω_local` first.
- Duplicated with `prim_balance_reflex.py`; `ReachBalance` and `stand_hold` were dead code while `prim_arm_ik.py` re-implemented balance inline.
- `balance_reflex` regulated pelvis-over-feet instead of whole-body CoM, drifting during arm reaches.

## Refactor Target
Unify with `prim_balance_reflex.py` into `whole_body.py`: one CoM-based balance controller (fixing `ω_world = R · ω_local`) parameterized by mode (`free_stand` vs `manipulation`); move `unhook_arms_overlay` to task recovery.
