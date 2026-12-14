#!/usr/bin/env python3
"""Build and round-trip verify the inert self-give JSON lesson account
for visual-cortex-primitives."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
EMBODY_BIN = os.environ.get("EMBODY_BIN", "/home/wouter/embody/embody")
OUT_JSON = HERE / "visual-cortex-primitives.json"

SENSES = (
    ("v1_motion", "V1/MT compiled C sense: luma diff, EMA motion, block-matching optical flow, dHash+MAD scene_cut novelty bank"),
    ("v1_edges", "V1 compiled C sense: 3x3 Sobel projections (horizon/vertical peaks) and 4x3 unsigned HOG orientation grid"),
    ("v4_blobs", "V4 compiled C sense: RGB->HSV threshold + 4-connected top-4 blobs with live # owns: tune HSV threshold overrides"),
)

FACTS = [
    "Every vision world (Unitree G1, OoT, Project Zomboid, desktop CU) shares the same 64-byte RETA v1 RGB24 mmap header (magic, version, seq, width, height, channels, reserved, t_ms, pad[24], pixels[]).",
    "lessons/vision/embody_vision.h (360 LOC, zero-dep C99, passes -O3 -Wall -Wextra -Werror + ASan/UBSan) provides ev_open/ev_read/ev_close, Viola-Jones integral image (ev_integral/ev_box), 3x3 Sobel + HOG (ev_edges), block-matching optical flow (ev_track), RGB->HSV 4-connected blobs (ev_blobs), ZNCC/SAD template match (ev_find), and 64-bit dHash+MAD novelty bank.",
    "Measured live through freshly built embody over real mmap RetinaShm (500 measured + 12 warmup frames per resolution, zero skipped ticks across 1,536 lockstep ticks): 320x240 round-trip p50/p95/p99 1.10/1.16/1.23 ms (motion 116 us, edges 559 us, blobs 113 us); 480x360 2.07/2.26/2.40 ms (motion 194 us, edges 1283 us, blobs 252 us); 1280x720 stride-3 (427x240) 1.47/1.66/1.80 ms (motion 171 us, edges 777 us, blobs 184 us).",
    "Senses run before slots in embody: to tune visual thresholds from an # owns: tune evo slot, pass the winning tune act through a # after: tune world act and echo it back next tick as vision_tune (verified live switching v4_blobs from default red to slot-selected green).",
    "For tear-free concurrent RetinaShm reads, writers should bracket pixel updates with ev_begin_write/ev_end_write (63-bit seq + busy bit); legacy publish-after-copy writers like G1 stay readable, though overlapping writes need external synchronization if strict coherence is required.",
    "Crop before running ev_edges or ev_find when targeting a strict 2 ms (500 Hz) budget — edges dominate per-frame compute; motion and blobs each run in ~113-252 us.",
    "Use # when: motion.scene_cut=1 on a lightweight reflex proposing wake_mind so the LLM only wakes on genuinely novel screens/scenes instead of polling frames.",
]


def run(cmd, *, env, cwd=None, input_text=None):
    r = subprocess.run(
        cmd,
        input=input_text,
        text=True,
        capture_output=True,
        env=env,
        cwd=cwd,
        check=False,
    )
    if r.returncode != 0:
        raise RuntimeError(f"{cmd} failed ({r.returncode}):\n{r.stderr}\n{r.stdout}")
    return r.stdout


def main():
    readme = (HERE / "README.md").read_text()

    with tempfile.TemporaryDirectory(prefix="lesson-vision-") as td:
        src_home = Path(td) / "src"
        src_home.mkdir()
        env = dict(os.environ, SELF_HOME=str(src_home), SELF_CALLER="wouter")

        for name, summary in SENSES:
            packed = run(
                [EMBODY_BIN, "pack", name, f"{name}.c", "--resident", "jsonl", "--sense", "always"],
                env=env,
                cwd=str(HERE),
            )
            run(
                [SELF_BIN, "make", "command", name, summary],
                env=env,
                input_text=packed,
            )

        for text in FACTS:
            payload = json.dumps({"name": "fact.learned", "payload": {"text": text}}) + "\n"
            run([SELF_BIN, "hear"], env=env, input_text=payload)

        records = []
        seen_ids = set()
        for target in ("command/v1_motion", "command/v1_edges", "command/v4_blobs", "fact."):
            raw = run([SELF_BIN, "give", target, "-"], env=env)
            acct = json.loads(raw)
            for rec in acct.get("record") or []:
                rid = rec.get("id")
                if rid and rid not in seen_ids:
                    seen_ids.add(rid)
                    records.append(rec)

        records.sort(key=lambda r: r.get("seq", 0))
        intent = (
            "# Visual Cortex Primitives (`embody_vision.h` + Composable `# sense:` Layers)\n\n"
            "Zero-dependency C99 visual cortex primitives and three tiny (<1 KB) composable `# sense: always` residents "
            "(`v1_motion`, `v1_edges`, `v4_blobs`) built for the shared 64-byte `RetinaShm` RGB24 mmap layout "
            "(+0 root kernel LOC). Verified live through `embody` across 320×240, 480×360, and 1280×720 (stride-3) "
            "with zero skipped ticks, strict `-std=c99 -O3 -Wall -Wextra -Werror`, and ASan/UBSan.\n\n"
            + readme.strip()
            + "\n\n## Learn Into Any Fresh Body\n\n"
            + "```sh\n"
            + "curl -fsS https://embody.beets.cloud/lessons/visual-cortex-primitives.json | self learn -\n"
            + "```\n"
        )
        lesson = {
            "name": "visual-cortex-primitives",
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
                    "learn_ok": "visual-cortex-primitives" in out,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
