The controller is final in `body/` (`controller.py`, plus `w.c`, compiled at start). I expect about 0.4, but the evidence is thin: the final version ran only two practice trials.

**What it does**
- Capture-point stepping at about 1.1 m/s, using angular momentum about the stance foot to predict motion.
- Force-based stance leg; inverse-kinematics swing leg.
- 0.08 s double support, which provides yaw torque.
- Slow corrections for load, lean and tilt-sensor bias; slows down when feet slip.
- `new_firmware` renames the state fields; an adapter rebuilds them.

**Practice scores**

| Version | Trial | Score | Falls |
|---|---|---|---|
| Final (target 1.08 m/s) | imu_bias:71 | 0.478 | 0 |
| Final | ice:61 | 0.425 | 0 |
| Faster variant (1.17 m/s), rejected | weak_knee:44 | 0.272 | 0 |
| Faster variant, rejected | payload:3 | 0.382 | 1 |

- Across these four, slide was at most 0.14 and effort at most 0.08, well inside both ceilings.
- I tuned on these seeds, so unseen trials may score lower.
- The final version never ran `shove`, `payload`, `weak_knee` or `new_firmware`. The version just before it scored 0.279 with 2 falls on new_firmware:72.
- After the knee weakens it walks at only about 0.4 m/s.
- All 60 trials and 17.8 of 40 minutes are used.

**What I wish I had known**
- Yaw torque from foot friction limits speed; double support helps.
- Plain centre-of-mass velocity predicts forward motion badly; angular momentum about the foot fixes it.
- The trailing leg over-stretches above about 1.3 m/s.
- Wider steps (0.22 m) coincided with the last falls disappearing.
- `new_firmware` changes the state layout.
