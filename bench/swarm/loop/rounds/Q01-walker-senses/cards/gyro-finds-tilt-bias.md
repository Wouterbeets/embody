---
track: robo12
claim: A sudden false tilt can be removed by comparing the tilt sensor with the integrated gyro
status: practice
evidence: imu_bias 0.370 to 0.500 on 8 practice trials, falls 5.5 to 0; steering body 0.497 to 0.672
breaks: when the bias creeps in slowly, begins while the robot is down, or the gyro is biased too
---
Believe a jump of more than 0.03 rad within 24 ms, measure it over the next 24 ms, and keep it through falls.
A threshold of 0.012 also fired on integration errors after hard steps. The repaired tilt is also smoother than the raw one.
