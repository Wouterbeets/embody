---
track: robo12
claim: A walker that only knows one direction can be steered by rotating the frame it sees
status: practice
evidence: 0.43 to 0.56 on 12 practice trials against the same trials, falls no higher
breaks: turning faster than 0.5 rad/s at 1.6 m/s: more falls. Slower than 0.3: it misses waypoints
---
Leave the gait alone and turn its x axis slowly towards the goal. Feed it position as a path unrolled in that frame. The first version rotated positions about the world origin: far from
the origin a small turn then moved the robot by metres in its own eyes, its foot targets jumped, and it fell 8 to 10 times per trial.
