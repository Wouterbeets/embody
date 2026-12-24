# Orchard return

**Seven of 16 ideas were confirmed on fresh seeds, one failed its confirmation, and seven were valid negatives. L01 was only the supplied calibration.** Two confirmed ideas are worth trying in the real 500 Hz G1 simulation. A third slot is left empty on purpose. The two did not earn adoption as a pair.

Everything here is synthetic: public G1 geometry or toy worlds, with no contact dynamics, images or robot. "Confirmed" means that the gain came back on new seeds of the same world. It does not mean that the world is right.

## Outcome of each family

| Lab | Question | Outcome | Confirmed gain in the lab's own score |
|---|---|---|---|
| [L01](calibration/CALIBRATION.md) | Can torso pose rescue an unframed reach? | Calibration only. Never reviewed or frozen. | none |
| [L02](out/L02/REPORT.md) | When is the last useful look? | **Confirmed**: late look (C) | +0.151 |
| [L03](out/L03/REPORT.md) | Which observation clock helps a moving hand? | **Confirmed**: bounded fused clock (G) | +0.071, about +0.03 against a stronger baseline |
| [L04](out/L04/REPORT.md) | When should a hand trust sight? | **Not confirmed**: outlier gate (F) broke a guard | gain repeated (+0.077), but rejected |
| [L05](out/L05/REPORT.md) | Can touch teach distance? | Negative, no freeze | none |
| [L06](out/L06/REPORT.md) | Changed body or changed world? | Negative, no freeze | none |
| [L07](out/L07/REPORT.md) | Should a saved stumble teach the route? | **Confirmed**: soft spatial risk (C) | +0.019 |
| [L08](out/L08/REPORT.md) | Change a false precondition? | **Confirmed**, narrowly on two harm limits (H) | +0.058 |
| [L09](out/L09/REPORT.md) | Failed catch or interrupted reach? | Negative, no freeze | none |
| [L10](out/L10/REPORT.md) | New failure, old expertise? | Negative, no freeze | none |
| [L11](out/L11/REPORT.md) | When is a visiting mind worth paying for? | Negative, no freeze | none |
| [L12](out/L12/REPORT.md) | Small predictor or rule? | **Confirmed**: outcome predictor (E) | +0.054, none under a spurious background |
| [L13](out/L13/REPORT.md) | Cheapest useful practice? | Negative, no freeze | none |
| [L14](out/L14/REPORT.md) | Does birth order matter? | Negative, no freeze | none |
| [L15](out/L15/REPORT.md) | What crosses between lineages? | **Confirmed**, narrow claim: claim plus check (E) | +0.238 |
| [L16](out/L16/REPORT.md) | When does combining hurt? | **Confirmed**, narrow claim: learned selector (D) | +0.037 |

Each lab has its own world and score, so **the gains can't be compared between labs**.

**Counts.** Discovery: 16 labs x 288 pairs = 4,608 of 4,608 pairs, no exclusions. In each lab the eight arms share 36 environments, so these are not 4,608 independent findings. Confirmation: 8 labs x 36 pairs = 288 of 288 pairs, one run per lab, no repeats. No lab used its one allowed repair.

## Raw failures and effects by regime

Failures come first, in each lab's own unit, for the baseline and then the arm. The arm is the one that was frozen, or the top scorer where nothing was. Effects are paired score differences against the baseline; brackets are 95% bootstrap intervals over 12 seed blocks per regime, not corrected for eight arms. W/L/T counts blocks won, lost and tied.

