#!/usr/bin/env python3
"""Generate the self lesson bundle lessons/jepa_predict/jepa-predict.json."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))

BODY = """# Lesson: `jepa_predict` — Minimal Domain-Agnostic SIGReg Latent Predictor

You have a tiny, fast, zero-opinion learned predictor available in `work/jepa_predict.py` (backed by pre-compiled `work/libjepa_predict.so` from `work/jepa_predict.h`).

## What it does (and does NOT do)
- It learns a compact isotropic Gaussian representation `z = encode(obs)` (via exact 17-knot Epps–Pulley SIGReg) and a residual forward predictor `z_hat = predict(z, act)`.
- It has **no actor, no planner, no value head, and no prescribed architecture**. You decide whether (and where) a learned predictor is useful in your body:
  - an anomaly / failure-warning sense (`surprise > 2.5`),
  - a counterfactual evaluator comparing candidate actions via `predict(z, a_cand)`,
  - a learned representation or residual feeding a simple controller,
  - or not at all if a small deterministic reflex is cleaner (often a 1-line controller beats gradients when you know the domain).

## API (`work/jepa_predict.py`)
```python
from jepa_predict import Predictor

m = Predictor(obs_dim=48, act_dim=12, z_dim=16, hid=32, cap=4096, seed=42)
m.start_async(batch_size=32, lr=2e-3, sigreg_lambda=0.05, sleep_us=2000)  # race-free background SGD

z = m.encode(obs)                                            # ~0.7 us
z_hat = m.predict(z, cand_act)                               # ~0.6 us
metrics = m.learn(prev_obs, applied_act, obs, valid=True)    # prequential metrics (scored BEFORE replay push)
# metrics: surprise, pred_mse, persist_mse, shuffled_mse, competence, action_gain, iters
m.save("work/pred.bin")   # atomic write; treat weights like any disposable, inspectable artifact
m.load("work/pred.bin")
```

## Two Golden Rules
1. **Feed ONLY valid transitions and what actually acted on the world.**
   - `state["embody"]["dispatched"]` tells you what `embody` dispatched on the prior step (after arbitration, fallback, and `limits.json`).
   - Where the world exposes an applied-command receipt (such as `state["applied"]` in RoboCasa), prefer the world's applied command, and always pass `valid=state.get("body", {}).get("valid", True)` so unstable/invalid ticks are dropped.
2. **Read `competence` and `action_gain` honestly — and never confuse private accuracy with public success.**
   - `competence > 0`: beats the "nothing changes" persistence baseline (`0.0` when nothing moved / no evidence).
   - `action_gain > 0`: **action-conditioned predictive gain** over a random historical action (useful signal, though correlation alone does not prove causality).
   - Public `expect` bets settled by the world remain the sole judge of whether a reflex works.
"""

lesson = {
    "name": "jepa-predict",
    "summary": "Minimal domain-agnostic SIGReg latent predictor (encode, predict, prequential learn with persistence/action-conditioned gain, atomic save/load).",
    "body": BODY.strip(),
}

out_path = os.path.join(HERE, "jepa-predict.json")
with open(out_path, "w") as f:
    json.dump(lesson, f, indent=2)
    f.write("\n")
print("Wrote", out_path)
