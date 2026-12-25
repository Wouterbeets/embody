---
track: robo12
claim: With slow motors and late senses a walker that plans with a model of its mass beats a rhythm with tuned gains, before and after tuning
status: practice
evidence: version 4, 120 kit trials: planner with a predictor 0.758 untuned and 0.944 tuned; best rhythm 0.735 after 12,800 search trials and more
breaks: the rhythm was ahead on version 3, without delays (0.962 against 0.940), and the planner needs its mass matrix and a solver (under 1 ms a tick)
---
The planner used no predictor at first and still scored 0.745 of 1 there, where a rhythm tuned without delays scored 0.08. Its torques come from the present state at every tick; a rhythm's gains were tuned to the timing.
