# `jepa_predict.py`

## Role & Problem Solved
Zero-dependency Python `ctypes` binding for a C99 SIGReg latent dynamics predictor (`libjepa_predict.so`), providing `encode`, `predict`, `learn`, `train_step`, async background SGD, binary persistence, and prequential honesty metrics.

## What Actually Worked (Keep the idea)
- **Prequential honesty metrics**: tracks `pred_mse` alongside `persist_mse` (no-change baseline) and `shuffled_mse` (mismatched-action baseline) to compute `competence`, `action_gain`, and `sigreg_loss` (anti-collapse regularizer) — directly exposing representation collapse or action-blindness.
- **Decoupled async SGD thread**: keeps real-time encode/predict/insert separated from background mini-batch updates with zero PyTorch/NumPy dependency.

## What Was Hacky / Broken (Do NOT repeat)
- Fallback compile tried to run `cc -march=native` on `jepa_predict.h` via `tempfile`, even when the header wasn't packaged alongside the `.so`.
- Per-call ctypes array allocations in Python and silent truncation/zero-padding on dimension mismatches instead of assertions.
- Unsafe `__del__` teardown without guaranteeing `stop_async()` first; unversioned binary checkpoints.

## Refactor Target
Compile any native C predictor strictly at build time, pre-allocate reusable ctypes buffers, assert exact dimensions, and add version/schema headers to checkpoints. Keep the prequential honesty baselines (`persist_mse`, `shuffled_mse`, `competence`, `action_gain`).
