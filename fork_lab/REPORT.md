# Causal Fork Alien-World Assay — Report

**Location:** `/home/wouter/embody-inheritance-lab/fork_lab/` (branch `embody/inheritance-lab`, pure CPU, $0 inference, zero GPU usage)
**Artifacts:** [fork_results.json](fork_results.json), [worlds.py](worlds.py), [assay.py](assay.py), [predictors.py](predictors.py), [run_fork_lab.py](run_fork_lab.py)

## 1. Training Twins Verification (`worlds.py`)
Under 20,000 uniform random exploration steps across 40 rotated vocabularies (`CHANNEL_POOL` × `ACTION_POOL`), **`twin_parity`** (hidden polarity involution `T² = I`) and **`twin_charge`** (hidden idempotent charge `C² = C`, consumed on fire) have **theoretically identical stationary 1-step marginals** (`0.25 / 0.50 / 0.25` for active `Δy`; `0.80 / 0.10 / 0.10` for gauge `g`) and **closely matched empirical sample estimates** (within `0.001`):
- Active action `Δy`: `twin_parity {-1: 0.247, 0: 0.501, 1: 0.252}` vs `twin_charge {-1: 0.247, 0: 0.501, 1: 0.251}`
- No-op `Δy`: `{0: 1.000}` for both
- Auxiliary gauge `g`: `twin_parity {0: 0.801, 1: 0.102, 2: 0.097}` vs `twin_charge {0: 0.801, 1: 0.102, 2: 0.098}`

> **Important scope note (supplied transition families vs. open latent discovery):** In Parts A and B below, `symbolic_jepa` and `learned_lens` verify the assay mechanics using a **supplied 3-family hypothesis class** (`twin_parity`, `twin_charge`, `alien_lag_shift`) — label-free and zero-constant, but *not* discovering unknown transition laws from scratch. Whether a fresh LLM can truly discover an opaque system's hidden latent without a supplied hypothesis class is tested separately in the precommitted 8-draw cold Qwen experiment ([PRECOMMIT_FORK_LLM.md](PRECOMMIT_FORK_LLM.md)).

## 2. Part A — Trust Does Not Prevent Collapse; Causal Fork Assay Catches It (10 seeds × 60 counterfactual forks/world)

| Family | Predictor | `embody` Trust | Intact Brier (Acc) | Stripped Brier (`CLE`) | Shuffled Brier (`CLE`) | Persistence | Action-Blind | History-Blind |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `twin_parity` | `collapsed_bet` | **0.959** | 0.5344 (0.600) | 0.5335 (−0.001) | 0.5400 (+0.006) | 0.7764 | 0.5824 | 0.2931 |
| | `symbolic_jepa` | 0.932 | **0.0017 (0.998)** | 0.5001 (**+0.498**) | 0.7848 (**+0.783**) | 0.7764 | 0.5824 | 0.2931 |
| `twin_charge` | `collapsed_bet` | **0.949** | 0.5114 (0.598) | 0.5335 (+0.022) | 0.5146 (+0.003) | 0.7764 | 0.5706 | 0.3090 |
| | `symbolic_jepa` | 0.912 | **0.0067 (0.993)** | 0.5001 (**+0.493**) | 0.7498 (**+0.743**) | 0.7764 | 0.5706 | 0.3090 |
| `alien_lag_shift` | `collapsed_bet` | **0.949** | 0.6579 (0.558) | 0.7048 (+0.047) | 0.6593 (+0.001) | 0.8572 | 0.6081 | 0.4755 |
| | `symbolic_jepa` | 0.198 | **0.0000 (1.000)** | 0.6481 (**+0.648**) | 1.1330 (**+1.133**) | 0.8572 | 0.6081 | 0.4755 |

**Double dissociation proven:**
1. High `embody` trust (`0.949–0.959`) does **not** prevent collapse: `collapsed_bet` bets on the alternating distractor bit, earns top `embody` trust, yet fails counterfactual forecasting (`Brier 0.51–0.66`, worse than `history_blind`) with **`CLE_shuffled ≈ 0.00`**.
2. Low `embody` trust (`0.198` on `alien_lag_shift`, due to a naive `within=1` readout on a `lag=2` world) can hide a **perfect** fold latent (`Brier 0.0000`, `Acc 100%`, `CLE_shuffled = +1.133`). The fold state (`knowledge`) is the latent; the bet is only a readout.

## 3. Part B — 3-Way Transfer × Matched Descendants (`give → learn`, Brier; lower = better)

Source body lived 40 steps in `twin_parity` (vocab `V_src`). Static assertion verifies `learned_lens` contains **zero** source-world constants and **zero** motor policy.

| Transfer Condition | Phase | `no_account` | `facts_only` | `learned_lens` *(no constants)* | `frozen_constants` *(control)* |
|---|---|---:|---:|---:|---:|
| **(i) Relabeled same rule** (`twin_parity`, `V_new ∩ V_src = ∅`) | Early (`t=4..14`) | 0.0396 | 0.3334 | **0.0212** *(−46% Brier)* | 0.5001 |
| | Late (`t=18..40`) | 0.0007 | 0.2369 | **0.0001** *(CLE +0.791)* | 0.5001 |
| **(ii) Familiar labels, changed rule** (`twin_charge`, same `V_src`) | Early (`t=4..14`) | **0.0462** | 0.4616 | 0.0827 *(prior tax)* | 0.5001 |
| | Late (`t=18..40`) | **0.0017** | 0.3312 | **0.0043** *(Acc 1.00, CLE +0.795)* | 0.5001 |
| **(iii) New dynamics** (`alien_lag_shift`, `V_new`) | Early (`t=4..14`) | **0.0000** | 0.7021 | **0.0000** *(CLE +1.766)* | 0.6266 |
| | Late (`t=18..40`) | **0.0000** | 0.6351 | **0.0000** *(CLE +1.300)* | 0.6087 |

- **Relabeled same rule (i):** `learned_lens` transfers the family prior across 100% disjoint labels, cutting early Brier by **46%** (`0.0396 → 0.0212`), while `frozen_constants` collapses (`0.5001`) and `facts_only` stays stuck at surface marginals (`0.3334`).
- **Familiar labels, changed rule (ii):** `learned_lens` pays an honest early prior-falsification tax (`0.0827` vs `0.0462`), then cleanly falsifies `twin_parity` and converges to `twin_charge` (`0.0043`, `Acc 1.00`), whereas `frozen_constants` (`0.5001`) and `facts_only` (`0.3312`) fail.
- **New dynamics (iii):** Both `no_account` and `learned_lens` immediately falsify both twins and identify `alien_lag_shift` (`0.0000`, `CLE +1.300`).

## Reproduce

```sh
cd /home/wouter/embody-inheritance-lab
python3 -B fork_lab/run_fork_lab.py 10   # ~6s, pure CPU, regenerates fork_lab/fork_results.json
python3 -B -m unittest discover -s fork_lab -v
```
