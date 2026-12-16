# Metis from Batch 1 (Unitree G1 43-DOF Floor-to-Stand Lineage)

Verified empirical findings from 2.5 hours of prior Unitree G1 floor-start runs (`SIM_HZ=250`, `kp<=250`, `kd<=40`, zero resets, zero stack collapse):

## Proven Floor-to-Stand Biomechanics (Unitree G1 33 kg)
1. **Batch 1 already proved `supine -> prone` roll + `1.18 m` peak in 13 minutes:**
   - Clean 7-reflex architecture (`posture.py` `# sense:` → `evolve.py` `# owns: tune` w/ `# fallback: seed.py` → state-routed `roll.py`/`push.py` w/ `# fallback: brace.py`) rolled `face +0.96 -> -0.89` and reached `max_pelvis_z = 1.181 m` / `max_upright_s = 1.42 s`.
2. **Complete 7-Phase Repeatable Floor-to-Stand Chain (proven to `100.12 s` stand hold on Unitree G1):**
   - `ROLL_TO_PRONE` → **heavy `COBRA_PUSHUP`** (arms push torso/chest up off floor) → **`TUCK_TO_KNEEL`** (pull knees & feet underneath hips while chest is lifted) → **`PUSH_SQUAT`** (transfer weight onto both feet in a deep squat) → `RISE` → **`BALANCE` / `CATCH` ALREADY WAITING AT THE TOP!**
   - **Standing balance essentials (proven to `43.42 s` in this exact kitchen):** yaw-independent 2D capture-point (`pelvis - midfoot + 0.25*vel`) driving ankle pitch/roll & hip pitch/roll, stiff leg gains (`kp=220, kd=9`, ankles `135/5`), and **slew-rate-limited `q` steps** (`<= 0.045 rad/tick` upright) so transitions never fling the robot over.

## Exact Batch 1 Pitfalls (DO NOT REPEAT!)
1. **Absorbing `brake.py` belly-freeze:** Adding a static `brake.py` froze the robot motionless on its stomach with straight legs (`foot_fn = 0`) for 9,532 ticks (~3 min). Never let a braking/settling reflex trap the body motionless — once prone, immediately transition into **heavy cobra arm push-up + knee tuck under hips**!
2. **Frozen `lift` evolution in `evolve.py`:** Batch 1 only mutated `lift[8]` when `acquired == True` (`load > 0`), so when `launch == True` with `load == 0` it ran the exact same default vector for 5,000 ticks with zero mutation (and didn't persist `lift` to JSON). Every active phase MUST continuously mutate and persist its champion while active, and `pose` fitness must NEVER reward lying motionless on the belly forever!
3. **Nobody home at the top:** Batch 1 reached `0.79 m -> 1.18 m` but fell back after `1.42 s` because no capture-point `balance.py` / `catch.py` reflex was armed for `height > 0.45 m`.
