# Does the new grasp land in the sink on the first go more often than the champion's push? Written before any of these visits

**Question.** With real object shapes the old grasp missed its first go in 18 of 24 RoboCasa kitchens. grasp_real.py is made to fix that. Does it now land more often on the first go than the champion?

- **Kitchens:** the 16 set aside earlier, layouts 15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59, style = layout, seeds 9101, 9102 and 9103: 48 scenes. The task is PickPlaceCounterToSink alone, 120 simulated seconds, floor fixed.
- **Bodies, none with touch, lidar or wrist cameras:** `champion`, the K54 body unchanged; `grasp`, the same body with grasp_real.py; `push`, the champion's own push with only the aiming rules of grasp_real.py (`peek`). The visits to a scene run one after the other on one machine.
- **Main number:** *first go*: RoboCasa's own success held for 1 second before the body starts a second go. A go is one entry of the task into its ACT phase.
- **The call:** `grasp` against `champion`, exact two-sided sign test on the scenes that differ. p < 0.05 names the winner, whichever it is. Otherwise: not shown either way. The three scenes of one kitchen are counted as separate, though they share a sink; the table shows every kitchen.
- **Also reported, not part of the call:** finished, time, carried, falls, and `push` against both. If `grasp` wins the call but finishes fewer than `champion`, that is said beside it. If `push` does as well as `grasp`, the gain is aim and not grasping, and that is said too.
- **A scene is not quite the same for each body:** one seed gives the same object, but sometimes at another place on the counter.
- **Every visit counts,** none is repeated for its result. A visit that is killed or errors before its end is run again and named. If one cannot be played, there is no call. Visits are not exactly repeatable, because the eye runs beside the control loop.
- **This is the only scored test of this pick in these kitchens.** Nobody opens their logs or pictures to improve it.
- **Tuned on:** the plain kitchen with half of each category's object files (and word lists for what to push adjusted after a look at 40 scenes with the other half), and the 34 free RoboCasa kitchens. This version of the grasp changed after nearly every batch, so its counts there are no estimate.
- **What it does,** all in grasp_real.py: tall and flat things are pushed as before, all else is picked from above. If a hand closes on nothing, or holds a long thing by its ends, it turns and grips again within the same go. The thing is lowered until it is below the worktop; if it meets the worktop first, the basin is further on and the hand goes on. Low "objects" beside the sink's middle are part of the sink. A target that looks deep makes the body look at the other side first.
- **Known before:** these 16 kitchens were played once with an older grasp and the champion (PREREG-REAL.md, seed 4242). Their logs were not opened for this work.
- **Frozen:** grasp.py c800704c8bd42be9, fair_grasp.py 867a791a7179fefb, grasp_real.py 52b3d3959ca1f394, make_body.py 6a90d0b6376e5019, make_fair_body.py b21748324f61ee60, make_real_body.py 8bdf0fe1c69f0e0b, motor.patch f8e26a83d55a889d, visit_watch.py 53fe15c845e8febd, run_first.sh 7e8f5bb911def148, score_first.py 232d884bde1bbb25, visit.py 53205c867d83c2ba. MuJoCo 3.3.1, robosuite 96da5da, RoboCasa c95a22c.

## Added while the visits ran, before anyone read a score (2026-12-25 07:45 UTC, about 32 of 144 visits done)

Another thread found that some RoboCasa scenes lay the robot down beside a doorway without a floor behind it, and any body falls through. So:

- **A start that `bench/swarm/loop/rounds/Q34-many-kitchens/tools/starts.py` calls unsound is void for all three bodies.** The script alone decides, with its limits as they were on science when this was written. The next seed (9104, then 9105 and so on) takes its place in that kitchen.
- Visits already played stay in the record. The result is reported with and without the void ones; the one without them, with the replacements, makes the call.
- `void.py` runs that check over the scenes and writes the list that `score_first.py --void` reads. score_first.py changes only by that option; its counts and its test stay as they were.
