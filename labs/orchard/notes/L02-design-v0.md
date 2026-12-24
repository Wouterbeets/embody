# L02 design v0 (written before any code was run or any score seen)

Question: when is the last useful look on a continuous approach?

**World.** Public G1 arm chain and torso camera (public/), waist fixed, one arm, 50 Hz. Fixed world target. The torso
drifts and sways a little, unobserved except by looking, so the target moves in the body frame. Unknown per-episode
joint offsets, camera rotation and camera translation errors. A frame gives target and fingertip as pixel+depth with
noise, arriving after a latency. The target is not seen when out of frame or behind the arm's own capsules.
**Policy.** Every arm shares one linear-Gaussian filter (target, camera error, joint offsets), one path generator, one
IK and one correction slew limit. Arms differ ONLY in when frames are taken (H: in speed). Everyone has 8 frames: 2
shared "recent" ones plus 6 to place. Base puts all 6 in the recent estimate (no approach-time charge). A at the start,
B halfway, C late, D 3+3, E evenly spread, F when filter uncertainty exceeds a tolerance that tightens with approach,
G as late as the robot's own body model says the target is still visible and a correction still fits. Every approach
frame slows progress and so costs time. H is slowed by the same time and gets no approach frames: a control, not
nominable.
**Score.** Success = lateral error within tolerance from a 3 cm pre-contact gate until contact, endpoint within
tolerance, whole path solved, no joint jump. Each success is multiplied by T0/T and L0/L (time and path charge).
Guards: approach time, path ratio, rejected motions, p90 gate error. Also usable correction before the gate, in mm.
**Causal prediction.** Value rises with later looks (less stale, hand nearer target so camera error cancels) until
occlusion, latency and the slew limit cut it off. Predict B or G best, C worse than B where the hand hides the target,
A about equal to base, H at or below base.
**Disproof.** If no arm A to G beats base after charges, or if blank frames do as well as real ones, looking late is not
useful here. **How a neutral learner wins:** if drift and calibration error are small, 8 averaged early frames are as
good and cost no time; also any arm that wastes frames on a hidden target loses outright.
