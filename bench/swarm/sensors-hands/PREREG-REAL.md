# The grasp without touch against the champion's push in real RoboCasa kitchens. Written before any of these visits

**Question.** In the plain test kitchen the grasp finished 89 of 96 and the champion 75. Does that hold with RoboCasa's kitchens, objects and the body's real eye?

- **Kitchens:** layouts 13-59 without the held-out ones (18, 24, 30, 36, 42, 48, 54), 40 in all, style = layout, seed 4242. One visit per body. The task is PickPlaceCounterToSink alone, 120 simulated seconds, floor fixed. Nobody has published a run with this seed.
- **Bodies, both without touch, lidar or wrist cameras:** `champion`, the K54 body unchanged; `fair`, the same body with `fair_grasp.py`, the corrected grasp of PREREG-FAIR.md. The two visits to a kitchen run at about the same time on one machine.
- **Main number:** *finished*, RoboCasa's own success held for 1 second. Exact two-sided sign test on the kitchens that differ.
- **The call:** p < 0.05 names the winner, whichever it is. Otherwise: not shown either way.
- **Also reported, not part of the call:** time, carried (over 3 cm above its place when it came over the basin), falls, every kitchen.
- **Little room to win:** elsewhere the champion finished 14 of 15 of these layouts with seed 777, and the grasp with touch 12. If it does as well here, 40 kitchens can show a clear loss of the grasp but hardly a gain. "Not shown" would then not mean "equal".
- **Every visit counts,** none is repeated for its result. A visit that is killed or errors before its end is run again and named. A kitchen that cannot be built is named, and then there is no call. Visits are not exactly repeatable, because the eye runs beside the control loop.
- **No tuning for these kitchens.** The grasp is as it was in the plain kitchen.
- **Frozen:** grasp.py c800704c8bd42be9, fair_grasp.py 867a791a7179fefb, make_body.py 6a90d0b6376e5019, make_fair_body.py b21748324f61ee60, visit_watch.py 53fe15c845e8febd, run_real.sh 9f0882d1be7b1bde, score_real.py 3b2c795d1286e912, visit.py 53205c867d83c2ba. MuJoCo 3.3.1, robosuite 96da5da, RoboCasa c95a22c.
- **Seen before this, same seed, layouts 1-7, which do not count:** the grasp finished layouts 2 (twice), 3, 4 and 5 and missed 1; a visit to 7 was killed because I ran four at once. The champion finished 1 and missed 2.
