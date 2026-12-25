# Plan: the same test without perfect senses (frozen; hashes in `FROZEN.txt`)

**Question.** In [the first test](../REPORT.md) the robot sensed its own speed, height and foot load. A real G1 can't. Does correcting the simulator from a few tries still win when it has only what a G1 carries?

**What changes.** The body gets joint encoders, a gyro, an attitude and an accelerometer, each with noise, and with a small constant error in each try (accelerometer 0.1 m/s2, gyro 0.01 rad/s, attitude 0.3 degrees).
Attitude is measured against gravity, so a sloping floor looks level. Speed, height and foot contact are estimated: the lower foot is assumed to stand still, and the accelerometer fills in.
Every method, the practice simulator and the ceiling use the same estimator. The learner scores its own tries by estimated speed and no longer uses speed or height as evidence when it fits its simulator.
A fall is still reported to it. The exam still measures the true speed.

**Starting bodies** were made again with these senses, without any reality: 30 more generations in random worlds from the first test's starting body, 32 more for `randomised, longer`, and a new library of 8.

**Everything else is as in [the first plan](../PLAN.md):** methods, tries, exam, 12 fresh realities drawn after freezing, and the pass rule at 10 tries (against each of `randomised, longer`, `direct` and `pick`:
at least 0.03 better on average, exact one-sided sign-flip p < 0.05, falls at most 0.02 above). `windows` is not run.
Also reported: the comparison with `randomised`, and the swap check, in which bodies calibrated on another reality take the exam.
