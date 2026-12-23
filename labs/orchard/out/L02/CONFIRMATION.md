# L02 confirmation: last useful look

**Confirmed. Arm C (late look) beat the baseline by +0.151 on 36 fresh seed blocks, and every pass mark was met.** This shows that the result holds on new seeds of the same synthetic world. It says nothing about other error sizes or a real robot.

Score = successful reaches, each reduced for extra time and path. 12 blocks of 48 reaches per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, base to C |
|---|---|---|---|---|
| Straight | +0.171 [0.138, 0.203] | +0.197 [0.159, 0.232] | 12 / 0 / 0 | 0.556 to 0.753 |
| Side entry | +0.129 [0.092, 0.168] | +0.118 [0.083, 0.152] | 12 / 0 / 0 | 0.633 to 0.751 |
| High target | +0.166 [0.127, 0.203] | +0.138 [0.110, 0.176] | 12 / 0 / 0 | 0.603 to 0.741 |
| **Mean, equal weights** | +0.155 [0.134, 0.177] | **+0.151 [0.131, 0.172]** | **36 / 0 / 0** | |

## Pass mark, as preregistered

| Requirement | Straight | Side entry | High target | Result |
|---|---|---|---|---|
| Mean gain at least +0.05, interval above 0 | | | | +0.151, lower end +0.131: met |
| Gain above 0 in each regime | +0.197 | +0.118 | +0.138 | met |
| Approach time at most base + 0.25 s | +0.20 | +0.20 | +0.20 | met |
| Path ratio at most base + 0.03 | +0.012 | +0.012 | +0.013 | met |
| Rejected motions at most base + 2% of reaches | 0 | 0 | 0 | met (none in either arm) |
| 90th percentile gate error no higher, mm | -3.4 | -1.9 | -2.0 | met |

Gate error is the 90th percentile within each block, averaged over the 12 blocks.

## Limits
- From the review: break-even is near 0.6 times the assumed drift and body errors, and at half their size C loses. Confirmation used the assumed sizes, so it does not test this.
- Say "late looks help when drift and calibration error leave an early-look reach failing often", not "late looks help".
- C and G (planned handoff) were not separated in discovery. Only C was confirmed.

## How it was run
- Study, preregistration and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 10:41:54 UTC) nominated C, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy: 10:42:20 to 10:42:47 UTC, 27 s. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED.
- `judge.py` was written, and checked on discovery data, before the freeze. Intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L02.py | `185dfdcac7d64efcf827dbf2f2f95c592456e83ae74787773f00d8e16f73ab9d` |
| discovery.json | `d6138e0c8b2d9e3330b2e11d762f8b187be17e2499a0ea4c1f5dca876db559c5` |
| freeze.json | `ad9c424f370d721b298286f54d8a23468bb574cb7cf564ea94d421cf0163c5d2` |
| confirmation.json | `377b5df24cd2a639881f42620b718442231ae9388a9d466fcccfd940da1a5907` |
| judge.py | `9a630ae18260df9353497b2f7dab5196eca50c92ca604558bf290950292be1d0` |
