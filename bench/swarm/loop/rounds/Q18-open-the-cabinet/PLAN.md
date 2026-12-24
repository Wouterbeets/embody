# Q18 plan: open every wall cabinet

Written before any trial of this round was scored.

**What stands in the way.** The champion lets go of the door at about 20 degrees, and a door left there falls shut. Measuring the practice doors
([`tools/doors.py`](tools/doors.py)) adds a reason to doubt its geometry: in the ten kitchens it learned in, every door has its handle 0.44 m from the
hinge. Elsewhere it is 0.29 to 0.58 m, and all its motions swing around a hinge fixed at 0.49 m from the door's edge.

**Ideas, one at a time**
1. *Don't let go early.* Hold the handle until the other hand is behind the door, or pull past 30 degrees.
2. *Real width.* Feel the hinge from the path the handle takes in the first degrees of the pull, and scale every later motion with it.
3. *Look, then choose.* Pick the next motion from how the doors stand after the pull.
4. *Touching nothing counts.* An attempt without contact counts against that motion, and there is always a second motion to offer.

**What would make me drop one.** No more scenes held than the body before it on the same 12 scenes, or any new fall that repeats.

**Scenes.** All in the practice pool that Q13 proposed, so its exam pool stays unused. (Door sizes of the exam pool's cabinets were printed once
by the survey, by accident; no body has been run there, and nothing was tuned on them.) One scene per kitchen, scene seed 1377, cap 150 simulated seconds.

| Set | Kitchens | Use |
|---|---|---|
| A | 14, 20, 28, 32, 34, 37, 40, 43, 49, 55, 56, 58 | tuning and the comparison with the champion, two repeats each |
| B | 13, 16, 19, 22, 25, 26, 31, 38, 44, 46, 50, 52 | run once with the finished body, never tuned on |

Both sets mix narrow (0.29 m) and wide (0.58 m) doors, pairs and single doors. Kitchens 13, 20, 28 and 34 have a champion result from Q13.

**Then** all 8 tasks in 3 practice kitchens, against the champion's results in the same scenes.
