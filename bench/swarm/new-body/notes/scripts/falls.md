# Falls: every distinct cause in the logs

## Role
What felled the robot, and the fix. Live counts by kitchen, 1 to 11: 18, 2, 0, 1, 0, 0, 0, 7, 4, 0, 5. Unseen kitchen, two visits: 2 and 2 by the receipts. Nearly every fall explained in the commits began at the hands; the event log adds a group that did not (see the end).

## What worked: causes and fixes
1. **Pulling the centre of mass off planted feet.** Fix: end the attempt when the capture point is 4 cm outside the feet for 15 ticks, and let the learned legs step. In 16 paired hand pulls of 29 to 59 N, falls went from 16 to 1. The guard is off once a hold is 200 ticks in: a fall takes 300, so the hold finishes first.
2. **Reaching far on soft planted legs.** Fix: stiffer centre-of-mass feedback, sideways balance from the hips instead of the narrow foot edge, no new reach while tipping.
3. **Lean asked for by a skill but never reaching the legs.** A faucet motion tuned under this bug fell live and was retired.
4. **Feet spinning under a sideways hand load.** Fix: limit the hand (18 N on the faucet) and stop when the feet have turned 0.4 rad while the hand stands still.
5. **Capping hand force only along the push direction, as a default.** The drawer pull fell over. Now optional.
6. **A jammed arm winding up, then letting go.** Palm on the cabinet floor (hook 5 cm deep, not 14); upper arm against the torso at 100 N on the microwave door (stop at 60 degrees, end the push when the hand lags 11 cm); microwave pull (halve arm stiffness).
7. **Contact solver blow-up.** A hand flat on a cabinet panel past about 34 degrees caused a rollback and a tip. Fix: a shorter swing.
8. **Pushing a drawer that is already shut.** It only pushes itself over. Fix: try another drawer.
9. **An arm left out while walking.** After a miss it swept the kitchen and hooked handles. Fix: fold it before walking; tuck near counters.
10. **Old gravity torque still on the wire while walking.** Fix: every command states its torque. No fall is tied to it.
11. **Software replaced in mid-reach.** The new process, unaware of the raised arm, pulled it down through an open cabinet door and fell. Fix: save the hand's path and withdraw along it first.
12. **Bad stance.** One microwave stance fell; the earlier one was restored.

## What failed or cost time (do not repeat)
- Continuing a stuck push. They now end after 2 s.
- Restarting after every short telemetry fault. It now resumes; more than three is a miss.

## Old-card advice
- Right: capture point as an estimator, one fall predicate, falls settled as misses.
- Replaced: the always-on catch reflex, by the tipping guard plus learned legs.

## What was still weak at the end
- **A cause missing above: sinking into the floor.** Two K11 collapses came within 2.6 s of standing up, a K54 one right after a restart, each with 1,200 to 2,400 N on each foot (`champion_event_log.md`).
- The log assigns no cause to each of the falls in kitchens 1, 8, 9 and 11. None is blamed on the walking policy alone.
- **There is no hand force or touch sensing.** Force is estimated from joint error, so jams (6), an unyielding drawer (8) and a hooked arm (9) are recognised late.
- **It cannot see what its elbow, shoulder or back is against**, or an open door by a raised arm (11).
- The tipping guard only watches attempts, not walking.

## Refactor target
Log a cause for every fall: contacts, hand load, active rung. Build guard, force limit, safe withdrawal and restart memory before the first contact skill.

## Added from the engineers' boards
- The second fall of the unseen kitchen's second visit: the body walked into a drawer that its own dropped arm had opened.
