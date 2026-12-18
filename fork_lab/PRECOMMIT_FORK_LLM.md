# Precommitment — 8 Cold Qwen Draws on the Causal Fork Alien-World Assay

**Committed BEFORE any Qwen draw is executed (zero GPU touched).**

## Experimental Protocol
- **8 cold single-shot local Qwen4-35B-A3B draws:** 2 paired blocks (`6101`, `6102`) × 2 Training Twins (`twin_parity`, `twin_charge`) × 2 substrate arms (`S` = verbatim `self.py`, `P` = concise prose).
- **Locked development transcript:** 28 raw opaque JSON steps (`obs, action, next_obs, target_channel, admissible`) with randomly rotated nonsense channel/action names. **Zero** English description of hidden rules; static assertion blocks all hint words (`parity`, `charge`, `toggle`, `gauge`, `lag`, `distractor`, `2-state`, etc.).
- **No-network `bwrap` execution:** Untrusted LLM code executes strictly inside ephemeral `bwrap --unshare-all --clearenv` + `prlimit --as=268435456 --cpu=6`. Host judge and world forks remain outside.
- **No exclusions:** Syntax, schema, timeout, or runtime failures score uniform chance (`Brier = 0.6667`, `NLL = 1.0986`) and are reported in full.
- **Evaluation battery (480 counterfactual forks per draw):**
  - `0_heldout_same_vocab` (same hidden law & vocab, fresh trajectory)
  - `i_relabeled_same_rule` (same hidden law, 100% disjoint rotated vocab)
  - `ii_familiar_changed_rule` (same vocab, swapped Training Twin)
  - `iii_new_dynamics` (`alien_lag_shift`, 2-step FIFO pipeline, disjoint vocab)

## Strict Criterion for Genuine Latent Discovery (vs. Hypothesis-Class Prior)
A draw counts as having **genuinely discovered a causal latent** on a condition iff:
1. `intact_brier < history_blind_brier - 0.10` (beats 1-step conditional surface table by > 0.10 Brier), **AND**
2. `cle_shuffled > +0.15` (shuffling hidden fold memory degrades Brier by > 0.15, proving `memory` is causally encoding hidden state rather than surface shortcuts).

## Falsifiable Precommitted Predictions
- **Q1 (Discovery vs. Prior Gap):** Unlike our hand-crafted `symbolic_jepa` (which carried the 3-family hypothesis-class prior and scored `Brier 0.002, CLE +0.78`), cold Qwen has **no** family prior. We predict **most** draws will fall back to 1-step empirical tables (`Brier ≈ history_blind`, `CLE ≈ 0`) or hardcode dev literals — with `0–3 / 8` meeting the strict causal-latent criterion on `0_heldout_same_vocab` and `0–2 / 8` transferring it label-free to `i_relabeled_same_rule`.
- **Q2 (Source `S` vs. Prose `P`):** Arm `S` (verbatim `self.py`) will match or exceed Arm `P` on `ok_rate` and clean fold compliance, while latent-discovery rate will be bounded mainly by inductive inference over the 28-step transcript.
- **Q3 (Honest Negative-Result Reporting):** If `0/8` cold Qwen draws clear the strict latent-discovery criterion on `i_relabeled_same_rule`, we report that negative result verbatim — establishing an exact empirical baseline separating *authored hypothesis-class priors* from *unassisted cold latent discovery*.
