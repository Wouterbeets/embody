# Why Kitchen 12 stopped at the first task

The visit held 0 of 8 tasks, with no falls: the body made 58 attempts at `OpenDrawer` in 900 simulated seconds and none counted. The score is [`k12.json`](../receipts/k12.json).

**It was pulling the wrong drawer.** The task's drawer is in the island at y = -3.10 m. All 58 attempts aimed at the one beside it, at y = -2.4 m, and that is where the hand's contacts are. It touched the neighbour's handle or front in most attempts, and never the target.

**The right drawer opens easily.** [`pull.py`](pull.py) loads the same scene and pulls the target with a plain force, without a robot: 10 N opens it fully, just as in Kitchen 6, where the body did open it.

**How the body picks a drawer.** `ANCHORS` in `tasks.py` says where a drawer should be relative to the place the robot starts, and the body takes a drawer its eye reports near there. After a miss it changes the motion, and never the drawer. It had 4 motions and used each of them 14 or 15 times on the same wrong one.

**Not settled:** why the eye reported the neighbour and not the target, which was straight ahead. The target has one small round knob, 3 cm across, where Kitchen 6 has a bar 13 cm wide, so the eye may not have recognised it. The visit does not log what the eye reports.

What would help: after a full round of motions has failed on one drawer, try the next one. The task text also names the drawer ("Open the left drawer", or right), and the body does not read it for this task.
