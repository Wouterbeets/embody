# L04 design, written before any score was seen

Question: when should a hand trust sight over its own position estimate (forward kinematics, FK)?

## World (knows nothing about strategy names)
Public G1 arm chain and head camera, pelvis fixed, 20 Hz ticks, 60 ticks (3 s), a frame every 2 ticks delivered 2 ticks late.
Index fingertip must end on a target. Truth differs from what the robot believes in ways nobody tells it:
- encoder bias per joint (sd 0.012 rad), index-tip bend (sd 3 mm). Both hit FK; the bend is invisible to palm sight.
- camera mount error (rotation sd 0.5 deg/axis, 2 deg in "camera offset"; translation 2 mm, 4 mm there), 1% depth scale error.
- sight marks the palm up to 2 px beside its middle for a whole episode (the public BodyView.OWN), noise 1.2 px, depth noise 8 mm, depth bias 5 mm.
  Target: bias 1 px, noise 1 px, depth 8/4 mm, 3% gross outliers of about 30 px. The target disappears when the own hand covers it.
- wrong-hand identity: bursts in which left/right labels are swapped, in every regime. Confidence score is noisy and never a perfect flag.
- occlusion intervals: the palm is missed, or found displaced toward its visible part and too near. About half of frames in "hand occlusion", rare elsewhere.
- "moving target": 3 to 8 cm/s, with one change of direction at a random time. Static elsewhere.
All events are drawn before the first policy call and indexed by tick, so no action re-rolls luck.

## Shared body and budget
Every policy returns one estimated tip-to-target vector. The world applies the same gain, speed limit, dead band, damped IK on nominal FK and
a fixed commanded tip-path budget (0.45 m). Everyone receives the same frames, encoders and touch bit. Nobody receives truth, regime, events or budget.

## Policies
- base: target from sight in the torso frame through the nominal camera, exponentially smoothed at each frame (re-anchoring); tip from FK.
- A absolute image target: FK tip projected into the picture, driven to the smoothed target pixel, median depth. No sight of the hand.
- B relative palm gap: smoothed (seen palm - FK palm at frame time) corrects the palm; the palm-to-tip vector is a constant.
- C predicted fingertip gap: as B, with the palm-to-tip vector from current joint angles.
- D pixel Jacobian: gap kept in pixels+depth, mapped to motion with a matrix learned online (Broyden) from the hand's seen motion.
- E velocity lead: base plus target velocity, extrapolated over the frame age.
- F outlier gate: C, rejecting palm and target sightings that jump too far from the running estimate.
- G uncertainty fusion: Kalman gain for hand correction (zero-mean prior = trust FK) and target, variance from confidence score. No gate.
- H touch-lock then release: C, but debounced touch freezes the correction there; loss of touch releases it.

## Score and guards
Per episode 1 - min(1, final true tip error / 5 cm), mean over the block. Guards: inverted motion, lost episodes (>5 cm), no-motion episodes,
final error in episodes with a wrong-hand burst, travel.

## Prediction
Hand sight wins under camera offset because one shared camera error cancels in the hand-target difference. It should LOSE or tie without a gate
when the palm is occluded or mislabelled, and gain nothing on a moving target, where delay dominates. F or G best overall. E wins only on moving target.
The camera-offset win is close to arithmetic; the informative output is where the sign changes as camera, encoder and palm error vary.

## Disproof
F and G no better than base overall, or their gain surviving when palm sightings are replaced by sightings of another episode's hand error (no-signal control).

## Tuning rule
Each policy, base included, gets one knob and five values on the same scratch blocks (seeds 1..8 per regime; official seeds are 52-bit hashes).
Best equally weighted mean score wins. World constants may only change if a regime is saturated (scores at 0 or 1), never by which arm wins.
