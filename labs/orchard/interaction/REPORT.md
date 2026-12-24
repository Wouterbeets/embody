# Do the late look (L02) and the fused clock (L03) work together?

**They help each other a little, but the pair should not be adopted.** The interaction is +0.015 [+0.009, +0.022], and the preregistered mark for it was met. The other three marks failed: the pair scores 0.023 below a strong control that looks early and assumes a fixed delay. The clock makes a late look less costly. It does not make it pay in this world.

One synthetic world on public G1 geometry: kinematics only, no contact, images or physical robot. Separate from the campaign's 384 comparisons. Not independently reviewed.

## Why this pair
L02's own counterexample is timing: with high latency, a late look is worse than none. L03 is about working out when a frame was taken. L07 with L08 looked weaker, because the L08 review found its planner no better than a simple last-resort rule.

## Result
5,760 fresh worlds (3 conditions x 40 blocks x 48 reaches), each met by all four arms. Score = L02's: a successful reach, reduced for time and path. Brackets are block-bootstrap intervals, 95% for the mean and 98.3% per condition.

| Score | Still waist | Swaying waist | Swaying, uneven delay | Mean |
|---|---|---|---|---|
| control: early look, fixed delay | 0.765 | 0.697 | 0.701 | 0.721 |
| A: late look | 0.747 | 0.688 | 0.600 | 0.678 |
| B: fused clock | 0.766 | 0.701 | 0.705 | 0.724 |
| AB: both | 0.750 | 0.716 | 0.625 | 0.697 |

| Effect | Still waist | Swaying waist | Swaying, uneven delay | Mean |
|---|---|---|---|---|
| A - control | -0.018 [-0.046, +0.011] | -0.009 [-0.037, +0.020] | -0.100 [-0.131, -0.070] | **-0.042** [-0.056, -0.029] |
| B - control | +0.002 [-0.002, +0.005] | +0.005 [-0.007, +0.017] | +0.005 [-0.007, +0.016] | **+0.004** [-0.001, +0.008] |
| AB - control | -0.014 [-0.041, +0.012] | +0.019 [-0.007, +0.047] | -0.075 [-0.107, -0.043] | **-0.023** [-0.037, -0.010] |
| AB - A | +0.004 [-0.002, +0.009] | +0.028 [+0.018, +0.038] | +0.025 [+0.012, +0.038] | **+0.019** [+0.014, +0.024] |
| AB - B | -0.016 [-0.043, +0.010] | +0.015 [-0.011, +0.041] | -0.080 [-0.112, -0.048] | **-0.027** [-0.040, -0.014] |
| **Interaction** | +0.002 [-0.005, +0.009] | +0.024 [+0.010, +0.037] | +0.020 [+0.003, +0.038] | **+0.015** [+0.009, +0.022] |

| Preregistered mark | Result |
|---|---|
| 1. Interaction at least +0.01, interval above 0 | met |
| 2. AB beats control, A and B on average | **not met** (it beats only A) |
| 3. AB at least control - 0.02 in every condition | **not met** (-0.075 with uneven delay) |
| 4. Guards in every condition | **not met** (gate error higher in all three, by 2.0 mm with uneven delay; time, path and rejected motions within limits) |

This is the outcome I preregistered as most likely, after seeing scratch results.

**Counting only successes, the picture is kinder.** Without the time and path charge, AB succeeds more often than control: +7.8, +11.1 and +0.6 points, +6.5 on average. The late look costs 0.18 s per reach. If that time were free, the pair would be worth having, except with uneven delay.

## Why does a confirmed late look lose here?
The first and third points are my reading, not separate tests.
- **Its known limit.** The L02 review put break-even near 0.6 times L02's errors. Here errors average 0.875 times, but the control is stronger, with frames that are fresh instead of 0.4 s old.
- **Larger errors reverse it.** With errors at 1.5 times L02's, A gains +0.125 and AB +0.143 over control (exploratory, 12 blocks).
- **Uneven delay.** Lost and late frames leave too little time to correct before the last 3 cm.

## Attack on my favourite explanation
Favourite: *the clock helps late looks because the hand is moving then, so a wrong time misplaces the hand.* **It did not hold up.** All of these ran on the same worlds.

| Late look with | Gain over A | Reading |
|---|---|---|
| fused clock (AB) | +0.019 [+0.014, +0.024] | |
| fused time for the arm only | -0.007 [-0.012, -0.002] | Hurts. My favourite needed at least half the gain here. |
| fused time for the torso only | +0.006 [+0.000, +0.011] | About 30% of the gain |
| same corrections, random sign | -0.014 [-0.019, -0.009] | The direction matters, so this is not an artefact of adding doubt. |
| filter that estimates one steady delay | +0.010 [+0.005, +0.015] | Half the gain without the clock's pose search |
| true capture times | +0.031 [+0.026, +0.036] | Ceiling |

