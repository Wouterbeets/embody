---
track: robo12
claim: Slowing further while the waypoint is more than 0.5 rad off to the side cuts the falls left in turns without costing progress
status: practice
evidence: 32 trials on tuning seeds: falls 0.59 to 0.12 per trial, uptime x progress 0.595 to 0.652; 40 others: falls 1.40 to 0.95, 0.540 to 0.563; on the 48 standard trials only 2.58 to 2.42
breaks: it does nothing for falls caused by a biased tilt sensor
---
Before most falls in a turn the waypoint was 0.8 to 2.3 rad off, the walker went 1.7 to 2.0 m/s, and its body had turned 0.6 to 1.0 rad further
than its path, near twice what the hip can twist. Brake at 0.5 m/s per second, speed up at 0.1. Turning less in long turns instead (0.5 rad/s) lowered the score.
