# `prim_jepa.py`

## Role & Problem Solved
Layer 0 online proprioceptive world-model observer (`JepaObserver`) running at 50 Hz over a 32-D body/joint state and 8-D action summary, intended to learn dynamics online via `jepa_predict.Predictor` (`obs=32, act=8, z=16, hid=32, cap=8192`) and emit a gated Violation-of-Expectation (`voe`, `surprise`) signal.

## What Actually Worked (Keep the idea)
- **50 Hz cadence & `cmd_seq` deduplication**: subsamples 500 Hz by 10× and learns only when `applied.cmd_seq > prev_seq` so repeated frames aren't mislearned as static transitions.
- **Honesty-gated surprise**: computes `surprise = voe / max(voe_ewma, 0.05)` only when `competence > 0.20` and `action_gain > 0.25`.

## What Was Hacky / Broken (Do NOT repeat)
- **Zero closed-loop effect (dead hook)**: burned a background SGD thread and ran a dummy 10 Hz `jepa_monitor` proposal, yet **no reflex, catch, snag, or task rung ever consumed `jepa_voe` or `jepa_surprise`**.
- **Weight-drift contamination & double encoding**: predicted `z_hat` under `W_t`, then compared against `encode(cur)` under mutated `W_{t+1}` (conflating SGD drift with physical surprise).
- **Symmetry-erasing & world-frame features**: averaged left/right legs and arms (destroying single-arm contact & one-foot snag observability) while leaving `pelvis_vel` in world frame (yaw-dependent).
- Unversioned `/state/jepa.bin` checkpoint with no feature-schema hash.

## Refactor Target
Do NOT add online JEPA to the hot loop until a concrete closed-loop consumer beats deterministic proprioceptive detectors in offline tests. If added later: use body-frame velocities, keep L/R limbs unmerged, compute prequential VoE before weight updates, and hash the schema into checkpoints.
