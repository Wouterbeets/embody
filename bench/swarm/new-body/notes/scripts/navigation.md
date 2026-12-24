# Navigation: walking to a stance

## Role
Turns a goal (place, heading, tolerances) into velocity commands for the walking policy, routes round furniture, lands on two quiet feet, and reports "aligned" or "blocked" to the task.

## What worked (keep the idea)
- **Goals are immutable and numbered.** Any change, pure turning included, is a new revision that starts with no route, integrators or timers carried over. Reports about an old revision are ignored. The old turn-in-place deadlock does not appear in this generation's log.
- **Tolerances come only from the goal.** Stances ask for 3 cm and 0.06 rad, widening by 3 cm per block up to 7 cm. Looks ask mainly for the heading. Walking must reach half the tolerance before it stops.
- **Average pose over one gait cycle (345 ticks), led half a cycle forward**, so sway cancels.
- **Learned landing shift.** The body moves a little while stopping. The measured shift is averaged and aimed off next time.
- **Speed:** 0.8 m/s far away, 0.4 within 1.2 m of path. It faces its travel direction beyond 0.9 m and the goal heading inside that. Small bounded integrators remove the last error.
- **Tucked arms** inside 0.6 m of a stance, released beyond 0.8 m. Swinging hands hook under counter lips.
- **Pressing is not failing.** After 1.2 s without headway and within 1.6 times the tolerance, it plants there, because a counter is in the way.
- **Blocked after 4 s without headway.** The spot ahead is marked as a low obstacle, the task backs off to a viewing place, and blocked stances lose rank. Pushing on the same spot never freed a caught limb.
- **A goal may give way sideways** by an amount the task allows, when a stove or wall beside the body stops it (coffee machine in a corner).
- **Obstacle map:** 5 cm cells, separate ankle and waist layers, unknown counts as free, A* in small slices per tick. Cells near furniture are expensive, never forbidden, so the robot can always back out.
- **A look counts once the heading is right**, even up to 30 cm off its place, after bar stools kept shoving the body. Viewpoints the range ring shows to be inside furniture are skipped.

## What failed or cost time (do not repeat)
- **Restarting the walk on every wobble of the visual estimate.** Goals now move only beyond 1.2 cm, and 15 cm for looks. A vaguer sighting elsewhere must not move the goal.
- Retrying a blocked stance from the same spot.

## Old-card advice
- Right: numbered goals, cycle averaging with lead, one tolerance source, no stacked aim offsets, folding arms, occupancy grid.
- Replaced: the hand-made back-out lanes, by A* on a map.
- Not finished: a "pass through" goal mode was declared but nothing implements it.

## What was still weak at the end
- **Eight horizontal range rays at waist height, 10 times a second, are all it knows of the room**, 45 degrees apart. Stools, open oven doors, drawers and toe-kicks above or below that plane are found by bumping into them.
- **Leg and side contact is inferred only from lack of progress**, which costs 1.2 to 4 s each time.
- The averaging window matches the slowest cadence only; the clock speeds up with walking speed (inferred mismatch).
- The final changes (sideways giving way) came as the run ended, with little live evidence.

## Refactor target
Keep the revision contract, landing logic and pressing rule. Give the map better sources than eight rays and collisions.
