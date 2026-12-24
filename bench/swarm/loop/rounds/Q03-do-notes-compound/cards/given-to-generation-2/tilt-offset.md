---
track: robo12
claim: A jump in reported tilt that the gyros did not feel is sensor error and can be removed within 0.1 s
status: practice
evidence: the body with both methods: 12 imu_bias trials, no falls, 0.95; the body with only the slow method: 0.87, 2 falls in 12
breaks: a foot that is not flat (heel up, on its edge) reads as an offset
---
Two methods, best together. Fast: turn the gyros into roll and pitch rates and integrate them, compare the change in reported tilt over the last few hundredths of a second with the change the gyros account for, and take
over a difference above about 0.025 rad as an offset. Slow: while one foot stands flat in mid-stance, tilt equals minus the sum of that leg's joint angles (pitch: hip, knee, ankle; roll: hip roll, ankle roll), so
offset = reported tilt + that sum; average it over about a second. If the gait has its heel up in mid-stance, that remainder is not zero on a clean trial: measure it once on clean practice trials, write it into the body as a constant and subtract it (pitch sum +0.16 rad in the phase-driven gait, roll 0).
