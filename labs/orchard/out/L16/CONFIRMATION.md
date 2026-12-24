# L16 confirmation: combining lineages

**Confirmed, for a narrow claim, and not recommended for the shortlist. Arm D (learned selector) beat picking the better parent by +0.037 on 36 fresh seed blocks, and every pass mark was met.** Simply testing the merge gets within 0.006 of D, so this says almost nothing about choosing by situation. The reviewer advises against shortlisting D for the real simulator. The result holds on new seeds of the same toy world, nothing more.

Score = share of scored time on target with the load held. 12 blocks of 8 bodies (1,200 test episodes) per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, base to D |
|---|---|---|---|---|
| Compatible | +0.049 [0.039, 0.059] | +0.041 [0.030, 0.053] | 12 / 0 / 0 | 0.502 to 0.544 |
| Hidden dependency | +0.030 [0.022, 0.039] | +0.030 [0.025, 0.035] | 12 / 0 / 0 | 0.456 to 0.486 |
| Shifting environment | +0.033 [0.026, 0.041] | +0.038 [0.028, 0.049] | 12 / 0 / 0 | 0.478 to 0.516 |
| **Mean, equal weights** | +0.038 [0.033, 0.043] | **+0.037 [0.031, 0.042]** | **36 / 0 / 0** | |

## Pass mark, as preregistered

Guard rows show the change against base.

| Requirement | Compatible | Hidden dependency | Shifting | Result |
|---|---|---|---|---|
| Mean gain at least +0.020 | | | | +0.037: met |
| At least 24 of 36 pairs won | | | | 36: met |
| Gain above 0 in every regime | +0.041 | +0.030 | +0.038 | met |
| Worst specialty at most 0.01 lower | +0.061 | +0.051 | +0.067 | met |
| Drops at most 2 points higher | -1.8 | -2.2 | -0.8 | met |

## Limits
From the review's 240 fresh bodies per regime, and not tested by confirmation:
- **Most of D is "test the merge".** Testing both parents and the merge, without reading the situation, came within +0.003, +0.004 and +0.006 of D.
- **Simpler rivals scored higher.** The better parent gripping 40% harder, with no testing, beat D in all three regimes, although it would fail the worst-specialty guard in hidden dependency. One generalist with the same training effort won clearly in two regimes and tied in the third, but dropped 2 to 4 points more loads.
- The baseline is capped at 0.004 to 0.006 above its score, because it can only choose between two parents. D has room that the baseline lacks.
- What is left for D: if you already hold two finished specialists and can only practise their own tasks, testing the merge before using it is a small, safe gain.

Say: "given two finished specialists, a selector that may also use their merge beats choosing the better parent, without more dropped loads." Nothing about context, or about merging being better than further training.

## How it was run
- Study, preregistration, tests and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 11:42:20 UTC) nominated D, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy, 11:42:49 to 11:43:21 UTC. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED, which means complete, not accepted.
- `judge.py` was written, and checked on discovery data, before the freeze. Score intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L16.py | `933a55e17b0070062f57f52c8655dc7c28d076fd1b6db890d72c3af01a7101c4` |
| discovery.json | `9720b8947b2b278faa65fec3cb3bc710b60914f414413775a353eb7c35596f8c` |
| freeze.json | `f52f7692951c7378c92ccf320a745816ff566b263b105c1b9c738906306baf5c` |
| confirmation.json | `915ac09e6cc1c06e0f833d8704f42c53144e2310b55435b5b3bac8eb4d7e69ff` |
| judge.py | `67be586af4066b3a704295d982c18499f88e909e2712f9d511dbc27908ec29de` |
