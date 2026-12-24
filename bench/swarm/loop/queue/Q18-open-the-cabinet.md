# Q18: open every wall cabinet

**Why** The wall cabinet is what stops the kitchen champion. On its first visits to unseen kitchens it cost the last two tasks in three of them, and nothing else came close. Read `bench/swarm/kitchens/k24-k30-cabinet` and `k48-k60` first, then the `kitchen` cards.

**Known.**
- The hand finds the right door and lets go at about 20 degrees. An untouched door falls shut below about 23 degrees (26 in one kitchen) and swings on to about 40 above it. The task needs 81.
- The skills assume 0.445 m from hinge to handle. Real doors measured 0.33 to 0.53 m, and the body got stuck on the three furthest from its assumption. That is a lead, not a proof.
- After a first pull the body goes on to push, whether or not the door is still open. With one of two doors open it has a single motion left, and it repeated that 13 times while touching nothing.
- Swapping code while a hand is behind a door throws the robot. Raising an arm near a stove tipped it 6 times.

**Hard rule.** Kitchens 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60 are held out: read their write-ups, never load them. Find practice kitchens with narrow (under 0.38 m), wide (over 0.50 m), single and paired doors, and use those.

**Do,** one idea at a time, each on the same scenes as the unchanged champion:
1. Pull past 30 degrees before letting go, or keep one hand on the door until the other is behind it.
2. Work out the door's width from what the eye and the hand measure, and swing around the real hinge.
3. Look at the door after the pull, and choose the next motion from its angle: pull again, push, or finish.
4. An attempt that touches nothing counts against that motion. Never offer only one motion.

**Measure.** Cabinet held or not, seconds, falls, tipping and door angle per attempt, on at least 12 practice scenes, two repeats each: the same scene can differ from run to run. Then all 8 tasks in 3 practice kitchens, to show nothing else broke.

**Target.** Held in 10 of 12 scenes, and no new falls. Hand in the whole body as `candidate/`. If time is left, take the sink tap: it ate 8 to 9 minutes in two kitchens because the lever is touched but not pushed far enough.
