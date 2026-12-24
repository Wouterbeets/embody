# Q08: late look and sensor clock, with real contact

**Adopt neither for the kitchen champion now.** The late look missed its mark once the test world was right. The clock works, but the kitchen's
wire already tags each frame with the tick it was taken on, so there is nothing for it to fix. What did pay: use every frame, all the way,
and see your own hand.

## Touching, 60 fresh paired trials per set

A hit is a first contact within 15 mm of the aimed point with nothing knocked over. The balancing G1 uses the champion's own legs, arm servo and IK.

| Arm | Main | Camera 0.3 s late | Body errors x0.2 | Seconds to touch (main) |
|---|---|---|---|---|
| One early look | 38 | 30 | 43 | 1.71 |
| Late look, assumed fixed delay | 32 | 30 | 41 | 2.19 |
| Late look, estimated clock | 45 | 39 | 50 | 2.13 |
| Late look, true frame times | 41 | 42 | 49 | 2.12 |
| Late look without pictures, only the slower pace | 32 | 27 | 47 | 2.15 |
| Late look, eye can't see the hand | 29 | 25 | 47 | 2.15 |
| All frames, assumed fixed delay | 43 | 29 | 45 | 1.68 |
| All frames, estimated clock | 45 | 40 | 45 | 1.70 |
| All frames, true frame times | 45 | 46 | 44 | 1.71 |

Paired differences in hit rate, 95% bootstrap intervals, not corrected for the number of comparisons:

| Question | Main | Camera 0.3 s late | Body errors x0.2 |
|---|---|---|---|
| Late look (true times) - early | +0.05 [-0.08, +0.18] | +0.20 [+0.07, +0.33] | +0.10 [-0.02, +0.22] |
| All frames (true times) - early | +0.12 [+0.00, +0.23] | +0.27 [+0.13, +0.40] | +0.02 [-0.03, +0.08] |
| Estimated - fixed clock, late look | +0.22 [+0.08, +0.35] | +0.15 [+0.00, +0.30] | +0.15 [+0.03, +0.27] |
| Estimated - fixed clock, all frames | +0.03 [-0.05, +0.13] | +0.18 [+0.07, +0.30] | +0.00 [-0.05, +0.05] |

- **Late look: mark missed.** It needed +0.05 on main with the interval above 0. All frames did at least as well on main and with the slow camera, 0.4 s faster.
- **Clock: useful only without frame stamps.** It cut the timing error from 64-135 ms to 11-15 ms. One delay measured beforehand already gets most of it (40 hits on main).
- **Seeing the hand matters more than when to look.** Hand-blind, early and late score the same on main (28 and 29).
- Only 0 to 2 objects were upset per arm and set, and nobody fell, so knocking things over tells the arms apart nowhere.

## Predictions

| Prediction | Result |
|---|---|
| Late look beats early by 0.10 on main | Wrong: +0.05, not distinguishable from 0 |
| At 0.3 s delay, the late look with a fixed clock is no better than early | Right (0.00). But with known times the late look gained most there: delay is harmless, an unknown delay is not |
| Tiny errors: all arms within 0.05 | Wrong: they span 41 to 50 hits. Much of the late look's lead there comes from the slower pace (47 without pictures) |
| Estimated clock gains 0.03, less for the all-frames arm | Right on main and tiny errors; with the slow camera both gained about the same (+0.15, +0.18) |
| All frames at least as good as the late look at equal clocks | Right on main and slow camera, wrong with tiny errors (44 to 49) |

## The kitchen champion

`late-look.patch` makes the champion look again from 60% of the way until its hand goes down. On 60 fresh paired kitchens:

| | Task done | First stroke did it | Falls | Median aim error as the hand goes down |
|---|---|---|---|---|
| Champion | 51 | 40 | 0 | 15 mm |
| With the patch | 54 | 43 | 0 | 12 mm |

That is +0.05 [-0.05, +0.15] (6 kitchens won, 3 lost): no evidence of harm, and not enough for adoption. The champion sweeps with a whole hand and starts 8.5 cm behind the object,
so 3 mm of aim buys little. Its frames are stamped, and in this kitchen its joint readings are exact. Apply with `patch -p1 < late-look.patch` inside the body folder.

## What went wrong on the way

- **The world had a fault.** `plain_kitchen.py` had the camera 10 mm below where the body believes it. In a first full run this made the late look seem worth +0.20 on main
  ([first run](RESULTS-first-run.md)). It was found because the hand-blind arm did badly even with tiny errors. The tables above are a second run on new seeds with the camera right. The
  file has since been repaired upstream.
- The arms `early_no_hand` and `late_measured` were added after seeing the first run. They explain, they don't confirm.
- The champion's arm servo limits everything: even with tiny errors 10 to 19 of 60 touches miss, most often on a riser 14 cm up.

## Limits

The estimator knows the kinds of error it corrects, because the world was built with them. The eye sees the fingertip as a clean point, and depth noise is 8 mm. The champion's net has
no class for its own hand and reads depth far worse. The hand is told of contact 0.10 s after it happens, which the kitchen wire doesn't offer.

## Next

1. Teach the eye its own fingertip, or fit the joint offsets from earlier reaches. Without either, looking late gained nothing on main.
2. Replace the champion's frozen aim by the all-frames filter where touches must be precise (buttons, levers), and test it there with joint errors switched on.
3. Slow or stiffen the last 5 cm of the arm's reach.
4. For the patch, about 450 paired kitchens would settle a gain of 0.05.

Files: [plan and changes](PLAN.md), [all tables](RESULTS.md), `reach.py`, `kitchen.py`, `analyse.py`, lesson cards in `cards/`. Practice evidence only; no exam was drawn.
