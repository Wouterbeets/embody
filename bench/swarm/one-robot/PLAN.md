# Plan, written before any scored outing

**Question.** The same skills, in one body, in one house: how much of "shoot five hoops, then cook some dinner" gets done when the skills are simply
called one after the other, and how much when the body has learned to hand over between them?

**The story** (stories/hoops_then_dinner.json), nine steps in this order: five baskets; food from the counter into the sink; tap on; microwave on; coffee
on; cabinet open; drawer open; drawer closed; microwave open. "Dinner" is these eight jobs. No meal is carried to a table or eaten.

**Two bodies, identical but for lessons.json.** Same weights, same skills, same throw, same director.
- *Strung together* (`--lessons ""`): when a job is done the next one is called, from wherever the robot is.
- *With handovers*: the lessons in body/director.py, as they stand when this plan's scored outings start.

**Practice:** kitchens 54, 10 and 36, seed 777. Anything may be changed on what they show. (54 and 36 turned out to be on the project's held-out list; practice in
them stopped when that was noticed, and later practice uses kitchens 10 and 9.)
**Scored:** kitchens 3, 4, 6 and 48, seed 1001. One outing per kitchen and body, 900 simulated seconds, no retries, every outing reported. If an outing
crashes for a reason outside the body it is run again and that is said. The body is not changed between scored outings; a later version is scored on
new kitchens. Kitchens 6 and 48 were visited before by the kitchen champion (one job per fresh kitchen, seed 777), so they are not new to its skills. The champion's
makers also worked in kitchens 3, 4 and 6: only 48 is a kitchen its skills were not built in.

**Counts.** Baskets: the ball passes down through the ring. A job: RoboCasa's own rule true for 500 ticks (1 s) in a row; closing the drawer counts only
after it was opened. Main number: jobs held out of 8, summed over the kitchens. Also: baskets, shots, falls, whole stories.

**The robot is given:** a floor plan (where RoboCasa would stand it for each job, and the shooting spot), where the ball is, whether each job is done right
now, and the ball placed in its open hand. **It is not given:** resets, fresh kitchens, or being laid down in front of each fixture.

**Fixed just before scoring.** Lessons in the handover body: go, withdraw, back, remember, map, later (body/director.py says what each does). Both bodies get
90 s per step, are not cut off in the middle of a try, and are stopped at 135 s whatever they are doing. Both keep the kitchen champion's own safety net:
when the robot has been stuck inside furniture for 3 s the simulator puts it back where it began, and every such time is counted and reported.

**Known from practice, not fixed.** Opening the microwave failed in both practice kitchens where the story got that far, although it worked at once when it
was the only job (kitchen 54). The robot tips forward with the door half open. Where it stands differs by about 2 cm between the two; whether that is the
cause is not shown.

**Added while kitchen 48 was running** (its first 430 s seen: 4 jobs held with handovers, 0 strung together; nothing seen of 3, 4 and 6). Most of that gap
looks like plain walking to the right place, which the strung-together body never does. So a third body runs after the scored pair, in the same kitchens
with the same seed: *walks there* (`--lessons go`), which only gets the first lesson. What the handover body holds beyond it is what the other lessons are worth.
It is an extra, not part of the main number.
