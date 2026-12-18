# Substrate & Cultural Inheritance Lab — Findings & Next Experiment

**[Second Light: The bit that remembered](fork_lab/second_light/README.md)** — 24 cold Opus programs, a matched-history test and a one-bit intervention. Includes the offline interactive fieldbook and measurements.

**Branch:** `embody/inheritance-lab` (branched off `embody/primitives` `5877bb2`)
**Core Substrates (unmodified):** `self.py` (98 lines, `self/primitives`) + `embody.py` (89 lines)

---

## Part I — Cultural Inheritance Beyond Lookup Tables ([lab/](lab/))

6,304 deterministic local episodes ($0 inference) across frozen single-shot Opus controllers (`source`, `blind`, `prose`), our rich morphism controller (`epistemic`), and a minimal unprivileged controller (`keep_all`) + matched leave-one-out ablations.

- **One-page synthesis:** [lab/FINAL_SUMMARY.md](lab/FINAL_SUMMARY.md)
- **Turn 1 (16 regimes, 1,600 episodes + 9 `bwrap` cold-restart checks):** [lab/REPORT.md](lab/REPORT.md), [lab/results.json](lab/results.json), [lab/bwrap_verify.json](lab/bwrap_verify.json)
- **Turn 2 (precommitted adversarial attack & binary hypothesis, 1,824 episodes):** [lab/PRECOMMIT_TURN2.md](lab/PRECOMMIT_TURN2.md), [lab/TURN2_REPORT.md](lab/TURN2_REPORT.md), [lab/turn2_results.json](lab/turn2_results.json)
- **Turn 3 (precommitted single-variable removal + Sybil echo-chamber falsification, 2,880 episodes):** [lab/PRECOMMIT_TURN3.md](lab/PRECOMMIT_TURN3.md), [lab/turn3_ablation.json](lab/turn3_ablation.json)

### Key Findings So Far
1. **Verbatim source-in-prompt transmits epistemic invariants prose drops:** Even where Opus `source` and `prose` tied `34/34` on the original benchmark, stress testing exposed three fractures in `prose` (`2_spoof_via_account: −5.2` vs `source +0.0`; `6_gen3_compound: 50%` generational amnesia `62.3` vs `69.6`; `5_renamed_lag1: 0.0` vs `43.0`).
2. **Lookup-table inheritance fails under arrival-order attacks, mixed lags, control remaps, and Sybil floods:** Reversing arrival order of truthful `elder` + lying `stranger` crashed all four frozen controllers from `36.0` to `25.2..30.0` (`−2.4` to `−7.2` worse than blind).
3. **Single-variable causal decomposition of `keep_all`:**
   - Removing `no_overwrite` (last witness wins) dropped adversarial net `40.54 → 38.62` and cut `−4.4` to `−6.8` on every multi-source conflict (`A3`, `A6`, `2_multi_bad_last`, `A7`).
   - Removing `per_device_lag` caused **100% of mixed-lag invalid acts** (`0 → 336` on `A1_mixed_lag`), trading off `+0.53` on uniform-lag Turn-1 suites.
   - Removing `hard_brake` doubled Turn-1 worst-case tail regret (`maxR 6 → 12`).
   - Removing `ev_weight` isolated cleanly to anonymous order-vs-evidence (`A6_anon_strong_first`: `36.0 → 33.4`).
   - Adding 4-line unique-hypothesis deduplication (`+dedup`) neutralized 5-to-1 repeated-rumor Sybil floods (`A7_sybil_flood`: `30.0 → 33.0`, winning 10/12 seeds with `0.00` regression across all 19 other suites).
4. **Rich morphisms (`epistemic.py`) are high-reward strictly inside-class (`+1.87` net on Turn 1) and fragile outside-class** (global lag shattered on `A1_mixed_lag` with `336` invalid acts; privileged `sig` caused `50%` negative transfer on disjoint `sig` tags).

---

## Part II — Causal Fork Alien-World Assay ([fork_lab/](fork_lab/))

