# Q22: search the numbers of the walker that plans

**Track** `robo12` version 4 (`kit/robo12late`: slow motors, late senses, full marks at 2.5 m/s). **Why** Two very different walkers are nearly level. The champion plays a rhythm whose 41 numbers were evolved: 0.962 on version 3. Q03's
`candidate/` solves for its joint torques at every tick and was grown from prose in 60 trials: 0.940, with less than half the sliding (0.18 against 0.42 m/s). Nobody has ever searched its numbers.

**Read** Q03's report and `candidate/`, Q12's report and `tools/`, Q19's plan and whatever it has published.

**Do.**
1. Score `candidate/` unchanged on version 4, 120 practice trials, beside the champion and Q19's best body so far. A solver that trusts its state may suffer more from delay than a rhythm does: find out first.
2. Put it into a compiled loop like Q12's, from the same source file as the body, and check it against the kit trial by trial.
3. Give it the delay: predict the state to the moment a torque lands. The body has a model and knows its own commands, so this should cost it less than it cost the rhythm.
4. Evolve its weights, timings and footholds together on whole trials, all six families, with prices on sliding, effort and falls set a little under the track's limits.
5. Where it stays weak (weak knee 0.88, shove 0.91), look at the logs before searching more.

**Compare** with Q19's best body at the same number of search episodes. That says which kind of walker is worth breeding from.

**Watch for** solver time: report the slowest tick, because a body that needs more than 2 ms per tick can't run on a robot.

**Target.** Beat Q19's best body on 120 fresh practice trials of version 4 by 0.03, inside the ceilings. Hand in `candidate/`, tools and cards. Don't freeze an exam.