| Lab, arm | Regime | Discovery failures, base to arm | Discovery effect | Confirmation failures, base to arm | Confirmation effect |
|---|---|---|---|---|---|
| **L01 C** targets not framed | high | 40 to 15 of 48 | +0.521 [+0.375, +0.667] | not run |  |
|  | low | 6 to 0 of 48 | +0.125 [+0.042, +0.229] |  |  |
|  | middle | 3 to 0 of 48 | +0.062 [+0.000, +0.125] |  |  |
|  | mean | W/L/T 19/0/17 | **+0.236** [+0.174, +0.299] |  |  |
| **L02 C** reaches failed | high target | 234 to 79 of 576 | +0.166 [+0.127, +0.203] | 222 to 84 of 576 | +0.138 [+0.109, +0.176] |
|  | side entry | 201 to 66 of 576 | +0.129 [+0.092, +0.168] | 204 to 77 of 576 | +0.118 [+0.083, +0.152] |
|  | straight | 256 to 100 of 576 | +0.171 [+0.138, +0.203] | 250 to 76 of 576 | +0.197 [+0.159, +0.232] |
|  | mean | W/L/T 36/0/0 | **+0.155** [+0.134, +0.177] | W/L/T 36/0/0 | **+0.151** [+0.131, +0.172] |
| **L03 G** targets not grasped within 15 mm | drifting clock | 327 to 250 of 1152 | +0.067 [+0.038, +0.098] | 309 to 218 of 1152 | +0.079 [+0.055, +0.110] |
|  | fixed delay | 329 to 228 of 1152 | +0.088 [+0.066, +0.109] | 310 to 226 of 1152 | +0.073 [+0.048, +0.095] |
|  | jitter and dropouts | 382 to 324 of 1152 | +0.050 [+0.027, +0.074] | 375 to 306 of 1152 | +0.060 [+0.036, +0.083] |
|  | mean | W/L/T 33/2/1 | **+0.068** [+0.054, +0.083] | W/L/T 34/2/0 | **+0.071** [+0.056, +0.085] |
| **L04 F** episodes ending over 5 cm away | camera offset | 23 to 15 of 288 | +0.202 [+0.176, +0.227] | 25 to 18 of 288 | +0.188 [+0.168, +0.208] |
|  | hand occlusion | 19 to 19 of 288 | +0.005 [-0.012, +0.020] | 10 to 11 of 288 | +0.007 [-0.015, +0.026] |
|  | moving target | 7 to 10 of 288 | +0.028 [+0.010, +0.047] | 12 to 10 of 288 | +0.036 [+0.019, +0.053] |
|  | mean | W/L/T 29/7/0 | **+0.078** [+0.066, +0.090] | W/L/T 29/7/0 | **+0.077** [+0.066, +0.088] |
| **L05 G** blind aims missed | compliant target | 1208 to 914 of 3072 | +0.096 [+0.077, +0.115] | not run |  |
|  | rigid handle | 951 to 644 of 3072 | +0.100 [+0.090, +0.110] |  |  |
|  | wrong link hits first | 1490 to 1388 of 3072 | +0.033 [+0.023, +0.044] |  |  |
|  | mean | W/L/T 36/0/0 | **+0.076** [+0.068, +0.084] |  |  |
| **L06 G** reaches missed or refused | actuator drift | 345 to 253 of 1152 | +0.080 [+0.046, +0.114] | not run |  |
|  | both with noise | 531 to 491 of 1152 | +0.035 [-0.011, +0.089] |  |  |
|  | sensor drift | 341 to 268 of 1152 | +0.063 [+0.040, +0.088] |  |  |
|  | mean | W/L/T 28/6/2 | **+0.059** [+0.038, +0.082] |  |  |
| **L07 C** walks ended by a contact, for so many trips | blocker later removed | 1178 to 1073 of 4320 | +0.010 [+0.005, +0.016] | 1237 to 1109 of 4320 | +0.013 [+0.008, +0.018] |
|  | harmless brush | 94 to 70 of 4320 | +0.028 [+0.023, +0.034] | 113 to 86 of 4320 | +0.026 [+0.021, +0.031] |
|  | persistent blocker | 2472 to 2170 of 4320 | +0.024 [+0.019, +0.030] | 2468 to 2271 of 4320 | +0.018 [+0.014, +0.023] |
|  | mean | W/L/T 34/2/0 | **+0.021** [+0.018, +0.024] | W/L/T 35/1/0 | **+0.019** [+0.016, +0.022] |
| **L08 H** episodes with a goal missed | immovable | 181 to 158 of 720 | +0.019 [+0.007, +0.032] | 169 to 129 of 720 | +0.032 [+0.018, +0.043] |
|  | movable | 166 to 60 of 720 | +0.097 [+0.083, +0.112] | 159 to 43 of 720 | +0.104 [+0.087, +0.122] |
|  | must remain open | 172 to 132 of 720 | +0.031 [+0.020, +0.040] | 177 to 130 of 720 | +0.038 [+0.028, +0.048] |
|  | mean | W/L/T 34/2/0 | **+0.049** [+0.042, +0.056] | W/L/T 35/1/0 | **+0.058** [+0.050, +0.066] |
| **L09 F** attempts credited wrongly | late or missing receipt | 702 to 307 of 1920 | +0.244 [+0.217, +0.267] | not run |  |
|  | physical defeat | 704 to 50 of 1920 | +0.397 [+0.369, +0.426] |  |  |
|  | unrelated preemption | 271 to 114 of 1920 | +0.093 [+0.070, +0.116] |  |  |
|  | mean | W/L/T 36/0/0 | **+0.245** [+0.230, +0.259] |  |  |
| **L10 G** opportunities missed or withheld | abrupt reversal | 88780 to 90219 of 172800 | +0.0032 [+0.0027, +0.0037] | not run |  |
|  | alternating contexts | 99774 to 97800 of 172800 | +0.0106 [+0.0093, +0.0118] |  |  |
|  | clean noisy skill | 36048 to 34907 of 172800 | +0.0029 [+0.0023, +0.0035] |  |  |
|  | mean | W/L/T 36/0/0 | **+0.0056** [+0.0051, +0.0061] |  |  |
| **L11 H** jobs not done | rare fixable fault | 177500 to 178345 of 720000 | +0.0004 [-0.0006, +0.0013] | not run |  |
|  | two faults during one visit | 212442 to 212801 of 720000 | +0.0023 [+0.0014, +0.0031] |  |  |
|  | unfixable obstruction | 208801 to 208953 of 720000 | +0.0064 [+0.0059, +0.0070] |  |  |
|  | mean | W/L/T 29/7/0 | **+0.0030** [+0.0025, +0.0035] |  |  |
| **L12 E** episodes ending in a fall | held-out load | 690 to 207 of 2400 | +0.077 [+0.030, +0.125] | 934 to 253 of 2400 | +0.124 [+0.068, +0.177] |
|  | seen perturbations | 260 to 118 of 2400 | +0.044 [+0.032, +0.057] | 260 to 98 of 2400 | +0.046 [+0.029, +0.065] |
|  | spurious background | 341 to 270 of 2400 | +0.056 [+0.034, +0.078] | 413 to 251 of 2400 | -0.007 [-0.039, +0.026] |
|  | mean | W/L/T 32/4/0 | **+0.059** [+0.041, +0.077] | W/L/T 28/8/0 | **+0.054** [+0.032, +0.076] |
| **L13 G** practice trials ending in a fall | costly recovery | 68251 of 87478 to 66295 of 77760 | -0.016 [-0.022, -0.010] | not run |  |
|  | easy reset | 85636 to 94166 of 115200 | +0.039 [+0.030, +0.048] |  |  |
|  | unseen combinations | 83576 to 93086 of 115200 | +0.016 [+0.010, +0.022] |  |  |
|  | mean | W/L/T 24/12/0 | **+0.013** [+0.009, +0.017] |  |  |
| **L14 A** transfer cases failed | late sensor addition | 4089 to 3902 of 5760 | +0.032 [-0.015, +0.075] | not run |  |
|  | new goal after practice | 2477 to 2328 of 5760 | +0.026 [-0.012, +0.064] |  |  |
|  | stable world | 3670 to 3625 of 5760 | +0.008 [-0.071, +0.084] |  |  |
|  | mean | W/L/T 22/14/0 | **+0.022** [-0.011, +0.054] |  |  |
| **L15 E** new-skill cases failed | contradictory lessons | 1300 to 969 of 2880 | +0.115 [+0.054, +0.179] | 1294 to 969 of 2880 | +0.113 [+0.076, +0.148] |
|  | different calibrations | 1352 to 468 of 2880 | +0.307 [+0.272, +0.340] | 1224 to 376 of 2880 | +0.294 [+0.260, +0.330] |
|  | matching bodies | 1412 to 405 of 2880 | +0.350 [+0.318, +0.385] | 1281 to 399 of 2880 | +0.306 [+0.259, +0.354] |
|  | mean | W/L/T 34/2/0 | **+0.257** [+0.231, +0.284] | W/L/T 35/1/0 | **+0.238** [+0.215, +0.261] |
| **L16 D** test episodes with the load dropped | compatible | 3876 to 3687 of 14400 | +0.049 [+0.039, +0.059] | 4198 to 3942 of 14400 | +0.041 [+0.030, +0.053] |
|  | hidden dependency | 4302 to 3939 of 14400 | +0.030 [+0.022, +0.039] | 3941 to 3627 of 14400 | +0.030 [+0.025, +0.035] |
|  | shifting environment | 3712 to 3685 of 14400 | +0.033 [+0.026, +0.041] | 3611 to 3501 of 14400 | +0.038 [+0.028, +0.049] |
|  | mean | W/L/T 36/0/0 | **+0.038** [+0.033, +0.043] | W/L/T 36/0/0 | **+0.037** [+0.031, +0.042] |


