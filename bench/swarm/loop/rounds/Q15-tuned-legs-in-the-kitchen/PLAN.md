# Q15 plan: the tuned walking network in kitchens

Written before any trial was scored.

**Idea.** Q06 tuned the last layer, kp and kd of the kitchen champion's walking network on a bare floor and gained +0.024 there. Here the same two files
go into the full kitchen body, and nothing else changes.

**Why it might work.** The body walks to every handle and button. Less sway and better tracking of small commands should land the stance sooner.

**Why it might not**
- Tuning used Menagerie's G1. RoboCasa's model has its own masses, friction and contact shapes.
- The kitchen body does things the tuning never saw: within 0.6 m of a stance it replaces the arm and waist targets by a tucked pose, and it asks the
  network to stand still while it judges the landing.
- The arms are held 0.19 rad further out, near counters and handles.

**First check.** Both bodies must use the network the same way: observation order, action order, scale, gains, rate, compiled kernel.

**Bodies.** `champion`: bench/kitchen60/runs/2-unknown-k54/body, unchanged. `tuned`: the same with Q06's `loco_policy.bin` and `loco_policy.json`.

**Trials.** Kitchens 13, 20, 28, 34, 41 and 50, never used to build the body. Four tasks, picked for the most walking in the champion's recorded
Kitchen 54 visit: OpenCabinet, StartCoffeeMachine, TurnOnSinkFaucet, PickPlaceCounterToSink. That is 24 pairs. Scene seeds are the chain's own,
777 + 100 x task index. Frozen `visit.py`, `--floor fixed`, cap 90 simulated seconds, one machine, both bodies of a pair next to each other in time.
The held-out kitchens are refused by the tool.

**Repeats first.** The champion plays six of these trials twice. Vision runs beside the control loop, so repeats are expected to differ.

**Measures.** Held; seconds until the first stance is reached (first change to the ACT phase); walks that ended blocked or missed; simulated seconds and
impulse of arm and hand contact with furniture while a walk is running; falls; invalid ticks.

**Decision**
- *Carries over:* held is not lower, falls are not higher, and the paired time to the stance is shorter by more than two standard errors.
- *Harmless:* held and falls are the same and time to the stance is within two standard errors.
- *Worse:* it loses two or more held tasks net, or falls more, or reaches the stance later by more than two standard errors. Then two halves are tried
  on the trials that got worse and on a fixed set of others: `no-arms` (Q06 without its arm and waist changes) and `old-gains` (Q06 with the champion's kp and kd).
- A difference no larger than what repeats of one body show is reported as no difference.

## Added after 52 of the 54 trials

Pick-and-place looks better with the tuned network: held 4 of 4 so far, the champion 2 of 5. With this much luck between repeats that proves little, and it was
noticed by looking at four tasks. So before anything is claimed, both bodies play pick-and-place twice more in each of the six kitchens (r2 and r3; the
champion's second visit to kitchen 34 already exists). Only these fresh trials test the claim: it stands if the tuned body holds at least 4 more of the 12 than the champion.
