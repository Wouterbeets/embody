# `obstacles.py` (what is in the way)

## Role
Keeps a small floor map of furniture, plans detours around it, and notices when an arm pushes against something.

## What worked (keep the idea)
- **Two layers of 5 cm cells, as the old snag card proposed.** The waist layer comes from the eight range rays, the ankle layer from walks that got stuck. Hits raise a cell, rays passing through lower it, unknown floor counts as free.
- **Only trust the ring when standing:** pelvis above 0.60 m and nearly upright. The rays point along fixed room directions, 45 degrees apart, and refresh at 10 Hz with the camera.
- **Footsteps prove free floor.** A planted, loaded foot clears the ankle layer around it, and floor already trodden is never marked blocked.
- **Dear, not forbidden.** The planner (A*, 10 cm cells, body half-width 0.24 m) makes cells near furniture expensive but allows them, so the body can always back out.
- **Counter front from the densest band of ray hits** (2.5 cm wide, at least five hits), instead of the nearest hit. The old warning about one stray close ray was right. Pick and place takes the median of three estimates of the front, because each is sometimes 15 cm wrong and rarely two are.

## What failed or cost time (do not repeat)
- **Arms caught on furniture.** A swinging hand hooks under a counter lip. Tuck the arms within about 0.6 m of a stance.
- **Pushing on the same spot never frees a caught limb.** Back off, then try again. A stance blocked from the side rules out the others on that side.
- **Furniture beside the goal** (stove, wall, fridge) stopped the walk short. Where the task has room, the goal now shifts sideways, 5 cm clear of the thing.
- **Some stances cannot be reached exactly.** Pressed against a counter near the goal for 1.2 s, the robot now plants there.

## What was still weak at the end
- **Eight rays at waist height see one thin slice.** They miss open oven doors and low drawers, and also worktop lips and open doors overhead (inferred). At 1 m, neighbouring rays are about 77 cm apart (computed), so narrow things slip between them.
- **Low things were found only by getting stuck.** The ankle layer is filled when a walk makes no headway for 2000 ticks (4 s). It marks a guessed patch, 30 cm deep and 50 cm wide, from the pelvis position. No foot contact is used, although the module's own text speaks of a stopped foot.
- **The straight-walk check ignores the first and last 30 cm,** where most contact with counters happens.
- **Nothing watches the arms' path.** A raised arm did not clear a fridge beside the coffee machine, and the answer was a stance further left. After a restart in K54 the arm was pulled down through an open cabinet door, and the robot fell.
- **The arm-contact detector has no user.** The old card's idea was rebuilt with filtering and debounce, but in the final body no module reads its result. The hand skills detect touch by joint stall on their own. Contact on elbow, forearm or torso was never located.
- The old online world-model cards (JEPA) were left out as advised.

## Refactor target
Keep the two-layer map, footstep clearing and the escape-friendly planner. Give the map height, so low, waist-high and overhead things are different facts. Let the arms ask the same map as the feet, and drop any contact signal nobody reads.