Where raw failures and scores tell different stories:
- **L04** scores distance from the target, so its large gain with a displaced camera hardly shows in the count. The guard it broke is not in this table: under occlusion, moves away from the target rose from 569 of 4,571 to 757 of 5,010, or 2.7 points against a limit of 2.
- **L08** counts missed goals only. In confirmation, H also caused 33 forbidden effects in 720 "must remain open" episodes (limit 36) and made 247 futile attempts in 720 "immovable" episodes (limit 252). The baseline caused none, because it never clears anything.
- **L10** charges less for withholding than for missing, so G can score higher with more opportunities lost.
- **L11**: H gets slightly *fewer* jobs done in all three regimes. It scores higher because it pays for fewer visits.
- **L13** has no raw count of test failures, only expected success. The counts are falls during practice, which G increases.
- **L07** can have more than one ended walk per trip.

## What each lab supports, and where it breaks

**L01, torso pose (calibration).** The coupled torso move framed 33 of 48 high targets, against 8 for a fixed torso. With a fixed torso the camera could have framed at most 8, so the baseline could not compete. *Breaks:* 17 of 36 blocks tied, and at low height every arm reached the maximum. No independent review.

**L02, last useful look.** Six frames taken from 60% of the reach clock beat six frames taken before the reach. *Reviewer's limit:* break-even is near 0.6 times the assumed drift and body errors, and at half those errors the late look loses 0.051. About a fifth of the gain came from a baseline whose estimate was 0.4 s old. *Counterexample:* with 0.30 s latency, a late look is worse than none.

