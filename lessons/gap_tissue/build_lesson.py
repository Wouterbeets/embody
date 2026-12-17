#!/usr/bin/env python3
"""Build and round-trip verify the inert self-give JSON lesson account
for gap-junction-tissue."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OUT_JSON = HERE / "gap-junction-tissue.json"

TEMPLATES = (
    (
        "tissue_body.py",
        "Refittable single-reflex SIGReg Gap-Junction Bioelectric Tissue body: ~11.6 us 4-cell 50 Hz step + background pthread running ~125 plasticity cycles/sec (SIGReg + Platonic R_ij + Bochner RFF Fitted-V + H=4 BPTT)",
    ),
)

FACTS = [
    "Use ONE uniform bioelectric cellular primitive instead of bolting separate fast/mid/slow/planner/keyframe boxes together: work/gap_tissue.h + work/gap_tissue_py.py (pre-compiled libgap_tissue.so, zero numpy/torch) gives 4 identical SIGReg cells coupled by Platonic orthogonal gap junctions (g_ij, R_ij) across natural RC timescales (alpha=0.85 -> 0.06).",
    "Never cram backprop synchronously into the 50 Hz motor loop: call tissue.start_plasticity() once at startup so a dedicated C pthread runs ~125 full plasticity cycles/sec (SIGReg + Platonic R_ij + bounded Bochner RFF Fitted-V + H=4 BPTT imagination with N(0,I) trust region) while tissue.step(obs, valence) runs lock-free in 11.6 us at 50-500 Hz!",
    "Surprise modulates gap-junction conductance automatically: when local cells predict cleanly, junctions stay quiet; when surprise spikes (wall, fall, contact jam), conductance opens wider to recruit slower/wider cells. Expose stats() (stress_z, conductance, pred_loss, sigreg, iters) and use state['spatial'] (8-ray clearance_8 + min_m + open_dir) + 3-panel retina (head | 3rd-person | bird's-eye) for true room awareness.",
    "NEVER smuggle a hardcoded keyframe pose table (e.g. SymmetricPrior + 3500-iter warmup cloning) into work/gap_tissue_py.py: let the genuine online gap-junction tissue learn from unbroken live physics, keep every reflex file < 4 KB, enforce full PD clamps + tame Dex3 finger gains (kp<=25, kd<=5) + slew limits, and pair with # fallback: damp.",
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

    with tempfile.TemporaryDirectory(prefix="lesson-tissue-") as td:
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
        for target in ("command/tissue_body.py", "fact."):
            raw = run([SELF_BIN, "give", target, "-"], env=env)
            acct = json.loads(raw)
            for rec in acct.get("record") or []:
                rid = rec.get("id")
                if rid and rid not in seen_ids:
                    seen_ids.add(rid)
                    records.append(rec)

        records.sort(key=lambda r: r.get("seq", 0))
        lesson = {
            "name": "gap-junction-tissue",
            "intent": readme.strip() + "\n",
            "record": records,
        }
        encoded = json.dumps(lesson, indent=2) + "\n"
        OUT_JSON.write_text(encoded)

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
                    "learn_ok": "gap-junction-tissue" in out,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
