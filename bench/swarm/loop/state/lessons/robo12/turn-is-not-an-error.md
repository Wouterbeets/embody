---
track: robo12
claim: When the walking frame turns, its turning rate must be taken off the gyro reading, or the gait brakes the turn it was asked for
status: practice
evidence: 35 trials: uptime x progress 0.551 to 0.575, falls 1.11 to 0.97; the difference is within noise
breaks: untested alone at 0.5 rad/s, where the error is smaller
---
The standing leg damps yaw speed with gain 0.57. At 0.8 rad/s that is a constant push against the turn, which the yaw spring (gain 2) can only cancel by lagging 0.23 rad.
