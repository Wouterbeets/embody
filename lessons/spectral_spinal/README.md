# Spectral Representation RL + Tiny L1-Cache Spinal NNs (`spectral_spinal.h`)

Zero-dependency C99 + Python `ctypes` toolkit for escaping the "hardcoding 25 brittle raw-joint scripts" local minimum (+0 root Go kernel LOC).

## Core Mathematical Insight (Unified Spectral RL + Semi-MDP Spectral Skills)

Instead of hand-coding human-imitation keyframe scripts (`if phase == "rock": q[0] = -2.5`), run **tiny L1-cache neural networks at the spinal level** trained continuously online from the robot's unbroken `(s_t, a_t, s_{t+1}, r_t)` life:

1. **Reward-Free Spectral Transition Basis (`# owns: tune` / `sp_spec_t`):**
   Factorizes the transition pointwise mutual information (PMI) continuously over a live ring buffer:
   ```
   P(s' | s, a) / P(s')  ~=  <phi(s, a), mu(s')>
   ```
   - Trained with 4-negative Spectral Contrastive loss (no `exp()` overflow, zero resets required).
   - Purely unsupervised on `(s, a, s')` — every fall, roll, bump, and probe sharpens the SAME shared dynamics representation `phi(s, a)` without forgetting when rungs change!

2. **Instant Linear Action-Value & Elliptical UCB Exploration (`sp_linq_t`):**
   Any policy's action-value function becomes **linear** in `phi(s, a)`:
   ```
   Q^pi(s, a) = <phi(s, a), eta^pi>
   novelty(s, a) = sqrt(phi(s, a)^T Sigma^-1 phi(s, a))
   ```
   - When Hermes declares a new rung, simply update the rung reward `r(s)` and re-solve `eta^pi` via 4-iteration Fitted-Q ridge regression (`sp_agent_fit_q`) in **~3.6 ms** — no retraining from scratch!
   - Elliptical UCB `beta_ucb * novelty(s, a)` breaks absorbing states mathematically instead of ad-hoc random thrashing.

3. **Tiny L1-Cache Spinal Actor (`# after: tune` / `sp_mlp_t`, ~4.1 µs forward pass!):**
   - Smooth, continuous residual policy `q_cmd = clamp(q_base + alpha * tanh(actor(s)), q_min, q_max)`.
   - Trained via exact analytical deterministic policy gradients `dQ/da = (dphi/da)^T eta` (`sp_agent_train_actor`, ~0.74 ms) OR direct 48-sample CEM planning (`sp_agent_act_cem`, ~0.55 ms).
   - Hot-swaps atomic binary weight snapshots (`SELF_HOME/spinal_actor.bin`) across `embody`'s `# owns: tune` -> `# after: tune` boundary.

4. **Compositional Subsystem Abstractions (Semi-MDP Spectral Skills):**
   - Freeze proven lower-rung skills (`roll`/`getup`) and compose upper capabilities via parameterized slots (`body_goal`, `arm_goal`, `hand_goal`) rather than piling flat joint scripts into one monolith.

## Measured Latency (G1-scale `64->64->64->29, feat=32`, GCC `-O3 -march=native`)
- Spinal MLP forward pass (`act`): **`4.1 µs`**
- 48-sample CEM planning over `Q + UCB`: **`0.55 ms`**
- Analytical policy-gradient step (batch 32): **`0.74 ms`**
- 4-negative Spectral PMI step (batch 32): **`2.08 ms`**
- 4-iteration Fitted-Q ridge solve (256 samples): **`3.63 ms`**

## Using From Python (Zero `numpy`/`torch` Required) OR C99
- **Python (`work/spectral_py.py`):** `import spectral_py as sp; ag = sp.SpectralAgent(s_dim=24, a_dim=15, hid=48, feat_dim=32)` — auto-compiles `work/libspectral_spinal.so` on first import!
- **C99 (`work/spectral_spinal.h`):** `#include "spectral_spinal.h"` and build with `gcc -std=c99 -O3 -march=native -lm`.
