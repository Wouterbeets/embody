# Q27: a walking test that is hard again

**Version 5 is ready to start.** Version 4's champion scores 0.42 of 1 on it, against 0.95 on version 4. Part of that is the new pace: at 3.5 m/s its version 4 walk would be worth 0.67. The new ground, delays and troubles cost it another 38%.
Bodies that don't walk get nothing.

## Baselines, 160 practice trials (40 for the last four)

| Body | Score | Weak knee | Shove | Payload | Ice | Tilted sensor | New firmware | Two at once | Strange | Falls | Slide | Effort |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Version 4's champion**, tuned planner (`78a31f52`) | **0.418** | .357 | .466 | .408 | .385 | .512 | .458 | .375 | .385 | 1.5 | 0.25 | 0.15 |
| the same planner midway through its search | 0.426 | .327 | .438 | .377 | .477 | .497 | .461 | .434 | .401 | 1.5 | 0.33 | 0.16 |
| Q19's candidate, a rhythm with a predictor | 0.332 | .362 | .408 | .288 | .174 | .468 | .370 | .336 | .250 | 3.5 | 0.46 | **0.24** |
| the planner untuned | 0.274 | .290 | .288 | .234 | .289 | .282 | .287 | .272 | .252 | 1.9 | 0.22 | 0.12 |
| Q12's rhythm | 0.025 | .003 | .082 | .006 | .018 | .037 | .013 | .019 | .020 | 11.3 | **0.75** | **0.42** |
| Q11's sliding walker | 0.083 | .119 | .247 | .044 | .081 | .040 | .080 | .045 | .012 | 8.3 | **0.74** | **0.40** |
| Q11's skater | 0.001 | | | | | | | | | 9.8 | **1.29** | **0.50** |
| limp; standing still | 0.000 | | | | | | | | | 15; 2.3 | 0.0 | 0.0 |

Bold guards are above their ceiling (slide 0.48, effort 0.20). The sliding walker missed the plan's line of 0.05, because it does walk now and then; its best trial got 0.68. Its slide keeps it out of any exam.

**What costs the champion most is slope:** 0.60 below 1 degree, 0.41 from 1 to 4, 0.29 above 4. An edge costs it 0.09. Bumps and delays cost it little; delays above 12 ms halve Q19's candidate.

## What is in it

- **Ground** (`ground.py`): a height field with slopes up to 8 degrees, bumps up to 3 cm, and an edge of 5 cm on half of the routes. The draw is squared, so half of the trials stay below 2 degrees. Drawn evenly it took 57% from the untuned planner; now 44%, on 24 trials without troubles or changing delays.
- **`z` in the telemetry** is the height above the place where a foot last touched the floor. A robot can work that out from its own leg, and the absolute height would mean nothing on a hill. On level ground nothing changed.
- **Delays:** motors 0 to 10 ms, readings 0 to 8 ms old plus 2 ms that come and go. No older reading ever follows a newer one.
- **`two_at_once`:** two of the six known troubles, the second 4 to 8 s after the first. All 15 pairs occur.
- **`strange`:** a bag on one side of the trunk, readings that stutter, a joint that has run dry. Three more are drawn only for seeds of 1,000,000 and up, in half of the strange trials.
- **Eight families, not the brief's seven:** the six old ones stay because families only accumulate.

With level ground, version 4's delays and its pace, three trials come out as version 4's to the last digit. 22 tests, about 70 s; each trouble is read off contacts, forces, torques or readings in a running world.

## Keeping the closed list closed

The three are in `kit/robo12rough/unlisted.py` and `tests/test_unlisted.py`, both behind a warning. The code is public, so this is an agreement, not a lock. The track file says so. Three things for whoever starts the track:

1. Add to WORKER.md: *Don't read `unlisted.py` or `test_unlisted.py`, don't play seeds of 1,000,000 or more, and don't open an exam's trials or logs.* Logs don't name a trouble, but they show it.
2. Apply `proposal/judge-mark.patch` to `loop.py`. Without it the mark on such trials is dropped. With it, it stands in the exam's trial records. The rule and its fingerprint don't change.
3. I know the three, so I shouldn't build bodies for this track.

## How many trials

| Pair | Spread of one paired trial | Trials to see +0.02 (80% power, bar 0.05) |
|---|---|---|
| two stages of one planner | 0.144 | 320 |
| planner, untuned and tuned | 0.149 | 350 |
| planner and rhythm | 0.22 | 770 |

The track file asks for 160 trials, which see about +0.03 between relatives and +0.045 between strangers, a minimum gain of 0.03 and a replay of 320. An exam takes about 30 minutes on 4 cores, a winner's replay an hour. When gains get small, raise `trials_per_family` to 40.

## To start it

Copy `kit/robo12rough/` into the kit and both test files into `tests/`. Suggested champion 0: version 4's champion, `78a31f52640d3ddb`. The track is not started.

## Limits

- **Contacts on the height field are not the plane's.** The engine's default solver drops the heel of a tilted foot; the older one, chosen here, doesn't. On a level field the planner scores 0.763, on the plane 0.768, but slides 0.23 instead of 0.16. Compare slides within version 5 only.
- An edge rises over one cell, 8 cm, so it is a steep kerb, not a vertical one.
- A body that crashes in an unlisted trial scores zero without the mark.
- Sizes are chosen so that walkers lose something, not measured on real ground or robots.
- **Change first if it gets full:** the squared draw in `ground.py`, then `SLOPE`. **Leave alone:** `CELL`; at 5 cm feet hit the engine's limit of 50 contacts.
