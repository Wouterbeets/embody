---
track: robo12
claim: For searching, a sole tested against a height field at 12 points replaces the engine's contact solver and is about six times faster, with the same scores
status: practice
evidence: 48 trials: 0.470 against 0.462 exact, and the same order by slope; 12.8 s against 79 s, implicit integrator at 2 ms included
breaks: single trials differ a lot, only means agree; other body parts pass through the ground
---
MuJoCo lets a program replace the collision function of one pair of shapes. Put the original back afterwards, and score finalists in the exact physics.
