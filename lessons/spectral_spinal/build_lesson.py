#!/usr/bin/env python3
"""Build and round-trip verify the inert self-give JSON lesson account
for spectral-spinal-rl."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OUT_JSON = HERE / "spectral-spinal-rl.json"

TEMPLATES = (
    (
        "spinal_learner.py",
        "Refittable online Spectral Representation RL cerebellum (# owns: tune): learns transition PMI <phi(s,a), mu(s')>, solves linear Q=<phi,eta> + elliptical UCB, trains tiny spinal MLP actor, publishes atomic weights",
    ),
    (
        "spinal_actor.py",
        "Refittable tiny L1-cache Spinal NN consumer reflex (# after: tune): ~4 us C99 MLP residual motor policy with atomic weight hot-swap and explicit hardware clamps",
    ),
)

FACTS = [
    "Avoid the anthropomorphic imitation local minimum (hardcoding 20+ brittle raw-joint keyframe scripts): put tiny L1-cache neural networks at the spinal level (# after: tune) trained continuously online by a Spectral Representation RL cerebellum (# owns: tune).",
    "Unified Spectral RL (Bo Dai et al., arXiv:2512.15036 & arXiv:2601.20154): factorize the transition operator PMI P(s'|s,a)/P(s') ~= <phi(s,a), mu(s')> purely from unbroken (s, a, s') life transitions (zero resets, zero reward required), making every policy's value function linear: Q^pi(s,a) = <phi(s,a), eta^pi>.",
    "work/spectral_spinal.h (zero-dep C99, passes -std=c99 -O3 -Wall -Wextra -Werror + ASan/UBSan) and work/spectral_py.py (stdlib ctypes auto-compiler, zero numpy/torch needed) provide sp_agent_t / SpectralAgent with ring-buffer replay, 4-negative Spectral Contrastive PMI loss, 4-iteration Fitted-Q ridge solver, exact elliptical UCB curiosity sqrt(phi^T Sigma^-1 phi), fast CEM planning, and exact analytical policy gradients through phi(s,a).",
    "Measured G1-scale latency (64->64->64->29, feat=32, -O3 -march=native): spinal MLP forward pass 4.1 us, 48-sample CEM 0.55 ms, analytical actor PG step 0.74 ms, 4-negative spectral PMI step 2.08 ms, 4-iter Fitted-Q ridge solve 3.63 ms — easily fits inside a 20 ms (50 Hz) or 2 ms (500 Hz) live loop when amortized every 10-50 ticks.",
    "When Hermes switches rungs, keep the learned dynamics basis phi(s,a)/mu(s') and replay buffer intact: simply change the rung reward r(s) and call fit_q() (~3.6 ms) to re-solve linear eta^pi without forgetting prior physics or retraining from scratch.",
    "Always send explicit full PD fields (q, dq=0, kp, kd, tau=0) with hard [q_min, q_max] clamps and tame Dex3 finger gains (kp<=25, kd<=5) from any spinal NN actor, and pair it with a clean # fallback: damping reflex.",
    "For multi-phase or whole-body scaling (Semi-MDP Spectral Skills): freeze proven lower-rung skills and expose higher control through parameterized slots (# owns: body_goal, # owns: arm_goal, # owns: hand_goal) rather than cramming all routing into one >4 KB posture file.",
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

    with tempfile.TemporaryDirectory(prefix="lesson-spectral-") as td:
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
        for target in ("command/spinal_learner.py", "command/spinal_actor.py", "fact."):
            raw = run([SELF_BIN, "give", target, "-"], env=env)
            acct = json.loads(raw)
            for rec in acct.get("record") or []:
                rid = rec.get("id")
                if rid and rid not in seen_ids:
                    seen_ids.add(rid)
                    records.append(rec)

        records.sort(key=lambda r: r.get("seq", 0))
        lesson = {
            "name": "spectral-spinal-rl",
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
                    "learn_ok": "spectral-spinal-rl" in out,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
