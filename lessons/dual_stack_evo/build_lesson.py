#!/usr/bin/env python3
"""Build and round-trip verify the inert self-give JSON lesson account
for dual-stack-evo-slot."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OUT_JSON = HERE / "dual-stack-evo-slot.json"

FACTS = [
    "Dual-stack pattern uses embody's existing # owns: tune resident upstream of # after: tune consumer (+0 root kernel LOC).",
    "Lagged multi-pool service (bench/evo_slot, 3 seeds, 538,849 arrivals): dual_stack 0.887 overall (60,735 misses, 4 wakes, $0.106) vs llm_only 0.762 (128,266 misses, 9 wakes, $0.163) and evo_only 0.842 (85,257 misses, 0 wakes, collapses on dead route).",
    "500 Hz 12-DOF MuJoCo humanoid (bench/robo_evo, 2 seeds, 180,000 real-time ticks, no inference pause): dual_stack 89.99% uptime and 8 falls (95.47% pre-FW / 84.50% post-FW, p99 0.44 ms, 2 wakes, $0.072) vs llm_only 65.96% / 28 falls and evo_only 65.24% / 29 falls (97.50% pre-FW, 32.98% post-FW).",
    "Never use binary last_bet.kept as a fitness objective; echo (applied_version, sample_count, numeric_score) from the world or consumer so delayed credit attribution is exact.",
    "Enforce strict lease expiry (TTL), shape/finiteness validation, hard safety clamps, and safe nominal fallback inside the consumer reflex.",
    "At 500 Hz, per-act event persistence dropped 27-30% of replies; enabling embody's existing free guard on hot motor acts cut missing replies to ~0.05% with p99 0.44 ms.",
    "Never write bets that only check clock advancement (t>@0+250): a reflex can rack up 1,074 keeps and 0 misses while making zero task progress.",
    "In Unitree G1 live logs (Qwen4-35B, 4 wakes, 129.2 min), ~77 min (~60%) went to ad-hoc shell-sleep search loops and scalar edits; hand continuous scalar search to # owns: tune and keep morphology, signs, and phase structure with the mind.",
]


def run(cmd, *, env, input_text=None):
    r = subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    if r.returncode != 0:
        raise RuntimeError(f"{cmd} failed ({r.returncode}):\n{r.stderr}\n{r.stdout}")
    return r.stdout


def main():
    readme = (HERE / "README.md").read_text()
    tune_src = (HERE / "tune_resident.py").read_text()
    consumer_src = (HERE / "consumer_resident.py").read_text()

    with tempfile.TemporaryDirectory(prefix="lesson-evo-") as td:
        src_home = Path(td) / "src"
        src_home.mkdir()
        env = dict(os.environ, SELF_HOME=str(src_home), SELF_CALLER="wouter")

        run(
            [
                SELF_BIN,
                "make",
                "command",
                "tune_resident.py",
                "Refittable bottom-up evolutionary tuner (# owns: tune, versioned lease, echo attribution)",
            ],
            env=env,
            input_text=tune_src,
        )
        run(
            [
                SELF_BIN,
                "make",
                "command",
                "consumer_resident.py",
                "Refittable consumer reflex (# after: tune, strict TTL/clamps, nominal fallback, warm-repair alarm)",
            ],
            env=env,
            input_text=consumer_src,
        )
        for text in FACTS:
            payload = json.dumps({"name": "fact.learned", "payload": {"text": text}}) + "\n"
            run([SELF_BIN, "hear"], env=env, input_text=payload)

        # Export commands and facts via real `self give` and combine into one inert account.
        records = []
        seen_ids = set()
        for target in ("command/tune_resident.py", "command/consumer_resident.py", "fact."):
            raw = run([SELF_BIN, "give", target, "-"], env=env)
            acct = json.loads(raw)
            for rec in acct.get("record") or []:
                rid = rec.get("id")
                if rid and rid not in seen_ids:
                    seen_ids.add(rid)
                    records.append(rec)

        records.sort(key=lambda r: r.get("seq", 0))
        intent = (
            readme.strip()
            + "\n\n## Learn Into Any Fresh Body\n\n"
            + "```sh\n"
            + "curl -fsS https://embody.beets.cloud/lessons/dual-stack-evo-slot.json | self learn -\n"
            + "```\n"
        )
        lesson = {
            "name": "dual-stack-evo-slot",
            "intent": intent,
            "record": records,
        }
        encoded = json.dumps(lesson, indent=2) + "\n"
        OUT_JSON.write_text(encoded)

        # Round-trip verify with a clean `self learn -` body.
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
                    "learn_out": out.strip(),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
