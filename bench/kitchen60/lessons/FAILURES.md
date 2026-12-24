# Verified Empirical Failure Modes & Non-Negotiable Invariants

Read this before designing your first module. Every item below cost hours or ruined multi-kitchen runs in earlier lineages.

---

## 1. Scoring & Simulation Invariants
- **500-consecutive-valid-tick hold is the ONLY real score:** `tasks_done` records the first valid true tick, **not** completion. A task only advances (`holds.json`) after **500 unbroken consecutive valid true ticks** (1.0 s). When holding an open drawer/door, shift body weight slightly back (`HOLD_BACK ≈ -0.03 m`) and freeze measured `q_now` (not saturated `q_cmd`) so body sway doesn't shut the drawer or shove the robot over.
- **Scene reloads supine on every task advance:** Every task begins with the robot lying on the floor. Fast, 100%-reliable floor recovery in cluttered kitchens is the #1 foundation.
- **GPU Dojo ≠ CPU Kitchen:** `dojo_run` uses MuJoCo 4.2 Warp with simplified hull/capsule collision geometry (~1M steps/s). Always validate sim-to-real transfer on CPU MuJoCo 3.3.1 RoboCasa via `sim_run` (or parallel sweeps via `gcp_run`) before calling `./install`.
- **No privileged features:** Never use ground-truth object poses or layout IDs inside the controller. Use only proprioception, 8-ray spatial ring, foot forces, and head-camera retina (`retina.bin`).

## 2. Locomotion & Recovery Failure Modes
- **Height dead zones kill robots:** Legacy had `[0.42, 0.55] m` where `CatchReflex` suppressed `GetUpRung` while stepping uselessly into a fall, and `[0.55, 0.65] m` where neither `GetUpRung` nor `BalanceRung` owned the crouch. Keep one contiguous state hierarchy with zero dead zones.
- **K2 yaw/settling handoff deadlock:** Legacy `rung_transit` only reset leg state on planar moves (`> 0.10 m`), stacked two aim offsets (`-6.2 cm` vs `1.8 cm` tolerance), and had `plant_y (0.079 rad) > yaw_tol (0.045 rad)`. Pure-yaw look turns looped forever (`go -> hold -> go`, 39 consecutive `nav_walk` misses). Always key transit on a full `(goal_id, x, y, yaw, pos_tol, yaw_tol)` revision and inherit plant tolerances directly from the goal.
- **Never contaminate everyday walking with catch gains:** Legacy merged `{**walk, **catch_GAIT, **omni}` leaking emergency `slew=17.18` and `kp_ank=6.79` into normal kitchen navigation, causing K4's 50 falls on `CloseDrawer`.
- **No violent open-loop untangle whips:** Legacy `Whip` fired `7.4× kp` (~732 Nm/rad) blindly when stuck, causing physics rollbacks and invalid ticks. Learn compliant, torque-bounded entrapment escape in `dojo_run` with randomized obstacle boxes.
- **Respect `motor_curve`:** Fading drive torque linearly between `77–88%` (or `83–94%`) of motor rated speeds (`20–37 rad/s`) eliminates velocity-clamp rollbacks (`invalid_ticks`).

## 3. Vision & Grounding Failure Modes
- **Clock alignment beats bigger networks:** Camera frames arrive with pipeline + transport latency. Always maintain a timestamped 250 Hz pose ring (with interpolation!), peek mmap timestamps separately from inference (`cortex_peek`), and reject frames outside the ring span.
- **Never wipe the whole map on latency jitter:** Legacy called `eye.forget()` whenever `|late - drawn| > 0.015 s`, wiping all 3D tracks mid-task. Lock latency once converged.
- **Monocular depth has systematic bias (~-14 cm):** Use anisotropic 3D triangulation (tight cross-ray `SL`, loose along-ray `SD`) + multi-view parallax (`STILL = 4 cm` gate) + `doubt()` uncertainty + tactile depth probing (`feel`) or robust percentile worktop `FrontRange` (never `min(v)` which gets poisoned by one spurious close ray).
- **Skip the 64-byte RETA v1 header & check the seqlock:** Never read `retina.bin` raw without verifying the seqlock (`BUSY_BIT = 1 << 63`) and skipping the 64-byte header.
- **Overhead handles (`z > 1.25 m`, e.g. `OpenCabinet`, `OpenMicrowave`) are invisible at stance:** The head camera is pitched ~48° downward; back up / pitch waist back (`wp ≈ -0.45`) for `SIDES` / `JUDGE` views to triangulate overhead handles and check multi-leaf door state.

## 4. Manipulation & Task Failure Modes
- **Don't mix local `pelvis_angvel` with world vectors:** Always rotate `ω_world = R · ω_local` before computing `ω × r_com`.
- **Don't half-transform `Frame.local()`:** If transforming state into fixture frame, transform ALL Z-coordinates consistently.
- **Guard elbow singularity & torso self-collision:** Keep `elbow <= 1.28 rad` (before `1.4` branch flip), `L_SH_R >= +0.33` / `R_SH_R <= -0.33`, and retract elbow behind torso before lifting arms near counters so the thumb never hooks under a worktop lip.
- **Never let high-gain fingers snag rigidly:** Always tuck thumbs during approach (`open_tucked`), bound finger torque/tracking error, and detect contact/stall cleanly via filtered joint error.
- **Every task needs >= 2 distinct approach strategies:** Legacy `TurnOnMicrowave` had only 1 strategy (`mw_press`), leaving zero fallback on snags.
- **Never bypass `embody.Loop` trust:** Legacy `FixtureTaskRung` ignored `loop.trust()` on `needs`-gated tasks (`OpenMicrowave`, `OpenCabinet`), looping on failing strategies.

## 5. Substrate & Debugging Failure Modes
- **Never double-credit wakes on replay:** Emit one canonical settlement event per bet; never fold both `embody.result` and `embody.wake` for the same miss.
- **Symmetric preemption:** Compare `challenger_want * challenger_trust > incumbent_want * incumbent_trust + MARGIN` — never compare challenger trust-weighted value against incumbent raw `want`.
- **Track UTF-8 byte offsets accurately** when rotating `events.jsonl`, and never leave dead background threads (`prim_jepa`) burning CPU on 500 Hz cores.
- **Always validate `A/A` before `A/B`:** Verify a candidate improves or holds K1/previous kitchens in `sim_run` / `gcp_run` before `./install`.
