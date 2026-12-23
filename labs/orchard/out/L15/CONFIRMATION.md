# L15 confirmation: learning from peers

**Confirmed, for a narrow claim. Arm E (claim plus check) beat practising alone by +0.238 on 36 fresh seed blocks, and every pass mark was met.** What is confirmed is E's gain over a lone learner with the same number of its own trials, on new seeds of the same synthetic world. "Task facts cross, body facts don't" is **not** a finding: the reviewer rejected it because the world builds it in.

Score = success on held-out cases of new skills. 12 blocks of 240 cases per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, solo to E |
|---|---|---|---|---|
| Matching bodies | +0.350 [0.318, 0.385] | +0.306 [0.259, 0.354] | 12 / 0 / 0 | 0.555 to 0.861 |
| Different calibrations | +0.307 [0.272, 0.340] | +0.294 [0.260, 0.330] | 12 / 0 / 0 | 0.575 to 0.869 |
| Contradictory lessons | +0.115 [0.054, 0.179] | +0.113 [0.076, 0.148] | 11 / 1 / 0 | 0.551 to 0.664 |
| **Mean, equal weights** | +0.257 [0.231, 0.284] | **+0.238 [0.215, 0.261]** | **35 / 1 / 0** | |

## Pass mark, as preregistered

Guard rows show the change against base.

| Requirement | Matching | Different calibrations | Contradictory | Result |
|---|---|---|---|---|
| Mean gain at least +0.05 | | | | +0.238: met |
| No regime below -0.03 | +0.306 | +0.294 | +0.113 | met |
| Earlier skills at most 0.03 lower | +0.011 | -0.005 | +0.008 | met |
| Wrong approach at most 0.03 higher | -0.070 | -0.060 | -0.007 | met |

## Limits
From the review, and not tested by confirmation:
- **The clean split between body and task is an assumption of the world.** When half of each contact point belonged to the body and the rules shifted too, E's gain with different calibrations fell to **+0.12** [0.07, 0.18].
- E can lose: by 0.046 with an unrelated donor, and by about 0.09 when every lesson is false (the lab's own run).
- Checking pays much less than the lab reported. Against an unchecked version with looser trust, E led by only +0.025 to +0.035.
- E saves the receiver's trials, not total practice. Each donor adds 30 inherited trials.
- E's lead over G in discovery was a coin flip. Only E was confirmed.

Say: "in this synthetic world, a receiver that tests a donor's claims with two trials per skill beats practising alone for the same number of its own trials, when no more than half the lessons are false."

## How it was run
- Study, preregistration, tests and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 11:42:20 UTC) nominated E, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy, 11:42:31 to 11:42:48 UTC. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED, which means complete, not accepted.
- `judge.py` was written, and checked on discovery data, before the freeze. Score intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L15.py | `22e8ad5c0902344f6eeb4efccdda8e4201714aa55b4c7e97d844420d11376727` |
| discovery.json | `1a587853769d627d6f2388cb18f5c910c2e81b41c5612b357f109af1293ecc06` |
| freeze.json | `7ddf8b33fb2217b442690c6dfb3ac30c316b950be907b5516559901f03c182dc` |
| confirmation.json | `306ed052d17207cdc030c5f9a4c5d59a3ca6926c993b9ba23bd7dc8647a4e223` |
| judge.py | `67be586af4066b3a704295d982c18499f88e909e2712f9d511dbc27908ec29de` |
