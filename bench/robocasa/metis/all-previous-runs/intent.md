# Unified Lineage Metis — All Previous RoboCasa365 Unitree G1 Runs

Distilled empirical truth from **20+ hours across all previous RoboCasa365 43-DOF Unitree G1 floor-start runs** (Run 5/6 Astra-low, World-Split Batches 1–4, 6-hour 3× Opus-High h1–h6, 3× Astra-High, and 8-hour Qwen4 Spectral-Spinal; `SIM_HZ=250`, 50 Hz control, zero resets, `kp<=250`, `kd<=40`).

---

## 1. Verified 43-DOF Hardware Contract, Joint Indices & Signs (`SonicG1`)
- **43-DOF Motor Map (confirm against `/run/robot/spec.json`):**
  - `0..5`: Left leg (`hip_pitch, hip_roll, hip_yaw, knee, ankle_pitch, ankle_roll`)
  - `6..11`: Right leg (`hip_pitch, hip_roll, hip_yaw, knee, ankle_pitch, ankle_roll`)
  - `12..14`: Waist (`yaw, roll, pitch`; waist pitch saturates at `[-0.52, +0.52]`)
  - `15..21`: Left arm (`shoulder_pitch=15, shoulder_roll=16, shoulder_yaw=17, elbow=18, wrist=19..21`)
  - `22..28`: Right arm (`shoulder_pitch=22, shoulder_roll=23, shoulder_yaw=24, elbow=25, wrist=26..28`)
  - `29..42`: Left + Right Dex3 hands/fingers — **ALWAYS tame finger gains (`kp<=25, kd<=5`)**; high finger gains or hard mesh-seam collisions trigger MuJoCo contact spikes.
  - **CRITICAL BUG CAUGHT BY ATHENA:** Do NOT confuse 29-DOF vs 43-DOF indices — always read `/run/robot/spec.json` dynamically!
- **Verified Signs:**
  - `hip_pitch < 0` = flexion (knee toward chest); `knee > 0` = flexion (`+1.8..+2.2 rad`).
  - `shoulder_pitch < 0` = arm forward/overhead (into floor when prone, forward when upright).
  - `face = 2*(qx*qz - qw*qy)`: `+1` supine (face up), `-1` prone (face down), `0` upright.
- **Sensor Caveats (Verified in Opus/Astra-High):**
  - `hand` xyz aliases `pelvis` in current telemetry; `hand_fn` and `knee_fn` channels are absent — only `foot_fn` (`[L, R]`) is a direct contact force channel. Do NOT build gates assuming `hand_fn`/`knee_fn` exist; infer shin/knee geometry from `pelvis_pos`, `pelvis_quat`, and `q`.
  - Always send **full explicit PD fields** `(q, dq=0, kp, kd, tau=0)` with hard `[q_min, q_max]` clamps and **slew-rate-limited `q` steps** (`<= 0.045 rad/tick` upright, ramps `>= 0.5 s` at `kp <= 1.4x default` on the floor) — step targets on big hip/waist joints produce `11–38 rad/s` pelvis spin spikes.

---

## 2. Proven Floor-to-Stand Biomechanics (What Actually Worked!)
1. **Supine → Prone Roll (Opus-High & Batch 1, `face +0.96 -> -1.00` cleanly):**
   - Never try a flat-back sit-up with both feet pinned (`upright` stalls at `0.37`, `z=0.11 m` forever).
   - Working supine→prone sequence (`peak spin ~3.6 rad/s`): plant L foot + sweep R arm overhead (`q[22]=-2.6`) → L foot push (`hip_pitch -1.0 -> +0.4`, `knee 1.9 -> 0.5`) + L hand press + R leg flex (`q[6]=-0.8`) → waist twist (`q[12]=-1.4, q[13]=-0.4`) with L arm swept across (`q[15]=-1.5, q[16]=-1.0`).
2. **Prone → Quadruped → Tall Kneel (Opus-High & Astra-High, 4 consecutive clean cycles in 62.8 s, `up >= 0.90`, `z = 0.41–0.50 m`, `spin < 2.9 rad/s`):**
   - From flat prone, weak shoulders (`kp ~ 14 Nm/rad`) CANNOT cobra-lift a straight body alone — **TUCK LEGS FIRST** (`hips -0.8 / knees +1.2` → `hips -1.6 / knees +2.0`) to pull knees under hips into a braced quadruped (`z >= 0.33 m, face <= -0.90`), then extend waist + hips into a rock-solid **tall kneel** (`z ≈ 0.41–0.50 m, up >= 0.90`).
3. **Full Bilateral Standing (`43.42 s` Run 5; `21.26 s`, `34` recoveries, `62.5%` upright residency Batch 3; `8.74 s` Batch 2):**
   - Asymmetric tripod / foot-plant transition (`tuck -> tripod/squat -> rise -> catch -> balance`) with **`catch` and `balance` ALREADY ARMED** before `height > 0.45 m`!
   - Standing balance essentials: yaw-independent 2D capture-point (`pelvis - midfoot + 0.22*vel`) driving ankle pitch/roll + hip pitch/roll + gyro pitch/roll damping from `pelvis_angvel`, stiff leg gains (`kp=220, kd=9`, ankles `135/5`), bilateral `foot_fn ~ 230 N`, `pelvis_z ~ 0.78–0.805 m`.

---

## 3. Exact Failure Modes Across All Prior Runs (DO NOT REPEAT!)
1. **The Hardcoded Keyframe Script Local Minimum (Opus h1–h6 & Qwen4 8h):** Writing 20+ fragile open-loop joint keyframe scripts burns hours micro-tweaking scalar angles and repeatedly falls into absorbing cycles (re-pinning the swing foot with constant plantarflexed ankles `q[4]=-0.25, q[10]=-0.25`, or regime-blind symmetry). **Use continuous online learning (`# owns: tune` LeJEPA/LeWorldModel + `# after: tune` spinal actor) instead of endless open-loop keyframe patching!**
2. **Absorbing Belly-Freeze / Static Brake Traps:** Never let a settling/braking reflex reward lying motionless (`foot_fn = 0`, `up < 0.2`) or latch indefinitely while making zero progress.
3. **Phase-Gate / Expect Mismatches & Inverted Pose Misclassification (Athena):**
   - Never label `up ≈ -1, face ≈ 0` as `"side"` or accept `braced` without checking `up > -0.10`.
   - Never apply knee-flexion feedback when the shin is airborne (`foot_fn == 0`) — require grounded contact before stance feedback.
   - Always use `.get()` with safe defaults when loading persisted JSON state files so schema edits never crash a resident tuner.
4. **No Fake Clock Bets:** Never write bets that only check clock advancement (`t>@0+250`); bet on falsifiable physical progress (`z`, `up`, `foot_fn`, `surprise_z`).
5. **Nobody Home at the Top:** Always have closed-loop `catch` + `balance` armed BEFORE pushing upward past `z > 0.45 m`.
