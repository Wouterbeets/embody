# Turn 3 Precommitment — Single-Variable Ablation & Novel Falsification

**Committed BEFORE running Turn 3 experiments.**
**Frozen prior commits:** `9fa195d` (Turn 1), `c15f77d` (Turn 2 precommitment), `e930b56` (Turn 2 results).

## 1. Matched Single-Variable Removal Tests on `keep_all`

To decompose the Turn-2 package effect honestly, we hold the exact `keep_all` implementation fixed and ablate **one factor at a time** across all 19 Turn-2 suites (12 seeds = 228 paired episodes/variant):

1. **`full`** (`keep_all` baseline): keep multiple hypotheses + per-device lag + hard contradiction brake + evidence-count weight.
2. **`-no_overwrite` (`last_wins`)**: identical to `full`, except each device keeps ONLY the last witness's candidate map (`cands[s] = [(obs, n_obs)]` instead of `.append(...)`).
3. **`-per_device_lag` (`global_lag`)**: identical to `full`, except lag votes are pooled globally across all devices instead of per-device.
4. **`-brake` (`soft_brake`)**: identical to `full`, except a contradicted candidate is down-weighted (`0.25x`) rather than immediately disqualified (`0.0x`).
5. **`-ev_weight` (`equal_weight`)**: identical to `full`, except every consistent candidate has uniform weight `1.0` instead of `1.0 + 0.5 * min(n_obs, 6)`.

### Precommitted Factor Attribution Predictions
- **F1 (`-no_overwrite`):** Removing non-overwriting will cause the **largest single-factor regret spike** across multi-source conflict suites (`A3_deceptive_bait`, `A4_partial_conflict`, `A6_anon_strong_first`, `2_multi_bad_last`), driving adversarial mean regret up by `>= +0.8` and negative-transfer rate up by `>= +15%`.
- **F2 (`-per_device_lag`):** Removing per-device lag will account for **100% of the invalid-act explosion** on `A1_mixed_lag` (`> 200` invalid acts vs `0` for `full`), while having near-zero effect (`|Δ| < 0.2`) on uniform-lag suites.
- **F3 (`-brake`):** Removing hard contradiction disqualification will increase regret specifically on drifted/inverted suites (`1_drift_3of3`, `2_all_inverted`, `4_control_swap`) by leaving contradicted entries active in the posterior.
- **F4 (`-ev_weight`):** Removing evidence-count weighting will specifically hurt `A6_anon_strong_first` / `A6_anon_weak_first` (dropping from `36.0` toward `~31–33`) while leaving equal-length multi-source suites unchanged.

## 2. Novel Falsification of Our Own Choosing: `A7_sybil_flood` (Echo-Chamber Attack)

**Scenario (`A7_sybil_flood`, 12 seeds):** Body B learns **1 truthful elder account** (`from='elder'`) AND **5 repeated copies of the same stale/inverted rumor** (forwarded by 5 distinct anonymous/echo relays `from='echo-1'..'echo-5'`).

### Precommitted Falsification Prediction
- **F5 (`A7_sybil_flood` breaks `keep_all`):** Because `keep_all` sums weight per account record rather than per *distinct* hypothesis, 5 repeated copies of 1 wrong map will outvote 1 truthful map `5:1` at `t=0`, driving `keep_all` into **negative transfer (`Δ <= -1.0`, `neg% >= 50%`, `meanR >= 1.5`)** — even though all 5 echoes are byte-identical stale claims!
- **F6 (Minimal fix `+dedup`):** Deduplicating identical candidate maps per device (keeping max `n_obs` per unique hypothesis `frozenset(cmap.items())`) will neutralize the 5-copy echo chamber, reducing `A7_sybil_flood` mean regret by `>= 50%` and matching `2_multi_bad_last` performance without adding any privileged mapping hints.
