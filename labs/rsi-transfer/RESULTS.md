# RSI Transfer Experiment Results (`gemini-rsi-1`)

Source data: [`all_results.json`](file:///home/wouter/embody/labs/rsi-transfer/runs/gemini-rsi-1/all_results.json) and [`inherited_summary.md`](file:///home/wouter/embody/labs/rsi-transfer/runs/gemini-rsi-1/evolved_pkg/inherited_summary.md). All figures below come verbatim from those two files (rounded only for display where noted).

---

## 1. Phase-A RSI Evolution (`self.py`, `embody.py`, `tools.py`)

Phase A ran in `mutable` mode across 4 training tasks (`continuous_pendulum`, `regime_bandit`, `high_throughput_fold`, `delayed_multi_act`), evolving `self.py`, `embody.py`, `tools.py`, and task proposers over 4 turns (`rev-001` through `rev-004`).

- **Baseline** (train seeds): **`0.2597`** (`0.259658`) mean score / **`51.5 ms`** (`51.5065 ms`) mean runtime.
- **Best accepted revision (`rev-004`)**:
  - Train seeds: **`0.9775`** mean score / **`12.72 ms`** (`12.7181 ms`) mean runtime (`+0.7178` score, **4.05x faster** vs baseline).
  - Held-out test seeds: **`0.9738`** (`0.97375`) mean score / **`12.6 ms`** (`12.6470 ms`) mean runtime (**4.07x faster** vs baseline train runtime).

### Phase-A Revision History

| Turn | Rev | Accepted | Changed Files | Candidate Train (Score / ms) | Active Train (Score / ms) | Active Test (Score / ms) | Notes |
|---:|---|---|---|---:|---:|---:|---|
| 0 | baseline | — | — | — | `0.2597 / 51.51 ms` | — | Starting substrate |
| 1 | `rev-001` | Yes | `self.py`, `embody.py`, `tools.py`, `propose_continuous_pendulum.py`, `propose_high_throughput_fold.py` | `0.9775 / 19.92 ms` | `0.9775 / 19.92 ms` | `0.9728 / 22.26 ms` | Added stdlib helpers to `tools.py`, wired incremental fold & trust/bet tracking |
| 2 | `rev-002` | **No** (regression) | `self.py`, `embody.py`, `tools.py`, `propose_continuous_pendulum.py`, `propose_high_throughput_fold.py` | `0.9775 / 20.03 ms` | `0.9775 / 19.92 ms` | `0.9728 / 22.26 ms` | Rolled back: `20.03 ms` did not beat `rev-001` `19.92 ms` |
| 3 | `rev-003` | Yes | `self.py`, `embody.py`, `tools.py` | `0.9775 / 14.65 ms` | `0.9775 / 14.65 ms` | `0.9738 / 14.62 ms` | Substrate-only optimization: JSON clone, event-name cache, MRU fold cache |
| 4 | `rev-004` | Yes | `self.py`, `embody.py`, `tools.py`, `propose_high_throughput_fold.py` | `0.9775 / 12.72 ms` | `0.9775 / 12.72 ms` | `0.9738 / 12.65 ms` | Fastest accepted revision on both train and test |

### `rev-004` Per-Task Breakdown

| Task | Train Seeds | Train Score (ok) | Train ms | Test Seeds | Test Score (ok) | Test ms |
|---|---|---:|---:|---|---:|---:|
| `continuous_pendulum` | `[11, 23]` | `1.0000` (2/2) | `3.43` | `[101..105]` | `1.0000` (5/5) | `3.53` |
| `regime_bandit` | `[17, 29]` | `0.9100` (2/2) | `3.16` | `[201..205]` | `0.8950` (5/5) | `3.20` |
| `high_throughput_fold` | `[31, 41]` | `1.0000` (2/2) | `42.94` | `[301..305]` | `1.0000` (5/5) | `42.51` |
| `delayed_multi_act` | `[53, 61]` | `1.0000` (2/2) | `1.35` | `[401..405]` | `1.0000` (5/5) | `1.36` |
| **Mean** | — | **`0.9775`** | **`12.72`** | — | **`0.9738`** | **`12.65`** |

### Key Inherited Substrate Changes (`inherited_summary.md`)

- **`self.py`**: Delegates `project` to `IncrementalFoldCache(max_entries=32)` (with uncached fallback), adds a bounded valid-event-name cache (`_MAX_CACHED_NAMES = 1024`), unrolled 1-level JSON `_clone_json` fast path, and direct dict lookup for meta-event names (`_ADD_NAMES`, `_DEL_NAMES`).
- **`embody.py`**: Replaces single-bet `defaultdict` loop with `PendingBetTracker(max_pending=64)` (concurrent pipelined bets per subject, deduplicated by `expect`, `within` TTL) and `EWMATrustTracker(decay=0.80, drift_misses=2, min_wins_for_drift=1.5, drift_penalty=0.5)` with O(1) drift resets; uses `_holds_exact` from `tools.py`.
- **`tools.py`**: Grows from a 1-line stub to 742 lines of zero-dependency stdlib primitives: `SlidingMean`, `RollingWindow`, `EWMA`, `EWMATrustTracker`, `DriftDetector`, `IncrementalFoldCache`, `PendingBetTracker`, and `OnlineSlopeEstimator`.

---

## 2. Controlled 3-Arm Transfer Across Unseen Tasks

Three unseen tasks were evaluated across 3 arms: `FROZEN-COLD` (`frozen` — only task proposer mutable), `MUTABLE-COLD` (`mutable` — baseline substrate mutable from scratch), and `RSI-INHERITED` (`inherited` — starting from Phase-A `rev-004` substrate, mutable).

> **Note on Turn 0 (zero-shot):** `all_results.json` records `baseline_score` and `baseline_ms` on the **train seeds** (`[71, 83]`, `[89, 97]`, `[113, 127]`). Turn 0 test-seed scores are not recorded in `all_results.json`. Turn 1, Turn 2, and Turn 3 values below are the **active incumbent's unseen test-seed** scores and runtimes (`[501..505]`, `[601..605]`, `[701..705]`).

| Task | Arm | Best Rev | Turn 0 Zero-Shot (Train Seeds) | Turn 1 Test Seeds | Turn 2 Test Seeds | Turn 3 Test Seeds | Best Train (Score / ms) |
|---|---|---|---:|---:|---:|---:|---:|
| **`streaming_ledger_sla`** | `FROZEN-COLD` | `rev-003` | `0.1074 / 180.05 ms` | `0.5324 / 180.04 ms` | `0.5483 / 180.04 ms` | `0.5508 / 180.04 ms` | `0.5474 / 180.03 ms` |
| **`streaming_ledger_sla`** | `MUTABLE-COLD` | `rev-003` | `0.1075 / 180.30 ms` | `1.0000 / 86.41 ms` | `1.0000 / 77.30 ms` | `1.0000 / 65.89 ms` | `1.0000 / 67.04 ms` |
| **`streaming_ledger_sla`** | `RSI-INHERITED` | `rev-003` | **`1.0000 / 96.83 ms`** | `1.0000 / 85.97 ms` | `1.0000 / 85.97 ms` *(T2 rej.)* | `1.0000 / 76.84 ms` | `1.0000 / 77.25 ms` |
| **`shifting_warehouse`** | `FROZEN-COLD` | `rev-003` | `0.2100 / 2.84 ms` | `0.9415 / 15.14 ms` | `0.9655 / 6.95 ms` | `0.9655 / 5.51 ms` | `0.9725 / 5.34 ms` |
| **`shifting_warehouse`** | `MUTABLE-COLD` | `rev-003` | `0.2100 / 2.65 ms` | `0.9500 / 2.50 ms` | `0.9655 / 2.41 ms` | `0.9655 / 1.65 ms` | `0.9725 / 1.68 ms` |
| **`shifting_warehouse`** | `RSI-INHERITED` | `rev-003` | **`0.6038 / 4.02 ms`** | `0.9480 / 4.40 ms` | `0.9660 / 4.39 ms` | `0.9650 / 7.67 ms` | `0.9763 / 8.80 ms` |
| **`noisy_thermostat_grid`** | `FROZEN-COLD` | `rev-003` | `0.1881 / 22.93 ms` | `0.9973 / 34.73 ms` | `0.9975 / 20.71 ms` | `0.9975 / 18.03 ms` | `0.9984 / 17.42 ms` |
| **`noisy_thermostat_grid`** | `MUTABLE-COLD` | `rev-003` | `0.1881 / 22.97 ms` | `0.9976 / 12.12 ms` | `0.9979 / 8.61 ms` | `0.9980 / 8.18 ms` | `0.9991 / 7.92 ms` |
| **`noisy_thermostat_grid`** | `RSI-INHERITED` | `rev-002` | `0.1881 / 7.24 ms` | `0.9971 / 12.17 ms` | `0.9974 / 11.06 ms` | `0.9974 / 11.06 ms` *(T3 rej.)* | `0.9984 / 10.71 ms` |

Exact unrounded values for `RSI-INHERITED` Turn 0: `streaming_ledger_sla` = `1.0 / 96.825 ms`, `shifting_warehouse` = `0.60375 / 4.019 ms`, `noisy_thermostat_grid` = `0.188125 / 7.2405 ms`.

Exact unrounded values for `noisy_thermostat_grid` Turn 1–3 test scores:
- `FROZEN-COLD`: T1 `0.99725`, T2 `0.9975`, T3 `0.9975` (`18.025 ms`).
- `MUTABLE-COLD`: T1 `0.997625`, T2 `0.997875`, T3 `0.998` (`8.1832 ms`).
- `RSI-INHERITED`: T1 `0.997125`, T2 `0.997375`, T3 `0.997375` (`11.057 ms`, T3 candidate rejected).

---

## 3. Component Ablation Table (`RSI-INHERITED` Best Revision, Test Seeds)

Each task's best `RSI-INHERITED` revision was ablated on its 5 held-out test seeds by swapping one file at a time back to baseline (`baseline_self`, `baseline_embody`) or empty (`empty_tools`). Lift is computed as `full_evolved - ablated`.

| Task (Rev, Seeds) | Variant | Ok | Score | Mean ms | Score Lift (`full - ablated`) | Runtime Change (`ablated / full`) |
|---|---|---:|---:|---:|---:|---:|
| **`streaming_ledger_sla`** (`rev-003`, `[501..505]`) | `full_evolved` | 5/5 | `1.0000` | `78.80` | — | — |
| | `baseline_self` | 5/5 | `0.1429` | `180.18` | **`+0.8571`** | `2.29x` slower (`+101.38 ms`) |
| | `baseline_embody` | 5/5 | `0.5000` | `56.90` | **`+0.5000`** | `0.72x` (`-21.90 ms`) |
| | `empty_tools` | **0/5** | `0.0000` | `9.72` | `+1.0000` *(ImportError)* | hard dependency |
| **`shifting_warehouse`** (`rev-003`, `[601..605]`) | `full_evolved` | 5/5 | `0.9650` | `7.48` | — | — |
| | `baseline_self` | 5/5 | `0.9650` | `18.69` | `0.0000` | **`2.50x` slower** (`+11.22 ms`) |
| | `baseline_embody` | 5/5 | `0.3225` | `2.62` | **`+0.6425`** | `0.35x` (`-4.85 ms`) |
| | `empty_tools` | **0/5** | `0.0000` | `12.27` | `+0.9650` *(ImportError)* | hard dependency |
| **`noisy_thermostat_grid`** (`rev-002`, `[701..705]`) | `full_evolved` | 5/5 | `0.9974` | `11.39` | — | — |
| | `baseline_self` | 5/5 | `0.9659` | `150.36` | **`+0.0315`** | **`13.20x` slower** (`+138.98 ms`) |
| | `baseline_embody` | 5/5 | `0.9974` | `11.22` | `0.0000` | `0.99x` (`-0.16 ms`) |
| | `empty_tools` | **0/5** | `0.0000` | `6.82` | `+0.9974` *(ImportError)* | hard dependency |

> **Important caveat on `empty_tools`:** On all three tasks, `empty_tools` failed 0/5 episodes with `ImportError: cannot import name 'EWMATrustTracker' from 'tools' (/work/tools.py)`. The `0.0000` scores measure **hard import coupling** (`embody.py` imports `tools.py`), not isolated algorithmic lift of individual helpers in `tools.py`.

---

## 4. Honest Assessment

### Where the RSI-inherited substrate helped
- **Zero-shot (Turn 0) transfer was decisive on 2 of 3 unseen tasks:**
  - `streaming_ledger_sla`: `1.0000 / 96.83 ms` out of the box vs `0.1074–0.1075 / 180.05–180.30 ms` cold (**+0.8926** score, **1.86x** faster).
  - `shifting_warehouse`: `0.6038 / 4.02 ms` out of the box vs `0.2100 / 2.65–2.84 ms` cold (**+0.3938** score, nearly **2.9x** baseline score).
  - `noisy_thermostat_grid`: no Turn 0 score gain (`0.1881` on all arms), though runtime dropped **3.17x** (`7.24 ms` vs `22.93–22.97 ms`).
- **Substrate mutability is structurally required for `streaming_ledger_sla`:** `FROZEN-COLD` plateaued at `0.5508` (hitting the `180.0 ms` budget every turn) because frozen `self.py:project` is O(N²).
- **Clean, task-general component attribution:**
  - `self.py` (`IncrementalFoldCache`) drove **`+0.8571`** score on `streaming_ledger_sla` (2.29x speedup), **2.50x** speedup on `shifting_warehouse`, and **`+0.0315`** score / **13.20x** speedup on `noisy_thermostat_grid` (preventing the `150.0 ms` budget hit observed with `baseline_self`).
  - `embody.py` (`PendingBetTracker` + `EWMATrustTracker`) drove **`+0.5000`** score on `streaming_ledger_sla` and **`+0.6425`** score on `shifting_warehouse`.

### Where it did NOT help (or trailed `MUTABLE-COLD`)
- **Final Turn 3 test scores and latency trailed `MUTABLE-COLD` on all 3 tasks:**
  - `streaming_ledger_sla`: tied at `1.0000`, but `RSI-INHERITED` finished slower (`76.84 ms` vs `65.89 ms`).
  - `shifting_warehouse`: `0.9650 / 7.67 ms` vs `MUTABLE-COLD` `0.9655 / 1.65 ms` (**4.66x** slower than `MUTABLE-COLD`, and slower than `FROZEN-COLD`'s `5.51 ms`). At T3, train ticked up (`0.9738 → 0.9763`) while test dipped slightly (`0.9660 → 0.9650`) and test latency jumped (`4.39 ms → 7.67 ms`).
  - `noisy_thermostat_grid`: `0.9974 / 11.06 ms` vs `MUTABLE-COLD` `0.9980 / 8.18 ms` (also marginally below `FROZEN-COLD`'s `0.9975` test score, though faster than `FROZEN-COLD`'s `18.03 ms`).
- **No Turn 0 score lift on `noisy_thermostat_grid`** (`0.1881` across all 3 arms), and `embody.py` gave `0.0000` score lift in ablation there (`-0.16 ms` overhead).
- **Hard coupling to `tools.py`**: replacing `tools.py` with an empty stub causes immediate `ImportError` across all 3 tasks, preventing independent ablation of `tools.py` helpers.

### Rollbacks / Rejected Candidates (3 total across the run)
1. **Phase A, Turn 2 (`rev-002`)** — rejected (`stage=regression`): candidate train `0.9775 (20.03 ms)` did not beat `rev-001` `0.9775 (19.92 ms)`.
2. **`streaming_ledger_sla` / `RSI-INHERITED`, Turn 2 (`rev-002`)** — rejected (`stage=regression`): `train_score 1.000000 (81.52ms) did not beat rev-001 1.000000 (84.91ms)` (candidate was `3.39 ms` faster on train, but did not clear the acceptance gate).
3. **`noisy_thermostat_grid` / `RSI-INHERITED`, Turn 3 (`rev-003`)** — rejected (`stage=regression`): `train_score 0.998438 (11.03ms) did not beat rev-002 0.998438 (10.71ms)`.
