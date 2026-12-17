# `jepa_predict` — Minimal Domain-Agnostic SIGReg Latent Predictor

A small, zero-opinion learned-prediction material for `embody` minds.

**Four verbs:**
```python
from jepa_predict import Predictor

m = Predictor(obs_dim=48, act_dim=12, z_dim=16, hid=32, cap=4096)
z = m.encode(obs)                                            # ~0.7 us -> z in N(0, I_D)
z_hat = m.predict(z, candidate_act)                          # ~0.6 us -> counterfactual next latent
metrics = m.learn(prev_obs, applied_act, obs, valid=True)    # prequential honesty metrics
m.save("weights.bin") / m.load("weights.bin")                # atomic disposable weight artifact
```

## Design Principles
1. **Private prediction teaches; public `expect` judges.** This library never acts, never plans, never computes value, and never overrides `embody`. A mind can compose it into an anomaly/fall-warning sense, a counterfactual evaluator, a learned residual, a website traffic predictor — or replace it with a 1-line deterministic controller whenever code beats gradients.
2. **Only learn from valid transitions and actually applied actions.** Distinguish:
   - what a reflex *proposed*,
   - what `embody` *dispatched* (`state["embody"]["dispatched"]`), and
   - what the world *applied* (e.g. `state["applied"]` in RoboCasa) + whether the transition was valid (`state["body"]["valid"]`).
   Invalid or non-finite inputs are rejected before scoring or replay.
3. **Honest prequential metrics (no self-deception).** `learn()` scores each transition strictly **before** pushing it into replay:
   - `competence = 1 - ema_pred / ema_persist` (beats "nothing changes"? Reports `0.0` when there is no movement / no evidence.)
   - `action_gain = 1 - ema_pred / ema_shuffled` (**action-conditioned predictive gain**: whether the conditioned action improves prediction over a random action from replay. Note: predictive association alone does not prove causality without interventional separation.)
   - `surprise = pred_mse / ema_pred` (normalized novelty / anomaly detector; `0.0` when `ema_pred` is negligible).
4. **Non-blocking, race-free, and fast.** Residual prediction (`z_hat = z + delta_mlp(z, a)`) + exact 17-knot Epps–Pulley SIGReg + split recent/diverse dynamic replay + optional `start_async()` background pthread (verified under ThreadSanitizer, AddressSanitizer, and UndefinedBehaviorSanitizer). At G1 scale (`48→32→16, act=12`): **`1.31 µs`** `encode + predict`, **`0.27 ms`** `train_step(B=32)`.

## Verified Across 200 Seeds, 2 Domains & SIGReg Ablation
- **Domain A (Nonlinear 2D Physics Control, 100 seeds):**
  - Prediction `competence`: `0.989` with SIGReg (`0.968` without SIGReg).
  - Counterfactual shooting success: **`100/100`** (`med dist 0.076`) with SIGReg vs **`56/100`** (`0.358`) without SIGReg vs `4/100` random (`1.369`) vs `100/100` (`0.017`) for a 1-line domain-known PD controller.
- **Domain B (Web/SaaS Traffic & Checkout Funnel, 100 seeds, identical C binary):**
  - Held-out `competence`: `0.977` (`100/100`), `action_gain`: `0.986` (`100/100`), outage `surprise`: `31.5×` (`100/100`).
  - Intervention utility: **`+0.611`** (`100/100` over random `-0.511`) with SIGReg vs `+0.314` (`91/100`) without SIGReg vs `+1.319` for the domain-known constant action `[1, 1, 0]`.
- Notice how without SIGReg, private prediction accuracy stays high (`96.8%`) while downstream control nearly halves (`56/100`) — confirming why private prediction accuracy and public competence must remain separate, and why a 1-line deterministic reflex should always win when domain knowledge is sufficient.
