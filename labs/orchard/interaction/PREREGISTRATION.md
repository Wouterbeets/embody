# Preregistration: late look (L02 arm C) with fused clock (L03 arm G)

Saved with its hash before the official nonce was drawn. The first design, with a blind prediction, is `DESIGN-V0.md`.

## Question
Is the fused clock worth more to a late look than to an early one, and is the pair better than either alone?

## Four arms
| Arm | When the 6 extra frames are used | Capture time given to a frame |
|---|---|---|
| control | the newest 8 frames when the reach starts | arrival - 80 ms, the true mean delay |
| A | 2 at the start, 6 captured after phase 0.60 | as control |
| B | as control | fused: arm, landmarks and median clock, within 60 ms of arrival |
| AB | as A | as B |

- **Same for all:** world draws, filter, controller, path, frame budget (8), slow-down per frame used during the reach, encoder log.
- **Unequal:** B and AB search up to 13 stored poses per frame, against one lookup. A and AB pay for their late frames in time.
- **Control strength:** its frames are fresh (L02's were 0.4 s old). It distrusts a sighting in proportion to how fast that point moves times 30 ms, as the L03 review asked. 30 ms was the best of 5 values for the control. A stamp-based clock was tried for it and was not better.
- **Adapted, not copied:** the fused clock keeps L03's cost, constants and bound, but compares pixels through the shared filter and passes its own uncertainty to it. It sees 8 frames, not a full stream. The late look keeps phase 0.60, counted from capture.

## World
One reach to one target, public G1 arm, waist and head camera. The waist sways and is measured. Target drift, joint offsets and camera pose errors are hidden. Frames come every 50 ms and arrive about 80 ms late (20 ms sd between reaches). 10% show a foreign hand; one landmark may have moved.

New to both labs: a low diagonal approach, error sizes drawn per reach from 0.5 to 1.25 times L02's while the filter assumes 1.0, and three conditions:
1. **still waist**: 15% sway, constant delay
2. **swaying waist**: full sway, constant delay
3. **swaying waist, uneven delay**: also 35 ms jitter, 25% loss with bursts, drifting stamps

## What I had seen
- Difficulty was fixed from the control and perfect-knowledge scores before A, B or AB was run (hash of that file: `dev/before-arms.sha256`). The world and arms have not changed since.
- I then saw all four arms on two scratch sets of 10 blocks. Second set, mean score: control 0.742, A 0.690, B 0.740, AB 0.703; interaction +0.015. **So the predictions below are informed, and differ from the blind ones.**
- Reference policies were only checked to run; their scores were not looked at.

## Measures
- **Primary:** L02's score: aligned within 10 mm from 3 cm before contact to the end, times time and path charges, else 0. In [0, 1].
- **Guards:** approach time, path ratio, rejected motions, 90th percentile gate error.
- **Secondary:** successful reaches without charges, end error.
- **Effects:** A, B and AB minus control, AB - A, AB - B, and the interaction AB - A - B + control, per condition and as an equal-weight mean. 20,000 bootstrap draws over blocks within conditions: 95% for the mean, 98.3% per condition.

## Pass mark: "they work together, adopt the pair"
All four:
1. Mean interaction at least +0.01, interval above 0.
2. Mean AB - control, AB - A and AB - B all have intervals above 0.
3. AB at least control - 0.02 in every condition.
4. In every condition, against control: time at most +0.25 s, path ratio at most +0.03, rejected at most +2% of reaches, gate error no higher.

The +0.01 mark was set after seeing scratch results. It is L07's mark, and is below my blind prediction of +0.02 to +0.04.

## Prediction
Mark 1 is met, at about +0.015. **Marks 2 and 3 fail**: A loses to this control overall, most with uneven delay, and B does nothing alone. The clock then makes a late look less bad, not good.

## What each outcome means
| Outcome | Meaning |
|---|---|
| All marks met | The pair is worth trying in the real simulator |
| 1 met, 2 or 3 failed | The clock helps late looks, but the pair must not be adopted as it stands |
| Interaction interval includes 0 | No evidence that they need each other |
| Interaction below 0 | They fix the same failures or interfere |

**Disproof of synergy:** mean interaction at or below 0, or the random-sign placebo recovers at least half of AB - A.

## Attack on my favourite explanation
Favourite: *the clock helps late looks because the hand is moving then, so a wrong time misplaces the hand.* On the same worlds, also run:
- `late arm time only` and `late pose time only`: the fused time is used only for the arm, or only for the torso.
- The favourite stands if arm time recovers at least half of AB - A and pose time less than half. It is **rejected** if it is the other way round. Otherwise it is undecided.
- `late placebo`: same correction sizes, random sign.
- `late perfect`, `early perfect`: true capture times, the room there was.
- `late joint filter`: no clock search; the filter estimates a steady delay itself. If it matches AB, the fused clock is not needed.

## Plan
- 40 blocks x 48 reaches x 3 conditions = 5,760 worlds, each met by all four arms. One run, no extension. Scratch block sd suggests a standard error near 0.004 for the mean interaction.
- The nonce is drawn at random after this file is saved. One serial runner, resumable, under 5 minutes per command. References use the same worlds.
- Then, exploratory: 12 fresh blocks each with error sizes fixed at 1.5 times L02's and with 40 ms delay sd, and a traced counterexample.
- Not part of the campaign's 384 comparisons.
