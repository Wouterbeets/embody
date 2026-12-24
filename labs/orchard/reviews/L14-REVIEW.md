# L14 review: developmental order

**Verdict: valid but a negative result. Do not freeze.** The lab's doubt was justified: its own test had only about a 47% chance of passing an effect of the size it set as its mark. I ran five times as many blocks, and they rule out an effect that large for the nominee.

## Could the test detect its own mark?
The mark was a mean gain of at least +0.03, an interval above 0 and no regime below -0.02. Block-to-block spread for arm A is about 0.10. Simulated from the discovery data, score rules only:

| True effect of A | Chance the lab's 36 blocks pass |
|---|---|
| 0 | 2% |
| +0.02 | 24% |
| **+0.03 (the mark)** | **47%** |
| +0.04 | 67% |
| +0.05 | 84% |
| +0.06 | 94% |

So the discovery run alone could not rule out +0.03. Its interval for A reaches +0.055.

**With 180 fresh scratch blocks (60 per regime):**

| Arm | Discovery, 36 blocks | Fresh, 180 blocks |
|---|---|---|
| A sight first (nominee) | +0.022 | **+0.004 [-0.008, +0.015]** |
| C touch first | +0.013 | +0.012 [0.000, +0.024] |
| D balance first | +0.021 | +0.003 [-0.009, +0.016] |
| A, C and D averaged | +0.019 | +0.006 [-0.004, +0.016] |

A, C and D differ only by label in this world, so averaging them is fair. All three intervals stop below +0.03. A tiny benefit of about +0.01 from one sense first is still possible.

## Architecture result
- **The measure has limited room but could have shown the threshold.** Libraries from unrelated worlds differ by about 0.99 by name and 0.68 by function. Two interleaved lives already differ by 0.867 and 0.482, leaving about 0.13 and 0.20. The threshold was 0.05.
- The largest order effect was +0.028 by both measures, with an interval by name of [+0.018, +0.039]. That excludes 0.05.
- Fair wording: order leaves a small trace, smaller than exploration luck (+0.060). It is not "no effect".
- I did not repeat this part on fresh worlds. I recomputed 3 of its 36 blocks and they match the delivered file exactly.

## What I checked

| Check | Finding |
|---|---|
| Reproduction | Discovery rerun as four shards and merged, byte-identical (`db090c67...`). 11 of 11 lab tests pass. |
| Preregistration | Hashes of notes, design, module and tests match. The note is dated 10:13, the discovery file 10:20. |
| Method names | Used only to build the lesson order. |
| Leaks | The learner sees sensors and labels only. Self-selection uses its own errors. |
| Effort | Same lessons, examples and exploration stream in every arm. |
| Baseline | Strong: an oracle scores 0.92 to 1.00 against 0.29 to 0.57, so there was room to beat it. |
| Mechanism ran | With private libraries order has exactly zero effect, as it should. |
| Control | F (random blocks) is not the nominee. |

A also misses the lab's mark in discovery: +0.022 against +0.03, with an interval that includes 0. H's loss of -0.052 is clear, but the overwriting explanation came after the fact, as the lab says.

## Pass mark that confirmation would have used
On fresh seeds: mean at least +0.03, interval above 0, at least 2 of 3 regimes positive and none below -0.03, retention change at least -0.03, worst-skill change at least -0.05. If this question is reopened, about 180 blocks are needed, not 36.

Scripts: `scripts/adv_L14.py`, `scripts/arch_L14.py`. Output is in `logs/`.
