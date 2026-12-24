# `l1_getup.py` (+ `getup.json`, `getup_policy.json`)

## Role & Problem Solved
Whole-body fall recovery from arbitrary ground poses (supine, prone, side, crouch, propped, hands-and-knees) back to an upright stance, plus an entrapment escape ("whip") when a limb is snagged under furniture.

## What Actually Worked (Keep the idea)
- **Library-guided 50 Hz RL player (`DEC = 10` over 500 Hz PD):** Dense ELU MLP (`[160, 512, 256, 128, 32]`, using `y[:29]`; 14 hand joints relaxed at `kp=1.5, kd=0.15`) run via C kernel (`run_policy.c`). Reference library held 20 mirrored trajectories (10 base × mirror, 20 ms/frame) of 37 weighted features (`g[3] w=2.0`, `w[3] w=0.3`, `z w=4.0`, `vz w=0.5`, legs/waist `w=0.6`, shoulder/elbow `w=0.45`, wrist `w=0.15`).
- **Minimum-cost-to-go sequence selector with hysteresis (`SWITCH = 1.5`):** prevents mid-getup thrashing across reference sequences.
- **Clean entry/exit hysteresis & PD profile:** Enters when `z <= 0.55 m` or `upright <= 0.72`; exits (`on_feet`) only when `z > 0.66 m`, `upright > 0.92`, `|wx|+|wy| < 1.0 rad/s`, `|vx|+|vy| < 0.6 m/s` (`within = 2500` ticks = 5 s). Leg hip-p/r & knee `kp=99.1, kd=6.31`; hip-y/waist-y `40.18/2.56`; ankle/waist-rp `28.5/1.81`; arms `14.25–16.78/0.91–1.07`.
- **Motor torque-speed clamping (`motor_curve`):** fades driving torque linearly from `83%` to `94%` of rated motor speed, preventing velocity blowups.

## What Was Hacky / Broken (Do NOT repeat)
- **26 silent zero-padded policy inputs:** wrote 134 features into a 160-dim C float buffer relying on zero-init.
- **Violent open-loop `Whip` escape:** after `0.8 s` stuck (`|v|<0.05, |w|<0.25`), blasted limbs at `kp × 7.39 ≈ 732 Nm/rad` with no contact/torque guard.
- **Preempted by `CatchReflex` in `[0.42, 0.55] m` height dead zone:** blocked getup until catch aborted (`z < 0.42` or `upright < 0.50`) or timed out at 5 s.

## Refactor Target
Train a clean GPU-parallelized (`dojo_run`), mirror-symmetric getup + entrapment-escape policy with contact/torque observations and randomized furniture obstacles (no `7.4× kp` open-loop whips), exact unpadded input schema, and zero dead zone at the fall boundary.
