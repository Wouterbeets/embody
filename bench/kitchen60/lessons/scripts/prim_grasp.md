# `prim_grasp.py`

## Role & Problem Solved
Stateless 500 Hz manipulation overlay helpers: latched start-pose waist/lean compensation (`adapt_posture`), discrete/explicit finger joint targets (`apply_grip_overlay`), and non-mutating per-waypoint arm/waist/finger PD gain scaling (`apply_arm_gains`).

## What Actually Worked (Keep the idea)
- **Exact 7-DOF hand motor indices & sign mirror**:
  - Left hand `29..35`: `29..31` thumb, `32..35` fingers (fingers curl negative, thumb flexes positive on `30,31`).
  - Right hand `36..42`: `36..38` thumb, `39..42` fingers (exact sign-flipped mirror: fingers curl positive, thumb flexes negative on `37,38`).
- **Per-finger `grip_q` shaping + `grip_kp` override**: explicit per-joint targets unlocked real tasks where generic presets failed—half-curled 10 cm sweep cage (`±0.25/±0.55`, `grip_kp=2.5`), deep handle hook (`-0.808/-1.527`, `grip_kp=11.4`), flat-finger/thumb-tucked drawer press (`37=0.7, 39..42=0.12`, `grip_kp=11.0`) vs default `kp=2.5`.
- **Task-phase impedance modulation (`arm_kp_s`, `arm_kd_s`, `waist_y_kp_s`)**: copy-on-override gain scaling lets free-space/sweeps run stiff (`8–11×`) while tactile probing/pressing softens to `4×` without mutating base gain tables.
- **Stance-error compensation concept**: absorbing ±3–5 cm base positioning and yaw error via coordinated waist yaw, CoM lean, and waist pitch avoids expensive corrective foot steps.

## What Was Hacky / Broken (Do NOT repeat)
- **Blind open-loop presets instead of real grasping**: `"close"` (`±0.80` on fingers only) and `"pinch"` have zero contact, force, or slip feedback. Pick-and-place abandoned pinching for a curled-finger rake/sweep (`CURL`), and handle pulls rely on brittle passive hooks that jam or slide off bars.
- **Uncoordinated thumb in `"close"`**: leaving thumb motors (`29..31` / `36..38`) at `0.0` leaves the thumb protruding where it catches under counter lips or blocks handle entry.
- **Unbounded high-gain finger clamping**: running `grip_kp = 5.5–11.4` in pure position control with no torque/error saturation turns tiny misalignments into hard snags and body-destabilizing reaction forces.
- **Task-specific world-frame hacks in Layer 0**: `adapt_faucet` and `adapt_door` hardcode task names, tuned gains, and world `cx/cy` inside a grasp helper while conflicting with `hold_px/hold_py` in `prim_arm_ik.py`.

## Refactor Target
Delete `adapt_posture` (express all targets in the perceived fixture frame and solve waist+arm whole-body IK). Replace `apply_grip_overlay` + `apply_arm_gains` with a mirrored **Hand Impedance Controller** offering semantic primitives (`open_tucked`, `cage`, `hook`, `pinch`, `power_grasp`) parameterized by aperture `[0,1]`, guaranteed thumb-tuck clearance, torque/error clamping, and stall/slip detection from finger tracking error `|q_des - q_meas|`.
