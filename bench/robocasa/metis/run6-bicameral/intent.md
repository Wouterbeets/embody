# Metis from Run 6 (Unitree G1 43-DOF Floor-Start Bicameral Lineage)

Verified empirical knowledge and modular reflex lineage inherited from a 2-hour floor-start Run 6 (`359,802` ticks @ `50.0 Hz`, zero resets, `SIM_HZ=250`, `kp<=250`, `kd<=40`, zero stack collapse):

## Verified Body Mechanics & Working Signs (Unitree G1 `SonicG1`)
- **Supine spawn posture:** `pelvis_z ≈ 0.060 m`, `upright ≈ 0.02–0.03`, feet extended `~0.76 m`, `foot_fn < 2 N`.
- **Clean 4-layer architecture that held all 2 hours (`5.9 KB` total):**
  - `# sense: always` (`plantSense.py`) → `# owns: tune` → `# after: tune` (`fold.py` with `# fallback: settle.py`) + recovery (`settle.py`).
  - Verified leg-folding gains & signs from Run 6: `knee ≈ +2.2 rad`, `hip_pitch ≈ -0.34..-1.18`, `waist_pitch ≈ -0.71`, leg `kp=[115,45,35,125,40,25]`, `kd=[7,4,3,7,3,2]`, waist `kp=[70,70,110]`, `kd=[6,6,7]`.
- **What Run 6 proved (7 rungs):** Supine foot plant (`foot_fn` up to `75/38 N`), supine bridge, trunk lift, repeatable recline (`upright ≈ 0.366`, `12` verified replays).

## What Blocked Run 6 (DO NOT REPEAT!)
1. **The Supine-Situp Wall (`upright ≈ 0.37`, `pelvis_z ≈ 0.11 m`):** Run 6 spent 35 minutes micro-ratcheting supine recline by `+0.015` while keeping all arm/elbow/wrist motors at `kp=0` and enforcing *"both foot loads >= 15 N continuously"*. A rigid Unitree G1 lying flat on its back CANNOT stand up from a pure flat-back sit-up without **unloading a foot to roll onto its side/prone** OR **actively planting arms/elbows/hands to push off the floor and tuck legs underneath the pelvis**.
2. **State-file schema crash:** `foldTune.py` crashed with `KeyError: 'anchor'` after editing its JSON state schema without `.get()` defaults, freezing the last 40 minutes. Always use `.get()` with safe defaults when loading persisted tuner state!

## What Worked in Run 5 (Bottom-Up Learning & State-Routed Recovery -> `43.42 s` Standing!)
- **Rich `# sense:` orientation + capture-point perception:** Compute `height = pelvis_pos[2]`, `up = upright`, `face = 2*(x*z - w*y)` (distinguishes supine `+1` vs prone `-1` vs upright `0`!), `pitch`, `roll`, `load = sum(foot_fn)`, `bilateral = min(foot_fn)`, `gap` (2D pelvis-to-midfoot distance), and predictive **`0.22s` capture-point `drift`**, plus live **`mode ∈ {floor, rise, catch, balance}`**.
- **Online `# owns: tune` whole-body evolutionary rollout (~200–250 tick episodes while asleep):**
  - Mutate a **compact whole-body pose/phase vector** (arms + shoulders + waist + hips + knees + ankles — NOT just tiny supine leg offsets!) around the current champion.
  - Score **grounded height + upright + quiet foot support** (`height + 0.45*up + support*quiet*up*height + planted*quiet*up`), AND **explicitly reward rolling face-down/prone (`face < -0.5`) or arm-assisted push-up transitions** so bottom-up search breaks out of the flat-back local minimum!
  - Decay `record` slightly per trial (`record = min(record - 0.04, value + 0.45)`) so search never freezes on a single noisy outlier, and guard `# owns: tune` with `# fallback: seed.py` so a tuner hiccup never halts the body.
- **Automatic bottom-up recovery & state routing:** Route `floor` → `rise` → `catch` (closed-loop IMU pitch/roll ankle+hip+arm catch with hysteresis) → `balance` (standing hold) with `# fallback: brace.py`, so off-balance states automatically trigger recovery back into states that trigger what works!
