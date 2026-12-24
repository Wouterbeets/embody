# `l1_run.py` (+ `run_policy.c`, `run_policy.json`)

## Role & Problem Solved
Learned 50 Hz whole-body velocity-tracking gait (`VelocityGait`: stand, walk, turn, run, brake up to `8.5 m/s`) executed via a zero-dependency ~25-line C inference kernel (`run_policy.c` -> `librun_policy.so`), wrapped by `RunWalker`.

## What Actually Worked (Keep the idea)
- **Exact inference-time mirror symmetry:** single dense ELU MLP (`[128, 512, 256, 128, 32]`, `DEC = 10`) mirrors the 16-dim head and 29-dim `(q-q0, dq, prev_act)` vectors when `phase >= 0.5`, then mirrors outputs back — halving training complexity and guaranteeing zero directional bias.
- **Self-modulated gait cadence + clean rest gate:** nominal clock `(1.1 + 0.28 * pace) * rate` stretches/compresses stride frequency smoothly from walk to sprint; freezes clock (`rest = 1, sin=cos=0`) when `|cmd| < 0.05` and `speed < 0.4 m/s`.
- **Per-feature observation scaling & conservative torque-speed curve (`CURVE = (0.77, 0.88)`):** prevents live jitter overshoot near motor velocity limits.
- **Line-tracking & ramped braking:** couples cross-track heading carrot + lateral sidestep + `cos³(ye)` speed gating, and decelerates cleanly at `3.0 m/s²`.

## What Was Hacky / Broken (Do NOT repeat)
- **25 silent zero-padded input neurons** (`103` features in `dims[0]=128`) and 2 unused output neurons.
- **Global side-effect:** `VelocityGait.__init__` mutated `robot.curve` in place.
- **Looser precision contract (`plant_p=0.10 m, plant_y=0.10 rad`):** 5× looser than kitchen stances (`0.018 m / 0.045 rad`); sticky `mode="plant"` required external `reset()`.

## Refactor Target
Promote this exact **mirror-symmetric 50 Hz ELU-MLP + self-modulated clock + C kernel** pattern to be the **single unified locomotion primitive** trained on GPU (`dojo_run`) for quiet standing, precision omnidirectional kitchen micro-stepping, push recovery, and fast transit — with exact unpadded schemas and no side-effect mutations.
