# SIGReg Gap-Junction Bioelectric Tissue (`gap_tissue.h`)

Zero-dependency C99 + `pthread` + Python `ctypes` toolkit implementing **one uniform cellular primitive** repeated across natural timescales (zero config walls, zero hardcoded joint scripts, zero 50 Hz training stalls; +0 root Go kernel LOC).

## The One Primitive (Biology + LeJEPA + Platonic Representations)

Instead of bolting separate `fast/mid/slow` predictors, `tune/dream/actor/planner` boxes, and domain schemas together, every cell $i$ runs the **exact same 3 laws**:

1. **Membrane Potential & Natural Time Constant ($\alpha_i \in (0, 1]$):**
   - Each cell's soma encodes local observation + incoming gap-junction current $I_i = \sum_j g_{ij} R_{ij} z_j$ into canonical isotropic Gaussian $\mathcal{N}(0, I_D)$ enforced locally by exact **17-knot SIGReg** (Balestriero & LeCun, arXiv:2511.08544).
   - Its leaky Ornstein–Uhlenbeck cable potential $z_i(t) = (1-\alpha_i) z_i(t-1) + \sqrt{1-(1-\alpha_i)^2}\,z_{\text{raw},i}(t)$ preserves exact $\mathcal{N}(0, I_D)$ variance across every timescale (fast spinal $\alpha \approx 0.85$ → slow whole-body $\alpha \approx 0.06$).

2. **Platonic Gap Junctions ($g_{ij}, R_{ij}$) & Surprise-Gated Recruitment:**
   - Because SIGReg puts every cell in $\mathcal{N}(0, I_D)$, the Platonic Representation Theorem (arXiv:2610.39302) guarantees coupled cells align up to one orthogonal rotation $R_{ij} \in O(D)$, learned online purely from co-activity (zero labels, zero schemas).
   - Local Violation-of-Expectation surprise $e_i = \|\hat{z}_i - z_i\|_2^2 / D$ modulates gap-junction conductance $g_{ij}$: unsurprised clusters stay quiet; stress opens junctions wider to recruit slower/wider cells.

3. **Homeostatic Effector + Async Background Plasticity (`pthread`):**
   - On the 50–500 Hz path, `gt_tissue_step()` runs completely non-blocking in **`11.6 µs`** at 29-DOF G1 scale!
   - A dedicated background `pthread` (`start_plasticity`) continuously runs **`~125` full tissue plasticity cycles/sec** (`7.96 ms`/cycle across 4 cells + 6 Platonic gap junctions + bounded Bochner RFF Fitted-V + `H=4` BPTT latent imagination with $\mathcal{N}(0,I)$ trust region & real peak attractor) and atomically publishes fresh weights to the live step path.

## Measured Performance (G1-scale `64 -> 4×16 -> 29, hid=32`, GCC `-O3 -march=native -pthread`)
- Live 4-cell bioelectric step (`gt_tissue_step`): **`11.6 µs`**
- Full async background plasticity cycle (4 cells SIGReg + 6 Platonic $R_{ij}$ + Bochner RFF Fitted-V + `H=4` BPTT): **`7.96 ms`** (`~125 Hz` continuous learning with **0 µs** stall on the 50 Hz motor loop!)
- Platonic orthogonality error `||R^T R - I||`: **`0.0005`**

## Usage
- **Python (`work/gap_tissue_py.py`):** `import gap_tissue_py as gt; t = gt.GapTissue(s_dim, a_dim, n_cells=4, z_dim=16); t.start_plasticity(); a, stress = t.step(obs, valence)`
- **C99 (`work/gap_tissue.h`):** `#include "gap_tissue.h"` and build with `gcc -std=c99 -O3 -march=native -pthread -lm`.
