# Q08 plan: late look and sensor clock, with real contact

Written before any scored run. What changes after practice is listed at the bottom.

**Question.** Two ideas won in toy worlds without contact: look again at 60% of the reach, and work out when a frame was taken. Do they
help a balancing G1 that really touches things, and should the kitchen champion adopt either?

**World** (`reach.py`). The physics, wire state, robot and objects of `sensors/plain_kitchen.py`, with a counter, a riser under the target
and a neighbour object 11 to 16 cm away. The champion's own planted legs, arm servo and IK do the moving, at 500 Hz. The reach is about 24 cm
in 1.5 s, then a slow forward probe until something pushes back. The hidden errors are the toy worlds' sizes, times a factor:
arm encoder offsets 12 mrad, camera turn 12 mrad and shift 3 mm, odometry drift 2 mm/sqrt(s) at rest and more while the hand moves,
1.5 px and 8 mm depth noise. Frames come at 10 Hz. A slow push of a few newtons on the trunk makes the body sway.
Assumption to remember: the eye can also see the robot's own fingertip. The champion's trained net can't do that today.

**Arms.** All share one Kalman filter, one reach and one correction limit (0.10 m/s).

| Arm | Frames used | Capture time |
|---|---|---|
| early | the last 8 before the reach | assumed fixed delay |
| late, fixed / estimated / stamped | 2 before, 6 captured after 60% of the reach; 40% pace meanwhile | fixed 165 ms / estimated from hand and landmarks / true |
| late, blank | as late, but the late frames are empty (control for slowing down) | true |
| late, no hand | as late, but the fingertip is never seen (what the champion's eye could do now) | true |
| rival, fixed / estimated / stamped | every frame, trusted less with age and with hand speed times clock doubt | the same three |

**Sets**, 60 fresh paired trials each: *main* (delay 30 to 300 ms, jitter 0 to 35 ms, error factor 0.5 to 2, left and right hand, three
heights, straight and slanted entry); *slow camera* (as main, delay 300 ms); *small errors* (as main, factor 0.2).

**Measured.** Hit: the first contact of the hand with the target lies within 15 mm of the aimed point, and neither object is knocked over
(tilted over 30 degrees, moved over 5 cm, or fallen). Also touches alone, objects knocked over, time from reach start to touch.

**Predictions.** (1) Main: late stamped beats early by 0.10 or more in hits. (2) Slow camera: late fixed is no better than early.
(3) Small errors: all within 0.05. (4) Clock: estimated beats fixed by 0.03 or more for the late look, less for the rival.
(5) The rival with the same clock is at least as good as the late look, so the schedule itself is not the point.

**Adopt** the late look if late minus early is at least +0.05 on main with the 95% interval above 0, late beats blank, and no more objects
fall. Adopt the clock if estimated minus fixed is at least +0.03 with the interval above 0 under the better schedule, *and* the
champion has a timing problem to solve: its wire already tags each frame with the tick it was taken on.
Prefer the rival over either if it wins with the same clock.

**Then the champion.** If something holds, patch `kitchen60/runs/2-unknown-k54/body` and play the full PlainKitchen task, paired, on fresh seeds.

**Seeds.** Practice below 1,000; official sets start at 500,000, 600,000 and 700,000, run once after the code is final.

## Changed after practice, before the official sets

Practice used seeds 10 to 135 of `main`; all arms were seen there on 28 trials (early 0.61, late stamped 0.75, late fixed 0.39, rival stamped 0.68 hits,
in an earlier version of the scene). So the predictions above are not blind any more, but they are left as written.

- The camera's own housing no longer blocks its view, and the two marks moved into the picture.
- The robot stands 46 to 50 cm from the target instead of 40 to 44, and its fingers dip 0.35 rad: the wrist had jammed against the chest and the curled
  middle finger had hit the counter's edge, in every arm alike.
- The hand stops pushing 0.10 s after first contact instead of at once.
- The estimated clock may watch every frame, since the camera runs anyway. The aim uses only its arm's frames.
- "Trusts old frames less" is the filter's own forgetting (odometry drift since then), not an extra discount.
- Arms, thresholds, error sizes and adoption rules are unchanged.

## Kitchen champion, planned before its run

The late look as a patch: from 60% of the way to the object until the hand goes down, `tasks.py` looks again and shifts the hand at up to 0.10 m/s, by at most 5 cm.
60 fresh paired kitchens, seeds from 800,000, 90 s each. Seen before: seven champion runs, where the hand was already aimed within about 1 cm and both
failures had good aims. Prediction: no difference beyond +-0.05 in tasks done. The clock is not tested here because the wire already stamps each frame.
Adopt only if tasks done rise by at least 0.05 with the interval above 0, or stay level while first strokes gain that much.

## Second official run, and why

The three sets were run once on seeds from 500,000, 600,000 and 700,000. The hand-blind arm then did badly even with tiny errors, which led to a
fault in the world: Menagerie's torso frame lies 10 mm lower than the one the champion's camera pose is written in, so `plain_kitchen.py` puts the
camera 10 mm below where the body believes it is. Every trial of the first run carries that extra error, and "small errors" was not small.

`reach.py` and `kitchen.py` now put the camera where the body believes it, without touching `plain_kitchen.py`. The sets run again on seeds nobody has seen,
from 510,000, 610,000 and 710,000. That second run is the result; the first is kept as a test with a badly mounted camera.
Rules, thresholds and predictions stay. Three arms are added, chosen after seeing the first run, so they only explain:
`early_no_hand` (is it blindness to the hand or the schedule that hurts?), `late_measured` and `rival_measured` (one delay measured beforehand: is a clock per frame needed?).
The slow-camera and small-error sets leave these three out, and the kitchen run starts after them.

While the second run was under way, `plain_kitchen.py` was repaired upstream by moving the waist joints. `reach.py` builds its own scene and gives identical rows with either
version. The kitchen run uses the repaired file. That version put the camera inside the head's shell, so an unfinished kitchen run was thrown away unread
and `kitchen.py` now hides the shell from the eye.
