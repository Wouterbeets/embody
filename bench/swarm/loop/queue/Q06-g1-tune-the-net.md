# Q06: tune the walking network on a CPU

**Track** `g1-floor`. **Why** The walking network was trained on a GPU for clean kitchens. No GPU is available now, but a small change to a good network may not need one.

**Do.** Search a small number of parameters around the trained network, not all 217,000: the last layer's biases (29), per-joint action scale and gains (58), or a low-rank change to the last layer.
Use evolution strategies with common random numbers across a generation, over all five families, with short 8 s episodes that start standing. Measure episodes per minute first and
plan the budget from that (a full 22 s episode takes about 5 s of one core here; dropping the unused parts of the observation and calling the C network directly should make it several times faster).

**Watch for** gains that come only from the families you sample most, and from noise: re-score the best five on trials the search never saw.

**Target.** +0.015 mean on 40 practice trials, no family more than 0.01 worse, `effort` no higher. If 4 cores can't do it in 6 hours, report the learning curve and what budget would.
