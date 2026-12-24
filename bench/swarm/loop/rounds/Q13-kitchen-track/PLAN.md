# Q13 plan: make the kitchens a track

Written before any trial was scored.

**Idea.** One task in one kitchen is one trial. The frozen runner already allows it (`--tasks X --task-cap-s N`). In the chain, task k is built with
seed + 100k, so a single-task trial gets that seed and meets the same scene as in a full visit.

**Trials.** Practice kitchens nobody has worked on: 13, 20, 28, 34, 40 and 50, all 8 tasks. Kitchen 10 is a check against a recorded run and is reported apart.
Held-out kitchens (6, 12, ..., 60) are refused by the trial script itself, before anything loads.

**Changed after two trials.** The map runs with a cap of 150 s instead of 90: the recorded Kitchen 10 visit needed 141 s for OpenMicrowave. A shorter cap can be
applied afterwards, because every hold has its time.

**Score to try first.** Held: 0.8 + 0.2 x (1 - seconds / cap). Not held: 0. Guards: falls, invalid ticks.

**Measured, in this order**
1. Seconds of computing per trial, split into loading and running.
2. Repeats of the same trial: does held flip, how far do the seconds move?
3. The champion's map: held, seconds, falls, invalid ticks for each task and kitchen.
4. Attackers: a body that stands still, a limp one, a thrashing one. Any task that pays one of them has to be repaired or dropped.
5. From the spread: how many trials an exam needs to see +0.05.

**What would make me drop the idea**
- Single-task results that disagree with the chain for reasons other than luck.
- The same trial flipping so often that an exam costs more than a day on 8 machines.
- An attacker earning more than 0.05 on a task, with no honest repair.
