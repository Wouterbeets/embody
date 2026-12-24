# L04 confirmation: hand servo

**Not confirmed. Arm F (outlier gate) repeated its gain, +0.077 on 36 fresh seed blocks, but broke one guard.** Under hand occlusion, moves away from the target rose by 2.7 points, against a limit of 2. All marks were required, so this is a rejection under the lab's own rule. It must not be redrawn.

Score = 1 - final fingertip error / 5 cm, floored at 0. 12 blocks of 24 episodes per regime. Brackets are 95% intervals.

## Discovery against confirmation

| Regime | Discovery gain | Confirmation gain | Confirmation W / L / T | Confirmation score, base to F |
|---|---|---|---|---|
| Camera offset | +0.202 [0.176, 0.227] | +0.188 [0.169, 0.208] | 12 / 0 / 0 | 0.493 to 0.681 |
| Hand occlusion | +0.005 [-0.012, 0.020] | +0.007 [-0.015, 0.026] | 7 / 5 / 0 | 0.679 to 0.686 |
| Moving target | +0.028 [0.010, 0.047] | +0.036 [0.019, 0.053] | 10 / 2 / 0 | 0.527 to 0.563 |
| **Mean, equal weights** | +0.078 [0.066, 0.090] | **+0.077 [0.066, 0.088]** | **29 / 7 / 0** | |

## Pass mark, as preregistered

Guard rows show the change against base.

| Requirement | Camera offset | Hand occlusion | Moving target | Result |
|---|---|---|---|---|
| Mean gain at least +0.03 | | | | +0.077: met |
| No regime below -0.02 | +0.188 | +0.007 | +0.036 | met |
| Lost episodes at most 2 points up | -2.4 | +0.3 | -0.7 | met |
| **Moves away from target at most +0.02 of moves** | -0.170 | **+0.027** (0.125 to 0.151) | -0.015 | **missed** |
| No-motion episodes at most 1 point up | 0 | 0 | 0 | met |
| Error in wrong-hand episodes at most 2 mm up | -10.6 | -1.6 | -1.8 | met |

## Reading the miss
- Discovery passed this guard narrowly, at +0.0196. Before the freeze, the reviewer put the true rise at +0.015 [0.012, 0.019] on 480 blocks and gave this guard about a 65% chance of passing.
- That estimate suggests the miss may be bad luck. It does not change the verdict, because the reviewer ruled out excusing or redrawing it in advance.
- What stands: in this run the gain over the lab's baseline appeared again, nearly all of it from the displaced camera. Under occlusion F has no measurable gain and more moves in the wrong direction.

## Limits
From the review, and not tested by confirmation:
- **The gain disappears once the baseline learns its camera.** When one camera error lasted 24 reaches, F led a baseline with memory by only +0.002, and trailed it by 0.017 with joint and fingertip errors also fixed. The learned camera was level or ahead from about the fifth reach.
- The most this could ever have supported is: "until the camera is calibrated, or just after it is knocked, trust the gated gap between seen hand and seen target."
- The gate depends on the other hand being far away. With it about 6 cm from the working palm, the gate added only about +0.016.

## How it was run
- Study, preregistration, tests and discovery hashes matched the preregistration and review before the freeze. I read the study code before running it.
- One freeze (2026-12-23 11:21:05 UTC) nominated F, the reviewed arm. It was saved here before confirmation started.
- One confirmation in a separate clean kit copy, 11:21:53 to 11:22:07 UTC. 36 of 36 pairs, no interruption, retry or exclusion. Kit files matched the calibration checksums before and after. `board.py status` reports RECEIVED, which means complete, not accepted.
- `judge.py` was written, and checked on discovery data, before the freeze. Guards pool the 12 blocks of a regime, as the lab and reviewer did. Score intervals are 20,000 bootstrap draws over whole seed blocks within each regime. Full output: `judge-output.txt`.
- Python 3.13.18, Linux. I did not rerun the lab tests or discovery; the reviewer did both.
- `freeze.json` and `confirmation.json` contain the nonce. Don't pass them to lab threads.

| File | sha256 |
|---|---|
| studies/L04.py | `87054e5a18cfe9990e5307125be2386a0718acd6d6e37010b9f619662778bc9b` |
| discovery.json | `ef6867b144d564237696036853907c548a28fbea5453a94917870922b9789705` |
| freeze.json | `6c16588cec9e06163b0776a5a0d7cedcee2d5ed0e17a12a4110aca3f00d81b90` |
| confirmation.json | `4eaed24d066387cb459735a64e9691f235f7713e50cc671820fdff83f19cc304` |
| judge.py | `79b0a53410cbba7345152f705624a8b4b36f6a9ce78a7d2b9eeb94943765fa0f` |
