# L03 confirmation: sensor time

**Confirmed against the lab's baseline. Arm G (bounded fused clock) gained +0.071 on 36 fresh seed blocks, and every pass mark was met. About half of that gain goes away against a stronger baseline.** This shows that the result holds on new seeds of the same synthetic world, not on a real robot.

Score = share of targets closed on within 15 mm. 12 blocks of 96 targets per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, base to G |
|---|---|---|---|---|
| Fixed delay | +0.088 [0.066, 0.109] | +0.073 [0.048, 0.095] | 11 / 1 / 0 | 0.731 to 0.804 |
| Jitter and dropouts | +0.050 [0.027, 0.074] | +0.060 [0.037, 0.083] | 11 / 1 / 0 | 0.675 to 0.734 |
| Drifting clock | +0.067 [0.038, 0.098] | +0.079 [0.055, 0.110] | 12 / 0 / 0 | 0.732 to 0.811 |
| **Mean, equal weights** | +0.068 [0.054, 0.083] | **+0.071 [0.056, 0.085]** | **34 / 2 / 0** | |

## Pass mark, as preregistered

Guard rows show the change against base, in points of targets.

| Requirement | Fixed delay | Jitter and dropouts | Drifting clock | Result |
|---|---|---|---|---|
| Mean gain at least +0.03 | | | | +0.071: met |
| Gain at least +0.02 with jitter | | +0.060 | | met |
| No regime below -0.02 | +0.073 | +0.060 | +0.079 | met |
| Wrong closes at most 1 point up | -1.6 | -1.0 | -0.9 | met |
| Non-attempts at most 2 points up | -0.1 | 0.0 | -0.1 | met |

## Limits
From the review, and not tested by confirmation:
- **Quote two numbers.** On the reviewer's own fresh blocks, G gained +0.068 over the lab's baseline but only **+0.028** over a stronger baseline that trusts the seen palm less while the hand moves fast. About 60% of the headline gain needs no better clock. This confirmation compares G with the lab's baseline only.
- The claim is for a swaying body. With a still waist, the lab found G no better than its rival that stops learning camera bias while the hand moves.
- The room for improvement was tuned to about 8 points, so the size of the gain belongs to this world. Encoders are noise-free, which favours matching clocks.

## How it was run
- Study, preregistration, tests and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 11:21:05 UTC) nominated G, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy, 11:21:16 to 11:21:52 UTC. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED, which means complete, not accepted.
- `judge.py` was written, and checked on discovery data, before the freeze. Guards pool the 12 blocks of a regime, as the lab and reviewer did. Score intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L03.py | `05fcb62c09dce9182509329869d95a61ab686eaabd2c9ca49b304f216f2e268d` |
| discovery.json | `02cc407096b7465b1ee0812ec8da67ea904e99de0defbeba44afcf773e7ac5b0` |
| freeze.json | `0a049585f2f462855744706521c2b46fde2251a0f4ceecc0d2161b47cc288469` |
| confirmation.json | `444aeec313f405c585e0594267846b3b81eef4c8f24c2cc84a32ca66da79951b` |
| judge.py | `79b0a53410cbba7345152f705624a8b4b36f6a9ce78a7d2b9eeb94943765fa0f` |