**L03, sensor time.** Working out a frame's capture time from the palm, landmarks and median delay beat assuming a fixed delay. *Reviewer's limit:* the lead is **+0.028** over a baseline that trusts the seen palm less when the hand moves fast. With a still waist the clock adds nothing over that kind of rival. *Counterexample:* a target kept moving after its last frame. The correct clock missed by 28.6 mm, and a wrong clock hit by luck.

**L04, hand servo (not confirmed).** Trusting the seen gap between hand and target helps when the camera is displaced. *Reviewer's limit:* the lead shrinks to +0.002 once the baseline learns its camera over 24 reaches. The reviewer estimated the true guard rise at 1.5 points, so the miss may be bad luck. The rule was set in advance and the result stands. *Counterexample:* the palm was seen 6 mm too near; F believed it was 5 mm from the target and was 37 mm away.

**L05, touch and depth (negative).** G, which learns from pushes that felt nothing, broke its clean-session guard on soft targets (-0.036, limit -0.02). *Reviewer's limit:* a baseline allowed to push 7 cm instead of 3 cm cuts G's lead to +0.004. *Counterexample:* G reads a soft, unnoticed touch as empty space and goes deeper.

**L06, changed body (negative).** G lost 0.92 correct body-or-table calls of 12 under noise (limit 0.5), and beat "drop the first 6 observations" by only +0.006 (needed +0.02). *Reviewer's limit:* the recognition loss was partly bad luck, but dropping the first 3 is a still better rival. *Counterexample:* two different worlds give identical observations, and G splits the blame between them.

**L07, saved stumble.** Remembering where the robot nearly fell helps it choose between routes of similar length. *Reviewer's limit:* the gain falls to between +0.007 and +0.009, below the lab's own mark, when each trip has one shortest route. *Counterexample:* a brush recorded one cell off steers the robot into the real object.

**L08, change the world.** When no route exists, checking an obstacle and then clearing it beats routing alone. *Reviewer's limit:* clearing only as a last resort does as well as the planner (+0.003 better). With a flat prior over object types, forbidden effects rise to 0.055 per episode, over the 0.05 limit. *Counterexample:* one misread look, and the robot clears a panel that had to stay open.

**L09, failure credit (negative).** F, which weighs competing causes, blames the skill for 84 of 445 non-events, against 54 for the baseline: +7.0 points, limit 3. *Reviewer's limit:* with late receipts, F also books 26% of real catches as failures. *Counterexample:* a push that brushes the hand looks exactly like a failed catch on the wire.

