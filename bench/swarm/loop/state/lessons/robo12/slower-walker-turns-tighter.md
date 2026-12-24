---
track: robo12
claim: Walking 0.2 to 0.3 m/s slower lets the steered walker turn at 0.8 rad/s without extra falls, and that ends the circling
status: practice
evidence: a 0.3 m/s offset alone cut falls from 2.4 to 1.0 per trial (40 trials); raising the turn from 0.5 to 0.8 rad/s then raised the first score from 0.66 to 0.75 (30 trials)
breaks: at full speed or with no more than 0.1 m/s of slowing, falls rise again (0.67 per trial against 0.12, 24 trials without sensor faults); at 1.2 rad/s payload falls return
---
Turning radius is speed over turning rate: 1.6/0.5 is 3.2 m, 1.4/0.8 is under 2 m. Waypoints must be passed within 1 m, so the wide circle never
closed on a missed one. The slowing is a constant added to the forward speed the gait sees. A geometric escape from circles (walk straight until
the waypoint is outside the turning circle) helped a little at 0.5 rad/s and nothing at 0.8, so tuning the radius made it unnecessary.
