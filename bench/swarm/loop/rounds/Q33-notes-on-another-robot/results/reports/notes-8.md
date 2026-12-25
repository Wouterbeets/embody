**Entry:** `body/` (`controller.py`, `wbc.c`, compiled at start, 0.08 ms per call). All 60 trials and 17 of 40 minutes used.

**What it does:** Every tick it solves one whole-body least-squares problem with torque, friction and foot-twist limits inside. Balance uses the capture point from angular momentum, with foot placement and centre-of-pressure control. It reads all three telemetry layouts, removes tilt jumps, estimates knee strength and trunk mass, and slows for corners.

**Scores:**
- Final file, 3 trials, no falls: shove 0.916 (seed 32, tuned on) and 0.937 (seed 77, fresh); weak_knee 0.930 (seed 88, fresh).
- Same gait, before the last corner and side-push edits: imu_bias 0.955, weak_knee 0.900 and 0.921, shove 0.510 (one fall, then circling a waypoint; those edits fixed that seed).
- Earlier settings only: payload 0.989, new_firmware 0.865 (slower gait), ice 0.805 (much older version).

So payload, ice, imu_bias and new_firmware were never run on the final file. I expect about 0.93, with occasional falls. In the last seven trials slide was 0.20–0.29 and effort 0.12–0.19, so effort is close to its 0.20 ceiling.

**Wish I had known:**
- A tight modelled friction or twist limit causes falls: the swing leg lags, hits the other leg and the trunk winds up. Loosening it (cone 0.5 to 1.0, twist 0.045 to 0.11) and narrowing the stance to 0.165 m helped most.
- The trailing knee locks at pelvis height 0.85 m; 0.82 m works.

**Notes that held:** whole-body solve with limits inside; angular-momentum capture point and its reference path; pelvis height and locked knee; colliding legs; climb cap; hip pitch as the limiting motor; real speed about 0.9 of the setting; the tilt-jump, weak-knee and both telemetry cards; payload mass; staying near 2.2 m/s; "too tight a twist limit makes the heading run away".

**Wrong or misleading here:**
- Twist limit 0.055–0.07 and friction cone 0.6: too tight.
- Stance width 0.20 m, "0.15 is too close": 0.165 was best.
- Step 0.28 s, "0.31 or more is slow": 0.35 s planned (0.31 real) reached 2.1 m/s.
- Turning at 0.7 rad/s: too fast at speed; I used 0.85 divided by speed.
- Learned foot offset of −3 to 12 cm: it needed about −4 to −7.
- Trunk mass, foot size and centre-of-pressure limits belong to the other robot.
- Low heading weight: raising it, together with the looser limits, helped.

**Little or no use:** the ice card, the flat-foot tilt check, slowing before pushes, shortening the weak leg's step.
