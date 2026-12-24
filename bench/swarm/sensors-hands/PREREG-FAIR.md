# The corrected grasp without touch against the champion. Written before any of these kitchens was played

**Question.** Does the grasp motion alone, with no touch cells, finish more kitchens than the champion's push?

- **Kitchens:** seeds 700-795, 96 in all, 90 simulated seconds each, the world's usual eight objects, 12 of each. No published run has used them.
- **Arms, same kitchens, neither with touch, lidar or wrist cameras:**
  - `champion`: the K54 body, unchanged.
  - `fair`: the body with grasp.py in its blind mode, minus the faulty empty-hand rule for picking from above. On things taken from above it is `trust` of the thin-object test; from the side it is `blind` of the first test.
- **Main number:** *finished*: in the basin for a second, hand away. The champion pushes, so *carried* would be unfair to it. Exact two-sided sign test on the kitchens that differ, 0.05.
- **The call:** p < 0.05 names the winner, whichever it is. Otherwise: not shown either way.
- **Also reported, not part of the call:** carried, by object, first tries, time, falls, highest force.
- **What it cannot say:** anything about touch, which is in no arm.
- **Every run counts,** none is repeated for its result. A run that crashes before its receipt is run again once and named. No kitchens are added afterwards.
- **Frozen:** grasp.py c800704c8bd42be9, bench.py fec60d3a8d11ca19, bench_fair.py 3107b325df3620e3, score_fair.py 7abb806026f64fc6. Champion: bench/kitchen60/runs/2-unknown-k54/body. World: plain_kitchen.py a9a466411c147813, g1_senses.py a70f41e1b4806d78. MuJoCo 3.3.1.
- **Seen before this:** `fair` was played on used seeds 1, 2, 3 and 6 to check the plumbing: 4 of 4. On seeds 100-131 the champion finished 24 of 32, the uncorrected no-touch grasp 28.
