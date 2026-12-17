# LeJEPA (SIGReg) + LeWorldModel + Tiny L1-Cache Spinal Actor (`lejepa_world.h`)

Zero-dependency C99 + Python `ctypes` toolkit implementing **LeJEPA / SIGReg** (Balestriero & LeCun, arXiv:2511.08544), **LeWorldModel** (Maes et al., arXiv:2603.19312), and few-shot **Platonic linear probing** (arXiv:2611.41696) for embodied agents (+0 root Go kernel LOC).

## Core Mathematical Insight (Two-Term End-to-End Latent World Model)

Instead of hardcoding brittle raw-joint pose scripts OR managing fragile EMA / stop-gradient / negative-pair world models, train a **tiny end-to-end latent world model** continuously online from unbroken `(s_t, a_t, s_{t+1}, r_t)` life with **only two loss terms** and a single knob (`lambda`):

1. **End-to-End LeWorldModel (`# owns: tune` / `lewm_agent_t`):**
   ```
   z_t    = enc(s_t)                (linear output, shaped to N(0, I_D) by SIGReg)
   z_hat' = z_t + pred(z_t, a_t)    (residual latent dynamics predictor)
   L_LeWM = (1 / (B*D)) ||z_hat' - z_{t+1}||_2^2 + lambda * SIGReg([z_t; z_{t+1}])
   ```
   - **Exact SIGReg** (Sketched Isotropic Gaussian Regularizer): projects batch latents onto `M` random unit directions `u^(m) in S^{D-1}` and minimizes the univariate Epps-Pulley characteristic-function test statistic over 17 symmetric trapezoid knots on `[0, 3]` (using angle-addition trig recurrence: 1 `sin/cos` pair per `(b, m)`).
   - **Heuristics-free:** zero stop-gradient, zero EMA target network, zero negative pairs, strictly bounded gradients, linear `O(B * M * (D + K))` complexity.
   - Purely unsupervised on `(s, a, s')` — every stumble, contact, and probe sharpens the SAME shared physics world model without forgetting when rungs change.

2. **Multi-Step Latent MPC + Instant Rung-Switch Value Probes:**
   - **Goal-conditioned CEM (`plan_goal_cem`):** plans `a_{0:H-1}` minimizing `||z_hat_H - enc(s_goal)||_2^2` (LeWM Eq. 4-5) — works with **zero reward function**!
   - **Reward + Fitted-V CEM (`fit_value` + `plan_reward_cem`):** solves closed-form Cholesky ridge regression over rotation-invariant random features `[z, tanh(R z + c), 1]` on `N(0, I_D)` in **~2.6 ms**. When Hermes switches rungs, swap `r(s)` and call `fit_value()` without retraining `enc`/`pred`!
   - **Few-shot Platonic linear probe (`lewm_fit_linear_probe`):** recovers physical quantities (or cross-modal targets) from frozen `enc(s)` with as few as ~10–16 pairs.

3. **Tiny L1-Cache Spinal Actor (`# after: tune`, ~4.3 µs forward pass!):**
   - Trained via exact analytical latent-imagination gradients through `pred(enc(s), actor(s)) -> r_hat + gamma * V_hat` (`train_actor`, ~0.55 ms) PLUS online distillation of multi-step CEM MPC plans (`imitate_step`).
   - Hot-swaps atomic binary weights (`SELF_HOME/lewm_actor.bin`, plus full `lewm_world.bin` across wakes) across `embody`'s `# owns: tune` -> `# after: tune` boundary.

4. **Violation-of-Expectation / Latent Surprise (`surprise`):**
   - Tracks running EMA mean & variance of 1-step latent MSE `||z_hat' - z'||^2 / D` in **12.6 µs** and emits calibrated `surprise_z` directly usable by `embody`'s wake-on-surprise loop.

## Measured Latency (G1-scale `64->64->64->29, z_dim=32`, GCC `-O3 -march=native`)
- Spinal MLP forward pass (`act`): **`4.3 µs`**
- 1-step Violation-of-Expectation (`surprise`): **`12.6 µs`**
- Analytical latent-imagination actor step (`train_actor`, batch 32): **`0.55 ms`**
- End-to-end `L_pred + lambda * SIGReg` world step (`train_world`, batch 32, M=64): **`0.94 ms`**
- Goal-conditioned multi-step CEM (`plan_goal_cem`, H=4, 48x2): **`1.70 ms`**
- Reward+Value multi-step CEM (`plan_reward_cem`, H=4, 48x2): **`1.92 ms`**
- Rotation-invariant Cholesky reward + 6-iter Fitted-V (`fit_value`, 256 samples): **`2.58 ms`**

## Using From Python (Zero `numpy`/`torch` Required) OR C99
- **Python (`work/lejepa_py.py`):** `import lejepa_py as lw; ag = lw.LeWorldAgent(s_dim=24, a_dim=15, hid=48, z_dim=32)` — auto-compiles `work/liblejepa_world.so` on first import!
- **C99 (`work/lejepa_world.h`):** `#include "lejepa_world.h"` and build with `gcc -std=c99 -O3 -march=native -lm`.
