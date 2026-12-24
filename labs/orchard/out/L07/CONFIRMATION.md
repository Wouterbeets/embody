# L07 confirmation: saved stumble

**Confirmed. Arm C (soft spatial risk) beat the baseline by +0.019 on 36 fresh seed blocks, and every pass mark was met.** The effect is small. This shows that it holds on new seeds of the same synthetic world, and nothing more.

Score = ideal time divided by time spent, 0 for a trip never completed. 12 blocks of 360 trips per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, base to C |
|---|---|---|---|---|
| Persistent blocker | +0.024 [0.019, 0.030] | +0.018 [0.014, 0.023] | 12 / 0 / 0 | 0.640 to 0.659 |
| Harmless brush | +0.028 [0.023, 0.034] | +0.026 [0.021, 0.031] | 12 / 0 / 0 | 0.757 to 0.782 |
| Blocker later removed | +0.010 [0.005, 0.016] | +0.013 [0.008, 0.018] | 11 / 1 / 0 | 0.789 to 0.802 |
| **Mean, equal weights** | +0.021 [0.018, 0.024] | **+0.019 [0.016, 0.022]** | **35 / 1 / 0** | |

## Pass mark, as preregistered

Guard rows show the change per trip against base.

| Requirement | Persistent blocker | Harmless brush | Blocker later removed | Result |
|---|---|---|---|---|
| Mean gain at least +0.010, interval above 0 | | | | +0.0188, lower end +0.0161: met |
| Gain at least 0 in each regime | +0.018 | +0.026 | +0.013 | met |
| Failures no higher | -0.046 | -0.006 | -0.030 | met |
| Repeat hits no higher | -0.104 | -0.249 | -0.063 | met |
| Trips given up at most +0.005 | 0 | 0 | 0 | met (none in either arm) |
| False detour at most +0.25 steps | -0.006 | +0.096 | -0.016 | met |

False detours under harmless brushes roughly double (0.082 to 0.178 steps per trip), as in discovery, and stay within the limit.

## Limits
- From the review: the gain falls to between +0.007 and +0.009, below this lab's own mark, when every trip has a single shortest route. Confirmation used the delivered world, so it does not test this.
- Say "remember a save when choosing between routes of similar length". It is not support for real detours.
- That saves predict failures is an assumption of the world. C, H and F were not ranked by discovery, and only C was confirmed.

## How it was run
- Study, preregistration and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 10:41:54 UTC) nominated C, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy: 10:42:48 to 10:43:00 UTC, 12 s. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED.
- `judge.py` was written, and checked on discovery data, before the freeze. Intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L07.py | `9e456cddcb26d869c17eb283e397ea4845aa15da5c1f1d9e2a49537cff06b48e` |
| discovery.json | `0db857f2b22cd8a76188596525e980c4136f81924f66d727973521049f64a982` |
| freeze.json | `88773ff0889ac1b5953f481bf8d0abb28b49d447b24185ccde6330740a683a17` |
| confirmation.json | `316689dc0aa9b66c706a5fbcb34e48b82d0f992e40e35d896fa42758c7c513ee` |
| judge.py | `9a630ae18260df9353497b2f7dab5196eca50c92ca604558bf290950292be1d0` |
