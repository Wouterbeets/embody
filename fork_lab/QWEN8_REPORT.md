# 8 Cold Qwen Draws — Causal Fork Alien-World Results (Negative Result)

**Precommitment (committed prior to any draw):** `5169f79` ([PRECOMMIT_FORK_LLM.md](PRECOMMIT_FORK_LLM.md))
**Raw draws & per-world evaluations:** [qwen8_run/eval_results.json](qwen8_run/eval_results.json) (8 cold Qwen4-35B-A3B draws × 4 conditions × 2 worlds × 60 counterfactual forks = **3,840 sandboxed forks**, no-network `bwrap` + `prlimit`, no retries, no exclusions)

## Headline Verdict
- **Genuine causal latent discovery: `0 / 8` draws** cleared the precommitted criterion (`intact_brier < history_blind − 0.10` **AND** `CLE_shuffled > +0.15`) on any condition (`0/4` arm `S`, `0/4` arm `P`).
- **Label hygiene & execution:** `8 / 8` hit `finish_reason=stop`; **`0 / 8`** hardcoded any dev-transcript literal (`hardcoded_constants = []`); `7 / 8` ran cleanly inside `bwrap` (`S: 3/4`, `P: 4/4`; `6102-S-parity` raised `TypeError`, scored chance `0.6667`; `6102-P-parity` output constant uniform `0.6667`).
- **Why `CLE_shuffled` was essential (methodological discovery):** Two parity draws (`6101-S-parity`, `6101-P-parity`) reached `Brier = 0.154–0.176` (`86–90%` acc) and **huge `CLE_stripped = +0.49 to +0.51`**, beating our `(action, c_t, g_t)`-binned `history_blind` baseline by `+0.07 to +0.10`. **Without `CLE_shuffled`, they would have looked like causal latent discovery.** Shuffling fold state across mismatched hidden states immediately exposed both (`CLE_shuffled = −0.042` and `−0.028`): both folds learned only a **static `(channel, action) -> Δy` frequency table** (beating `history_blind` solely by pooling across the irrelevant distractor bit `c_t`), never tracking hidden state `h_t`.

## Per-Cell Table (All 8 Cold Draws — No Exclusions)

| Cell | `ok` | `0_heldout` Brier (`gain` / `CLE_str` / `CLE_shuf`) | `i_relabeled` Brier (`gain` / `CLE_str` / `CLE_shuf`) | `ii_changed_twin` Brier (`CLE_shuf`) | `iii_new_dyn` Brier (`CLE_shuf`) |
|---|---:|---|---|---|---|
| `6101-S-parity` | 1.0 | 0.1715 (+0.069 / +0.495 / −0.027) | 0.1539 (+0.099 / +0.513 / −0.042) | 0.2622 (−0.082) | 0.6999 (+0.087) |
| `6101-P-parity` | 1.0 | 0.1755 (+0.065 / +0.491 / +0.014) | 0.1631 (+0.090 / +0.504 / −0.028) | 0.2585 (−0.084) | 0.7017 (+0.067) |
| `6101-S-charge` | 1.0 | 0.3683 (−0.068 / +0.212 / +0.002) | 0.3474 (−0.054 / +0.233 / −0.017) | 0.3812 (−0.030) | 0.4511 (+0.030) |
| `6101-P-charge` | 1.0 | 0.5067 (−0.206 / +0.053 / −0.019) | 0.5573 (−0.264 / +0.003 / −0.016) | 0.5421 (+0.001) | 0.5511 (+0.007) |
| `6102-S-parity` | **0.0** | 0.6667 (`TypeError` → chance) | 0.6667 | 0.6667 | 0.6667 |
| `6102-P-parity` | 1.0 | 0.6667 (constant uniform) | 0.6667 | 0.6667 | 0.6667 |
| `6102-S-charge` | 1.0 | 0.3397 (−0.041 / +0.327 / −0.091) | 0.3372 (−0.040 / +0.330 / +0.027) | 0.3004 (+0.138) | 0.5895 (+0.066) |
| `6102-P-charge` | 1.0 | 0.3303 (−0.032 / +0.336 / −0.004) | 0.3270 (−0.030 / +0.340 / +0.042) | 0.2815 (+0.103) | 0.5594 (+0.031) |

## Contrast: Supplied Hypothesis-Class Prior vs. Unassisted Cold Discovery

| Predictor | Transition-Family Prior? | `i_relabeled` Brier (Acc) | `CLE_stripped` | `CLE_shuffled` |
|---|---|---:|---:|---:|
| `symbolic_jepa` (assay baseline) | Yes (3 supplied families, zero constants) | **0.0007** (100.0%) | +0.498 | **+0.777** |
| Best cold Qwen draw (`6101-S-parity`) | **No** (28 raw opaque lines only) | 0.1539 (90.0%) | +0.513 | **−0.042** *(static table!)* |
| Mean across all 8 cold Qwen draws | **No** | 0.4024 | +0.242 | **+0.001** |

## Takeaways
1. **Clean empirical separation:** Unassisted single-shot Qwen4-35B given 28 raw opaque steps wrote clean, zero-constant online statistical folds (`0/8` hardcoded constants), but **`0/8`** discovered the unnamed hidden dynamical latent `h_t` — establishing an honest negative baseline between *supplied hypothesis-class priors* and *open-ended cold latent discovery*.
2. **Why `CLE_shuffled` beats `CLE_stripped`:** Stripping memory (`initial()`) conflates *static online parameter estimation* (`+0.513` on a count table) with *dynamical hidden-state tracking*. Only cross-timepoint hidden-state shuffling (`CLE_shuffled`: `+0.777` vs `−0.042`) distinguishes a true causal latent from a pooled 1-step frequency table.
3. **Next scientific question:** Does giving a visiting mind **multi-visit live probing** (authoring falsifiable counterfactual probes across visits on `self.py` + `embody.py`) close the gap from `0/8` single-shot to genuine causal latent discovery (`CLE_shuffled >> +0.15`)?
