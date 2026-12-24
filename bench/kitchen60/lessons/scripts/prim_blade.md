# `prim_blade.py`

## Role & Problem Solved
500 Hz 6-DOF damped least-squares (DLS) arm IK (`blade_ik_step`) and hand-orientation frame constructor (`blade_axes`) controlling both fingertip position and full 3-DOF palm orientation for counter sweeping ("blade") and oriented handle/drawer reaches.

## What Actually Worked (Keep the idea)
- **Exact damped nullspace posture projection**: builds 6×7 weighted Jacobian `[J_lin; W_ROT·J_ang]` (`W_ROT = 0.16`), subtracts `J·bias` from 6D error `e` where `bias = rest_k·(rest - q)` (`rest_k = 0.02`), solves `(J Jᵀ + 0.0012 I) y = e - J·bias`, and applies `dq = bias + Jᵀ y` — cleanly giving `dq = (I - J⁺J) bias + J⁺ e` in 6×6 space.
- **Elbow-out redundancy preference**: default `REST = (0, ±0.35, 0, 0.6, 0, 0, 0)` (or latched initial posture in `reach` mode) keeps the 1-DOF redundant arm in a consistent elbow-out branch away from the torso.
- **Proportional error capping**: uniformly scales the 6D error when `max(|e[:3]|) > 0.05 m` so orientation error cannot overwhelm translation during large moves, plus per-joint `±step` clamp (`0.12` default, `0.012 rad/tick` in servo).
- **Branch-free SO(3) axis error & intuitive `blade_axes(yaw, pitch, roll)`**: `w = 0.5 · Σ(have_i × target_i)` is fast and singularity-free near small angles; `blade_axes` cleanly parameterizes heading, downward pitch, and palm roll (`roll > 0` dips thumb/right edge for front-rim pushes; `roll = -1.5` lays palm flat for drawer pressing).

## What Was Hacky / Broken (Do NOT repeat)
- **180° SO(3) equilibrium & elbow-branch local minima**: `Σ(h_i × t_i)` vanishes at 180° error and under-drives large rotations; entering `blade` IK directly from `lift_wps` traps in a folded local minimum, forcing callers to prepend a magic `READY` joint pose.
- **Constant scalar damping & pivotless `solve_n`**: fixed `DAMP = 0.0012` ignores manipulability, risking large joint velocities near singularities unless externally throttled by tiny `step=0.012` and `STRAIGHT=1.28`.
- **Rigid 6D weighting & hardcoded tip point**: single scalar `W_ROT = 0.16` cannot relax unconstrained axes (e.g. free roll when pushing), waist is frozen out of IK, and `L/R_TIP_OFFSET` (`0.191 m`) is hardcoded—forcing callers to fake fingertip offsets when contacting with palm, thumb, or proximal fingers.

## Refactor Target
Build a unified SE(3) DLS/QP IK step accepting: (1) arbitrary tool/contact-frame offset (palm, fingertip, hook, pinch midpoint), (2) per-axis 6D weights `[wx, wy, wz, wrx, wry, wrz]` (handling 3-, 5-, and 6-DOF control in one solver), (3) exact quaternion-log / axis-angle SO(3) error, (4) manipulability-adaptive damping `λ(σ_min)` + explicit joint-limit/self-collision repulsion, and (5) optional waist coupling.