By the preregistered rule the favourite is "undecided", because neither half reached 50%. In plain terms, the arm-only prediction failed outright. The gain appears only when arm and torso get the same corrected time.

**A late look does not need the right time much more than an early one.** With true capture times the interaction is only +0.007 [0.000, +0.014], and about zero when the waist sways with a constant delay. The difference is in what the fused clock can recover. In that condition it got +0.028 of a possible +0.034 late, but only +0.005 of +0.035 early.

I could not settle why. A follow-up on scratch worlds (`why.log`) suggests that landmarks matter more than the hand. The average clock error barely falls, so that measure does not explain the gain.

## Counterexample
Swaying waist, scratch world `trace-19`: control, A and B all succeed and **only the pair fails**. The true delay was 58 ms, so the arrival clock was 22 ms off on every late frame. The fused clock was 12 to 32 ms off, and five of its six late frames were no better or were worse. The hand ended 10.4 mm away against a 10 mm limit; A ended at 9.4 mm. This happened in 4 of 100 worlds.

More common with uneven delay: both late arms fail where both early arms succeed, in 10 of 100 worlds. In `trace-11` the last late frame was used 0.36 s before contact. AB entered the last 3 cm 9.7 mm off line, went past the 10 mm limit there, and finished 3.0 mm from the target. The correction came too late to count.

## Sensitivity (exploratory, 12 fresh blocks per condition)

| World | A - control | B - control | AB - control | Interaction |
|---|---|---|---|---|
| As preregistered | -0.042 | +0.004 | -0.023 | +0.015 [+0.009, +0.022] |
| Errors fixed at 1.5 times L02's | +0.125 | +0.007 | +0.143 | +0.011 [-0.005, +0.026] |
| Delay varies by 40 ms between reaches, not 20 | -0.045 | +0.010 | -0.004 | +0.031 [+0.016, +0.046] |

More delay uncertainty makes the clock more useful to a late look. Body and drift errors decide whether to look late at all.

## What to do with this
- **Don't ship the pair as a default.** If late looks are used anyway because hidden errors are large, add the clock.
- **Better first step: put true capture times on the camera frames.** An early look with true times scored 0.744, the best of all ten policies I ran on these worlds.
- **Falsifier for the real simulator:** paired reaches with the four arms and logged true capture times. If the clock helps early looks as much as late ones, this interaction is a product of my world.

## What a reviewer should attack
1. **The size of the interaction is small** and its +0.01 mark was set after I saw scratch results. My blind prediction was +0.02 to +0.04, largest with a still waist. Both parts were wrong.
2. **The clock is adapted.** L03's cost, constants and bound are kept, but it reads pixels through the shared filter and sees 8 frames, not a full stream. That may be why B gains almost nothing alone.
3. **The score is a threshold.** Part of any interaction can come from where reaches sit relative to 10 mm. End error agrees in direction: the pair removes 0.11 mm more than the sum of its parts.
4. **Unequal effort.** B and AB search up to 13 stored poses per frame, against one lookup.
5. **Landmarks are used only by the clock.** A filter that also used them to calibrate the camera would be a stronger control.
6. Encoders are noise-free and errors are Gaussian, as in both labs.

## Runs
- Preregistration saved 11:36:04 UTC on 2026-12-23, nonce drawn 11:36:14, run started 11:36:27. World and arms are byte-identical to the file hashed before any arm was scored.
- Complete: 480 of 480 primary rows and 720 of 720 reference rows. One official run, with no retry, exclusion or extension.
- Serial, Python 3.13.18, 4 cores. Wall time: primary 487 s in two calls, references 742 s in three, sensitivity 288 s.
- Tests: 19 of 19 passed before the preregistration was saved. An interrupted and resumed run was byte-identical to an uninterrupted one. No kit or lab file was changed.
- **Deviations:** early scratch development used four processes, against the one-runner rule. Short trace scripts ran beside the official run. Results are deterministic, so this affects timings only. In late arms with uneven delay, about 1.5% of the frame budget never arrived.

```sh
python3 -I -B test_interaction.py KIT
python3 -I -B run.py KIT primary.json $(cat NONCE.txt) 40 control,A,B,AB          # repeat until 480 of 480
python3 -I -B analyse.py primary.json references.json
python3 -I -B trace.py KIT "swaying waist" 100
```
All commands are in `command-log.txt`. `KIT` is a copy of `kit/embody-orchard`.
