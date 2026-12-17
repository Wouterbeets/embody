#!/usr/bin/env python3
"""Build and round-trip verify the inert self-learn JSON lesson bundle for jepa-predict."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OUT_JSON = HERE / "jepa-predict.json"

INTENT = """# Lesson: `jepa_predict` — Minimal Domain-Agnostic SIGReg Latent Predictor

You have a tiny, fast, zero-opinion learned predictor available in `work/jepa_predict.py` (backed by pre-compiled `work/libjepa_predict.so` from `work/jepa_predict.h`).

## What it does (and does NOT do)
- Learns a compact isotropic Gaussian representation `z = encode(obs)` (via exact 17-knot Epps–Pulley SIGReg) and a residual forward predictor `z_hat = predict(z, act)` (`~1.3 us` combined at G1 scale).
- Has **no actor, no planner, no value head, and no prescribed architecture**. You decide whether (and where) learned prediction helps in your body:
  - an anomaly / failure-warning sense (`surprise > 2.5`),
  - a counterfactual evaluator comparing candidate actions via `predict(z, a_cand)`,
  - a learned representation or residual feeding a simple controller,
  - or not at all if a small deterministic reflex is cleaner.

## API (`work/jepa_predict.py`)
```python
from jepa_predict import Predictor

m = Predictor(obs_dim=48, act_dim=12, z_dim=16, hid=32, cap=4096, seed=42)
m.start_async(batch_size=32, lr=2e-3, sigreg_lambda=0.05, sleep_us=2000)

z = m.encode(obs)                                            # ~0.7 us
z_hat = m.predict(z, cand_act)                               # ~0.6 us
metrics = m.learn(prev_obs, applied_act, obs, valid=True)    # scored BEFORE replay push
# metrics: surprise, pred_mse, persist_mse, shuffled_mse, competence, action_gain, iters
m.save("work/pred.bin")   # atomic write; treat weights as disposable artifacts
m.load("work/pred.bin")
```
"""

FACTS = [
    "work/jepa_predict.py (pre-compiled work/libjepa_predict.so, zero numpy/torch) is a minimal 4-verb SIGReg latent predictor: encode(obs), predict(z, act), learn(obs, applied_act, next_obs, valid), save/load, plus race-free start_async(). It imposes no actor, planner, or decomposition — use it only where learned prediction genuinely helps, or use simple deterministic code where cleaner.",
    "Feed ONLY valid transitions and what actually acted on the world: state['embody']['dispatched'] reports what embody dispatched on the prior step, state['applied'] reports the exact motor command active during the physics step, and state['body']['valid'] flags valid physics. Pass valid=state.get('body', {}).get('valid', True) so unstable or non-finite ticks are dropped.",
    "Read prequential metrics honestly: competence > 0 beats the nothing-changes baseline (0.0 when nothing moved / no evidence), action_gain > 0 measures action-conditioned predictive gain over a random historical action (association, not proof of causality), and surprise detects anomalies. Private prediction accuracy teaches a reflex; public embody expect bets settled by the world judge it.",
]


def run(cmd, *, env, input_text=None):
    r = subprocess.run(cmd, input=input_text, text=True, capture_output=True, env=env, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd} failed ({r.returncode}):\n{r.stderr}\n{r.stdout}")
    return r.stdout


def main():
    with tempfile.TemporaryDirectory(prefix="lesson-jepa-") as td:
        src_home = Path(td) / "src"
        src_home.mkdir()
        env = dict(os.environ, SELF_HOME=str(src_home), SELF_CALLER="wouter")

        for text in FACTS:
            payload = json.dumps({"name": "fact.learned", "payload": {"text": text}}) + "\n"
            run([SELF_BIN, "hear"], env=env, input_text=payload)

        raw = run([SELF_BIN, "give", "fact.", "-"], env=env)
        acct = json.loads(raw)
        records = sorted(acct.get("record") or [], key=lambda r: r.get("seq", 0))

        lesson = {
            "name": "jepa-predict",
            "intent": INTENT.strip() + "\n",
            "record": records,
        }
        encoded = json.dumps(lesson, indent=2) + "\n"
        OUT_JSON.write_text(encoded)

        # Round-trip verify with `self learn -`
        dst_home = Path(td) / "dst"
        dst_home.mkdir()
        dst_env = dict(os.environ, SELF_HOME=str(dst_home), SELF_CALLER="verifier")
        out = run([SELF_BIN, "learn", "-"], env=dst_env, input_text=encoded)
        sha = hashlib.sha256(encoded.encode()).hexdigest()
        print(json.dumps({
            "path": str(OUT_JSON),
            "bytes": len(encoded.encode()),
            "records": len(records),
            "sha256": sha,
            "learn_ok": "jepa-predict" in out,
        }, indent=2))


if __name__ == "__main__":
    main()