**L10, trust under reversal (negative).** The best memory gained +0.0056 against a mark of +0.010. *Reviewer's limit:* the gain nearly vanishes (+0.0007) when the cue is unreliable. A filter that is told how the world works gained +0.020, so there was something to win. *Counterexample:* two unlucky misses made G withhold a working skill for most of 13 opportunities.

**L11, when to wake (negative).** H missed one guard narrowly: jobs lost to fixable faults were 1.109 times the baseline's, limit 1.10. *Reviewer's limit:* that miss was bad luck. The stronger objection is that the gain becomes a loss when H assumes faults are 4 times too common. *Counterexample:* one failed repair looks like an obstruction, and H gives up on a fixable station for good.

**L12, small predictors.** With 1,200 training episodes, predicting the outcome of each action beat a searched rule, mostly under heavier loads. *Reviewer's limit:* a rule searched 22 times longer matches it, the gain falls to a third or less in other plants, and the shared forecast adds nothing. E also stumbles more. *Counterexample:* E waited, then stepped with the wrong foot and fell, where the rule stayed up.

**L13, practice (negative).** Retrying the last failure gained +0.013 against a mark of +0.02 and lost 0.016 when falls were costly. *Reviewer's limit:* this holds only when every trial rehearses the whole chain. With isolated skills and cheap falls, retrying failures and hardest-first beat uniform practice by 0.06 to 0.08 (exploratory). *Counterexample:* G tried one two-step skill 10 times and nine attempts failed at the second step.

**L14, birth order (negative).** No order beat interleaving by the mark, and order changed the final architecture less than exploration luck did. *Reviewer's limit:* discovery alone had about a 47% chance of detecting its own mark. On 180 fresh blocks the leading arm was at +0.004 [-0.008, +0.015], which rules out +0.03. *Counterexample:* in one life, backward chaining cut reach from 100% to 5%; in another it rescued the learner.

**L15, learning from peers.** A receiver that tests a donor's claims beats practising alone for the same number of its own trials. *Reviewer's limit:* "task facts cross, body facts don't" is **not a finding**, because the world builds it in. When contacts partly belong to the body and rules shift, the gain falls to +0.12. With every lesson false, E loses about 0.09. *Counterexample:* E accepted a half-true lesson and scored 0 of 6 where solo practice scored 6 of 6.

**L16, combining lineages.** A selector that may also use the merged controller beats picking the better parent. *Reviewer's limit:* simply testing the merge comes within 0.006 of it. Gripping 40% harder scored higher in all three regimes, although it would fail a guard in one. The reviewer advised against shortlisting it. *Counterexample:* two harmless-looking patches cut the fast score from 0.412 to 0.122.

## Do two confirmed ideas work together?

The one preregistered [interaction test](interaction/REPORT.md) paired L02's late look (A) with L03's fused clock (B) in a new shared world: 5,760 reaches, each met by all four arms. It is separate from the campaign's 384 comparisons.

| | Failed reaches of 1,920: still waist | Swaying waist | Swaying, uneven delay | Mean score |
|---|---|---|---|---|
| Control: early look, fixed delay | 441 | 563 | 556 | 0.721 |
| A: late look | 298 | 412 | 600 | 0.678 |
| B: fused clock | 438 | 554 | 547 | 0.724 |
| A and B | 291 | 350 | 545 | 0.697 |

- **Interaction (AB - A - B + control): +0.015 [+0.009, +0.022]. The pair is not adopted**, because it scores 0.023 [0.010, 0.037] below the control. The pair fails fewer reaches but pays for 0.18 s of extra time on each.
- **[Independent review](reviews/INTERACTION-REVIEW.md): valid.** All 480 rows reproduced exactly. On fresh worlds the interaction was +0.013 [+0.002, +0.024] and the pair again lost (-0.035).
- **The +0.01 mark was set after scratch results.** The blind prediction was +0.02 to +0.04, and against that the result is a miss.
- **An early look with true capture times scored best (0.744), but only at these error sizes.** At 1.25 times L02's errors, a late look with no clock at all beats it by 0.023 [0.003, 0.042].

## Shortlist for the real 500 Hz G1 simulation

Two candidates and one empty slot. The detectors and thresholds below are proposals drawn from the lab results. No lab tested them as a unit.

### 1. Give every camera frame a capture time, and trust it by how fast things move

