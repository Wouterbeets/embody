# Board

Rebuilt 2026-12-24T12:13:39Z from the records by `loop.py board`. Don't edit it by hand.

## g1-floor

43-motor G1 on a bare floor: get up from a random lying pose in 7 s, then follow five random walking commands. Families change what the controller is never told: a shove, 4 to 9 kg on the torso, a slippery floor, one weak leg.

**Champion:** reign 0, `37c1020016a4f3f7`, the kitchen champion's own get-up and walking networks

Practice runs: 4. Best five, on practice trials only:

- 0.875 `37c10200` champion reference
- 0.869 `37c10200` champion, 6 per family
- 0.857 `1123e4c8` integral trim on the velocity command
- 0.845 `a02bdd58` command slew limits restored

## robo12

bench/robo's 12-motor walker following its route for 40 s, one unannounced fault per family. Half the score is time upright, half is progress along the route.

**Champion:** reign 0, `06ce0d7573303047`, bench/robo's hand-tuned reference walker

| Exam | Candidate | Champion score | Candidate score | Gain | Verdict |
|---|---|---:|---:|---|---|
| 001 | steer by rotating the walker's frame, 0.5 rad/s | 0.439 | 0.596 | +0.157 (p 0.0001, bar 0.0500) | rejected: guard falls rose by 0.6528 (limit 0.5) |

Practice runs: 2. Best five, on practice trials only:

- 0.558 `06e323f1` steer by rotating the walker's frame, 0.5 rad/s
- 0.428 `06ce0d75` champion reference

## Lessons

| Track | Status | Claim | Breaks when |
|---|---|---|---|
| all | inherited | Look again late in a reach | with 0.30 s of camera delay it is worse than no look, and it stops paying when body errors fall below about 0.6 of those assumed |
| all | inherited | The model belongs in the slow loop: it writes the reflex, it does not drive | in a single stationary task with no surprises, a plain agent did as well or better (pendulum ladder: 7 links against 5) |
| all | inherited | Two ideas that each work can lose together | when the ideas touch different parts of the body and different moments |
| all | inherited | Judge on trials drawn after the body is sealed | when the world itself is wrong: fresh seeds repeat its mistakes |
| all | inherited | Take numbers from receipts, not from summaries | when the receipt itself is written by the body being judged |
| all | inherited | A fresh body grown from prose notes can beat the patched one it came from | never compared with patching under equal budgets, so it may be the second attempt that helped: that is Q03 |
| all | inherited | Compare with the strongest simple rival, not with the weakest champion | when no rival exists yet: then say the gain is against a weak baseline |
| g1-floor | practice | The kitchen champion's get-up and walking networks run on the Menagerie G1 and a bare floor without any change | on slippery floors: 0.80, and most of the falls |
| g1-floor | refuted | Limiting how fast velocity commands may change makes command following worse | nowhere it was tried; the kitchen may still want it, since there the commands come from a planner |
| g1-floor | refuted | Adding an integral correction to the velocity command makes it worse | it helped the weak leg by 0.01, so a correction that switches off when feet slide might pay |
| g1-floor | practice | Slowing down when loaded feet slide halves the falls but does not raise the score | a trial where the robot lies helpless for most of the time scored 0.04 unbraked and 0.27 braked, so the mean hides rescues |
| robo12 | practice | A walker that only knows one direction can be steered by rotating the frame it sees | turning faster than 0.5 rad/s at 1.6 m/s: more falls. Slower than 0.3: it misses waypoints |
| robo12 | practice | Making the steered walker believe it is 0.3 m/s faster than it is slows it down and removes most falls at the same score | correcting in proportion to speed above 1.3 m/s, at gain 1.0, makes it fall all the time (76 falls), because it fights the gait's own rhythm |
| robo12 | confirmed | The first robo12 score pays a body for standing still | under the replacement score, uptime times progress, standing earns nothing |
| robo12 | refuted | Steering at full speed follows the route much better but falls more | practice did not warn of it: on 12 practice trials falls had gone down by 0.17 |
| robo12 | practice | An unknown telemetry format makes the reference walker go limp for the rest of the trial | never: it has no reader for formats 2 and 3 |
