# L04 design v0 (saved before any L04 code existed or ran)

**Independence breach.** Before reading the rule against it, I opened L02's preregistration, report and about half its source. I know its
headline (late looks win when drift and calibration error exist). No L02 code is reused. Reviewer: check for borrowed assumptions.

Question: when should a hand trust sight over its own position estimate (FK)?

## World (public G1 arm chain and head camera; kinematic; no contact forces, images or robot claim)
10 Hz, 30 ticks, one arm, waist fixed. True joints = encoders + fixed hidden offsets. True camera = nominal camera + hidden turn, shift and depth scale.
A frame, two ticks old, reports target and palm as noisy pixel + depth; the fingertip is never reported. Every regime has target dropouts and bursts in which
the "palm" is really the OTHER hand. Touch is a noisy bit (misses and false alarms).
- camera offset: large camera error. - hand occlusion: long windows without a palm, with displaced sightings at the edges and sometimes inside.
- moving target: smoothly turning target velocity, small camera error.
All draws are made per tick before the policy acts. The world never receives a method name.

## Budget
Same frames, 25 mm per tick limit, same total commanded travel (0.45 m); after that the hand cannot move. Same tuning effort: 9 settings per arm, base included,
on scratch seeds, one setting for all regimes.

## Arms (hand correction = seen palm minus FK palm, both at capture time)
base: FK hand, target re-anchored by a tuned running average of all sightings. A: FK hand, latest raw target only (control, no self-sight; not nominable).
B: full or partial correction from this frame only, FK when no palm. C: slowly learned correction carried through gaps, applied to the predicted fingertip.
D: steer in pixel+depth space with an online-updated Jacobian. E: base + target velocity lead. F: correction with rejection of implausible sightings.
G: Kalman fusion of FK prior and sight, no rejection. H: base until touch, then re-anchor hand to target there; release when touch is lost.
H alone uses touch, so a win for H is a win for touch, not for sight.

## Score and guards
Score = mean over episodes of max(0, 1 - final true fingertip error / 50 mm). Guards: p90 final error; share of episodes ending farther away than they started;
travel; budget exhausted. Diagnostics outside the campaign: no motion, inverted correction sign, mirrored image, no wrong-hand events, shuffled palm (no signal).

## Prediction
Self-sight wins only where the camera error is large or shared by hand and target; memory and rejection matter more than fusion weights. Expected F, C, G > B > base;
E wins only when the target moves. Geometry makes "relative beats absolute under camera offset" nearly certain, so the informative parts are its size, the harm from false
palms, and where the advantage crosses zero. Disproof: no self-sight arm beats base, or shuffled palms do as well.
A neutral learner (base) wins if joints and camera are accurate relative to pixel noise, or false palms are common.