- **Why:** L03 confirmed it (+0.071). It is also the cheapest change to undo.
- **Interface:** `capture_time(frame, encoder_log, landmarks) -> (t, sd)`, called once for each arriving frame. Use the simulator's true stamp when there is one. Otherwise find the time, within 60 ms of arrival minus the mean delay, at which joints, palm, landmarks and median stamp agree best. Look up the arm **and** torso pose at that same `t` in a 0.25 s ring buffer (125 samples at 500 Hz). Trust a seen point less by its speed times `sd`.
- **Applicability:** the waist or hand moves while frames are taken, and the delay is uncertain by more than about 10 ms. With a still waist, expect nothing.
- **Failure detector:** the best time lies on the edge of the 60 ms window, `sd` is above 30 ms, or neither the palm nor two landmarks are visible.
- **Fallback:** arrival minus the mean delay, keeping the speed-based trust.
- **Expected effect:** 0 to +0.03 in success against a well-built baseline. L03's review found +0.028 against its strongest baseline. In the interaction world the clock added only +0.004 [-0.001, +0.008] to an early look. True stamps added +0.024 there.
- **Paired falsifier:** the same seeds with four clocks: fixed delay with speed-based trust, fused, true stamp, and fused with random-sign corrections. Run with the waist swaying and held still. Drop the fused clock if its gain with a swaying waist is below +0.01 or its interval includes 0, or if random signs recover half the gain. If the true stamp adds nothing either, timing is not the problem.

### 2. Look late, but only for reaches that an early look often misses

- **Why:** L02 confirmed the largest effect on reaching (+0.151), and its limits are now measured in a second world, where it lost.
- **Interface:** `look_schedule(early_failure_rate, delay_stats) -> early | late`, set per task during commissioning, not during a reach. Late means 2 frames before the reach and 6 captured after 60% of the reach clock. Progress slows to 40% while a frame is processed, and corrections are limited to 0.10 m/s.
- **Applicability:** an early look with fresh frames and the best available clock fails more than about one reach in three, and the delay is steady. In the interaction world, with a steady delay, the late look scored 0.01 to 0.02 lower where the early look failed 23 to 29% of the time (intervals include 0). It gained +0.06 to +0.11 where the early look failed 39 to 48%.
- **Failure detector:** the last useful frame would arrive too late to correct before the final 3 cm, or frames are lost or unevenly delayed.
- **Fallback:** the early look. If only the latency is uncertain, start the late frames at 45% of the reach clock.
- **Expected effect:** it depends on the size of the hidden errors. L02's own world gave +0.15. In the interaction world, averaged over its three conditions, the late look gave about zero at L02's error sizes (-0.018 [-0.041, +0.005]), +0.04 at 1.25 times, +0.13 at 1.5 times, and a loss of 0.04 to 0.05 at smaller errors.
- **Paired falsifier:** early, late, and late with blank frames on the same seeds, grouped by the early look's failure rate measured on *other* seeds. Drop it if the group above one in three gains less than +0.05, or if the late look increases the 90th percentile error 3 cm before contact.

### 3. Empty

| Not shortlisted | Reason |
|---|---|
| L07 soft spatial risk | +0.007 to +0.009 without equal-length routes, below its own mark |
| L08 effect planner | A last-resort rule does as well, and the harm limits were met by 3 and 5 events |
| L12 outcome predictor | A longer-searched rule matches it, and it may not transfer to other plants |
| L15 claim plus check | A way to share lessons, not a controller change. Loses when lessons are false |
| L16 learned selector | Advised against by its reviewer. Testing the merge does nearly as well |
| L04 outlier gate | Failed confirmation, and a learned camera calibration replaces it |

**Leads that need a new preregistered study first:**
- Replace lifetime success counts, which the public `Loop` uses, with recent ones. Lifetime counts scored 0.025 below a tuned recency rule (L10), and 0.026 below on the reviewer's fresh seeds.
- Re-read the whole push after contact, with a 7 cm reach (L05).
- Hold wide, slow poses and drop the first observations (L06).
- Make visitors report honestly whether a repair worked (L11).

## A destructive test for our own favourite explanation

**Favourite:** *the hand misses because it acts on an old or mistimed picture, so when the robot looks matters more than how well it knows its body.*

**The rival that could kill it:** both shortlisted ideas may only be covering for a robot that never calibrates. In L02 the late look gained nothing once joint and camera errors were removed. In L04 a camera learned over 24 reaches erased the benefit of sight.

