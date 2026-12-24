# Plan: search the numbers of the walker that plans

Written before any body was scored on version 4 in this round.

**The body.** Q03's `candidate/` solves for its joint torques at every tick from a model of its own mass, and picks footholds from the capture point. It was grown from prose in 60 trials and never searched:
0.940 on version 3 (24 trials). Version 4 (`kit/robo12late`) adds motors with a time constant of 2 to 8 ms and senses 2 to 8 ms old, both unknown to the body, and pays up to 2.5 m/s.

**Steps, one at a time**

| | Step | Why it might work | Drop it if |
|---|---|---|---|
| A | Score it unchanged on version 4 | tells how much a solver suffers from delay | never: it is the baseline |
| B | Move the whole controller to one C file, used by the body and by the search | gains then survive the move to the kit | trials differ from the kit by more than rounding |
| C | Predict the state to the moment a torque lands, with the body's own mass matrix and its own past commands, the stance foot held still | a rhythm needs hand-made inertias for this; this body has the real ones | no better than no prediction with the delays known |
| D | Evolve weights, timings, footholds and predictor together on whole trials, with prices on slide, effort and falls | its numbers were hand-picked in 60 trials | no gain on fresh seeds after 60 generations |
| E | Look at the logs of its weakest families, then change one thing | weak_knee and shove were its weakest | three ideas in a row bring nothing |

**Watch.** Solver time: the slowest tick, not only the mean. More than 2 ms can't run on a robot.

**Seeds.** Search from 300000 up, finalists from 700000 up, the 120 standard trials only for the baseline and the final comparison in the kit.

**Target.** Beat Q19's best body by 0.03 on 120 practice trials it has not been tuned on, inside the ceilings (slide 0.48, effort 0.20). Same number of search episodes as Q19 used.