Inspired by Grok's JEPA framing (*"the fold state is the candidate latent; the bet is a readout; trust alone does not prevent collapse"*) and Astra's counterfactual fork design:

- **Assay report & results:** [fork_lab/REPORT.md](fork_lab/REPORT.md), [fork_lab/fork_results.json](fork_lab/fork_results.json)
- **Worlds, evaluator & unit tests (8/8 passing):** [fork_lab/worlds.py](fork_lab/worlds.py), [fork_lab/assay.py](fork_lab/assay.py), [fork_lab/predictors.py](fork_lab/predictors.py), [fork_lab/test_fork_lab.py](fork_lab/test_fork_lab.py)

### What Part II Proved (Assay Validation with Supplied-Family Baselines)
1. **Training Twins (`twin_parity` involution `T² = I` vs. `twin_charge` idempotent `C² = C` consumed on fire):** Theoretically identical stationary 1-step marginals (`0.25/0.50/0.25` active `Δy`, `0.80/0.10/0.10` gauge `g`; empirical sample estimates within `0.001`) under randomly rotated nonsense channel/action labels.
2. **Double dissociation proving trust ≠ world model:**
   - `collapsed_bet` bets on the alternating distractor bit, achieving **`embody_trust = 0.949–0.959`**, yet fails counterfactual forecasting (`Brier 0.51–0.66`, worse than `history_blind 0.29–0.48`) with **`CLE_shuffled ≈ 0.00`**.
   - `symbolic_jepa` (zero source constants, zero motor policy, supplied 3-family prior) hits **`Brier 0.000–0.007`** (`99.3–100%` counterfactual accuracy across all 5 actions including `no-op`) with **`CLE_shuffled = +0.74 to +1.13`** — and shows the reverse dissociation on `alien_lag_shift` (`embody_trust = 0.198` with a naive `within=1` readout, yet fold `Brier = 0.0000`).
3. **3-way transfer (`give → learn`):** `learned_lens` cuts early Brier by **46%** on `(i) relabeled same rule` (`0.0396 → 0.0212`), cleanly falsifies and recovers on `(ii) familiar labels, changed rule` (`0.0827 → 0.0043`, `100%` acc), and nails `(iii) new dynamics` (`0.0000`), while `frozen_constants` (`0.50–0.61`) and `facts_only` (`0.24–0.64`) fail.

---

## Part III — 8 Cold Qwen Draws on the Causal Fork Assay (Completed — Negative Result)

**Core scientific question:** *Can a fresh local LLM (Qwen4-35B-A3B) genuinely discover an unnamed hidden latent from raw observations alone — with **zero** supplied transition-family prior and **zero** English physics hints — or does it collapse to surface 1-step tables / hardcoded dev literals?*

- **Precommitment (prior to any draw):** [fork_lab/PRECOMMIT_FORK_LLM.md](fork_lab/PRECOMMIT_FORK_LLM.md)
- **Results & honest report (3,840 sandboxed forks):** [fork_lab/QWEN8_REPORT.md](fork_lab/QWEN8_REPORT.md), [fork_lab/qwen8_run/eval_results.json](fork_lab/qwen8_run/eval_results.json)
- **Headline finding:** **`0 / 8` cold single-shot Qwen4-35B draws** cleared the strict causal-latent discovery criterion (`intact_brier < history_blind − 0.10` AND `CLE_shuffled > +0.15`), establishing an honest negative baseline between supplied hypothesis-class priors (`Brier 0.0007, CLE_shuffled +0.777`) and unassisted cold discovery. All 8 draws avoided hardcoding dev literals (`0/8`), 7/8 ran cleanly inside no-network `bwrap`, and **cross-timepoint hidden-state shuffling (`CLE_shuffled`) proved essential**: two draws (`6101-S-parity`, `6101-P-parity`) reached `Brier 0.154–0.176` (`90%` acc) and `CLE_stripped = +0.51`, which would have looked like latent discovery without `CLE_shuffled = −0.042` exposing them as static `(channel, action)` count tables.