**Test:** keep one body and camera error for 24 or more reaches. On the same seeds, cross:
1. early look or late look
2. fixed-delay clock or true capture times
3. no memory, or joint offsets and camera pose learned from earlier reaches only

**Kill rule, fixed now:** if the calibrated early look with the fixed-delay clock comes within 0.01 of the uncalibrated late look with true times, or if calibration removes at least half of the gain from either idea, the favourite is wrong. Work on calibration and withdraw both candidates. This has not been run.

## Process deviations

- **L04 was restarted.** The first investigator had read L02's preregistration, report and about half its source, against the independence rule. It was stopped, and its only delivered file, a design saved before any code ran, is kept in [`notes/L04-withdrawn-design.md`](notes/L04-withdrawn-design.md). A second investigator started from nothing. The withdrawn design was briefly in the shared folder; the second investigator reports not opening it.
- **Jobs ran in parallel, against the one-runner rule.** L02, L05, L11 and L15 ran shards beside each other or beside the main run. L03, L06, L14, L16 and the interaction test ran side scripts during official runs. Most labs and reviewers, including the interaction review, used up to four processes for scratch work or checks. Results are deterministic, and reruns matched byte for byte, so only timings are affected.
- **Scratch results were seen before the final preregistration** in L02 to L13, L15, L16 and the interaction test. Their final predictions are therefore not blind. First designs are kept for all of them except L07, which delivered none. L14 saw only baseline and oracle scores.
- **The interaction test's +0.01 mark** was set after scratch results.
- **The order of preregistration and results** rests on the labs' own logs and file times, which can't prove it.
- **L05's controls** were preregistered but run after discovery, on the discovery worlds.
- **L08's intervals for harm rates** were added after its confirmation. They play no part in the verdict.
- **Review helper [`reviews/scripts/common.py`](reviews/scripts/common.py)** was overwritten during the campaign and restored. All six scripts that import it were rerun from this folder, one mode each, and their output matched the saved logs exactly.
- **L01** was calibrated but never independently reviewed, frozen or confirmed. All 15 other discoveries were rerun byte for byte by reviewers.

## Reproduce

Python 3.10 or later, standard library only, except for two L10 review scripts that need numpy. The receipts were made with Python 3.13.18 on Linux. Run from this folder.

```sh
sha256sum -c PREREG-SHA256SUMS.txt
python3 -I -B board.py status                         # checks every receipt against its source and freeze
python3 -I -B summarise.py --table                    # rebuilds the regime table above
python3 -I -B summarise.py                            # all eight arms of every lab
python3 -I -B test_runner.py
for i in $(seq -w 2 16); do python3 -I -B tests/test_L$i.py; done

# Rerun one discovery, then one confirmation, and compare
python3 -I -B campaign.py run L02 /tmp/L02-discovery.json && cmp /tmp/L02-discovery.json out/L02/discovery.json
python3 -I -B campaign.py run L02 /tmp/L02-confirmation.json --discovery out/L02/discovery.json --nonce $(python3 -c "import json; print(json.load(open('out/L02/freeze.json'))['nonce'])") && cmp /tmp/L02-confirmation.json out/L02/confirmation.json

# Interaction test and its review
python3 -I -B interaction/test_interaction.py .
python3 -I -B interaction/analyse.py interaction/primary.json interaction/references.json
python3 -I -B reviews/scripts/interaction_review_analyse.py interaction reviews/logs/interaction_review_receipts.json
```

| Folder | Holds |
|---|---|
| [`notes/`](notes), [`studies/`](studies), [`tests/`](tests) | Preregistration and first design, runnable study and tests for each lab |
| [`out/`](out) | For each lab: report, all 288 discovery pairs, and the freeze, confirmation, verdict and judge output where they exist |
| [`judges/`](judges) | The pass-mark scripts |
| [`reviews/`](reviews) | 16 reviews, with their scripts and logs |
| [`interaction/`](interaction) | Interaction test: design, preregistration, code and receipts |
| [`calibration/`](calibration) | Calibration record |

Review scripts take the path of this folder as their first argument or in the `KIT` variable. The L13, L15 and L16 ones import each other, so run them without `-I`, for example `KIT=$PWD python3 -B reviews/scripts/l15_followup.py`.

The last command says "not given" for section 1 unless you add your own rerun of `primary.json`. The saved log shows that section filled in.

Some lab reports cite exploratory `analysis/` scripts. Most are not published here; see [README.md](README.md).
