#!/usr/bin/env python3
"""Build and round-trip verify the inert self-give JSON lesson account
for lejepa-world-model."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OUT_JSON = HERE / "lejepa-world-model.json"

TEMPLATES = (
    (
        "lewm_learner.py",
        "Refittable online LeJEPA (SIGReg) + LeWorldModel cerebellum (# owns: tune): trains end-to-end z=enc(s), z'=z+pred(z,a) with L_pred+lambda*SIGReg, fits instant reward/V probes, runs latent CEM + imagination actor updates, emits surprise_z",
    ),
    (
        "lewm_actor.py",
        "Refittable tiny L1-cache LeWorldModel Spinal Actor reflex (# after: tune): ~4.3 us C99 MLP residual motor policy with atomic weight hot-swap and explicit hardware clamps",
    ),
)

FACTS = [
    "Avoid hardcoding 20+ brittle raw-joint pose scripts: run an end-to-end LeJEPA + LeWorldModel cerebellum (# owns: tune) feeding a tiny L1-cache spinal actor MLP (# after: tune) trained continuously online over unbroken (s, a, s', r) life.",
    "LeJEPA + SIGReg (Balestriero & LeCun, arXiv:2511.08544) & LeWorldModel (Maes et al., arXiv:2603.19312): train z_t = enc(s_t) and z_hat' = z_t + pred(z_t, a_t) end-to-end with ONLY two loss terms: L_pred + lambda * SIGReg([z_t; z_{t+1}]). Zero stop-gradient, zero EMA target network, zero negative pairs, single knob lambda (~0.05), strictly bounded Epps-Pulley gradients.",
    "work/lejepa_world.h (zero-dep C99, passes -std=c99 -O3 -Wall -Wextra -Werror + ASan/UBSan) and work/lejepa_py.py (stdlib ctypes auto-compiler, zero numpy/torch needed) provide lewm_agent_t / LeWorldAgent with ring-buffer replay, exact 17-knot SIGReg, goal-conditioned & reward+value multi-step CEM MPC, differentiable imagination actor updates, calibrated Violation-of-Expectation surprise_z, and few-shot Platonic linear probing (lewm_fit_linear_probe).",
    "Measured G1-scale latency (64->64->64->29, z_dim=32, -O3 -march=native): spinal actor forward 4.3 us, Violation-of-Expectation surprise 12.6 us, imagination actor step 0.55 ms, end-to-end L_pred+SIGReg world step 0.94 ms, multi-step H=4 goal/reward CEM 1.70-1.92 ms, closed-form Cholesky reward+Fitted-V solve 2.58 ms — easily fits inside 50-500 Hz loops when amortized every 10-50 ticks.",
    "When Hermes switches rungs, keep enc/pred and the replay buffer intact: simply update rung reward r(s) and call fit_value() (~2.6 ms) to re-solve the rotation-invariant random-feature reward and value probes on the N(0, I) latent space, OR plan directly toward a target state via reward-free plan_goal_cem(s, s_goal).",
    "Use agent.surprise(s, a, sn) (raw MSE + running EMA z-score) to detect unmodeled contacts, jams, or simulator anomalies in 12.6 us and surface surprise_z in state.tune for embody's wake-on-surprise loop.",
    "Always send explicit full PD fields (q, dq=0, kp, kd, tau=0) with hard [q_min, q_max] clamps and tame Dex3 finger gains (kp<=25, kd<=5) from any spinal NN actor, and pair it with a clean # fallback: damping reflex.",
]


def run(cmd, *, env, cwd=None, input_text=None):
    r = subprocess.run(
        cmd, input=input_text, text=True, capture_output=True, env=env, cwd=cwd, check=False
    )
    if r.returncode != 0:
        raise RuntimeError(f"{cmd} failed ({r.returncode}):\n{r.stderr}\n{r.stdout}")
    return r.stdout


def main():
    readme = (HERE / "README.md").read_text()

    with tempfile.TemporaryDirectory(prefix="lesson-lejepa-") as td:
        src_home = Path(td) / "src"
        src_home.mkdir()
        env = dict(os.environ, SELF_HOME=str(src_home), SELF_CALLER="wouter")

        for name, summary in TEMPLATES:
            code = (HERE / name).read_text()
            run([SELF_BIN, "make", "command", name, summary], env=env, input_text=code)

        for text in FACTS:
            payload = json.dumps({"name": "fact.learned", "payload": {"text": text}}) + "\n"
            run([SELF_BIN, "hear"], env=env, input_text=payload)

        records = []
        seen_ids = set()
        for target in ("command/lewm_learner.py", "command/lewm_actor.py", "fact."):
            raw = run([SELF_BIN, "give", target, "-"], env=env)
            acct = json.loads(raw)
            for rec in acct.get("record") or []:
                rid = rec.get("id")
                if rid and rid not in seen_ids:
                    seen_ids.add(rid)
                    records.append(rec)

        records.sort(key=lambda r: r.get("seq", 0))
        lesson = {
            "name": "lejepa-world-model",
            "intent": readme.strip() + "\n",
            "record": records,
        }
        encoded = json.dumps(lesson, indent=2) + "\n"
        OUT_JSON.write_text(encoded)

        # Round-trip verify with a clean `self learn -` body
        dst_home = Path(td) / "dst"
        dst_home.mkdir()
        dst_env = dict(os.environ, SELF_HOME=str(dst_home), SELF_CALLER="verifier")
        out = run([SELF_BIN, "learn", "-"], env=dst_env, input_text=encoded)
        sha = hashlib.sha256(encoded.encode()).hexdigest()
        print(
            json.dumps(
                {
                    "path": str(OUT_JSON),
                    "bytes": len(encoded.encode()),
                    "records": len(records),
                    "sha256": sha,
                    "learn_ok": "lejepa-world-model" in out,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
