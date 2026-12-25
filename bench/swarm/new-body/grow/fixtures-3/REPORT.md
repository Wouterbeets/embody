# fixtures-3: the sink's lever and the coffee button

**Real eye (weights of 20:30), scoring runner, ten kitchens never tuned on for these skills and picked before any of them ran:
faucet 8 of 10, coffee 9 of 10, falls 0.** One visit each, seed 777, cap 45 s, from the floor until success held for 500 ticks.

| Kitchen | 25 | 26 | 28 | 31 | 32 | 34 | 37 | 38 | 43 | 44 |
|---|---|---|---|---|---|---|---|---|---|---|
| Faucet | 12.7 s | 13.0 s | missed (45 s) | 11.5 s | 12.6 s | 10.6 s | missed (45 s) | 12.7 s | 12.1 s | 17.9 s |
| Coffee | 11.0 s | 33.5 s | missed (45 s) | 22.7 s | 13.4 s | 16.6 s | 9.6 s | 10.9 s | 13.6 s | 10.2 s |

- Faucet 28: the finger is stopped by the pillar and the lever in turn and gets in only as time runs out. Faucet 37: every sweep went through air, so the place was wrong.
- Coffee 28: a flaw in `Works.spot`. On the way it only accepts sightings within 6 cm of the first place, which had 6 votes; the place it ignored reached 70. Not mended: a mend must be checked on other kitchens than these.
- `faucet.py` was the same in all ten. Kitchen 25 ran with an older order of looking around in `works.py`, 26 with the final `coffee.py`; 28 to 44 with the body between. All coffee visits used `v3/`.
- `v3/` is the version to use: copy its files over `grow/nav-tasks/body/` of 20:52.

Practice kitchens, same eye and runner: faucet held in 1, 2, 3, 4, 5, 7, 9 and 10 on bodies that changed in between; 14 missed 4 times (one fall), 15 twice, 8 never ran to its end. Coffee held in 1 to 5 and 7 to 11, after losses in 1, 8, 10 and 11 that led to changes; 11 with one fall. Repeat of 11 with `v3/`: 16.8 s.
Every visit, also the lost and cut-off ones, is in `receipts/all-runner-visits.json`; `practised` says which kitchens were tuned on.

Times are UTC on 24 Dec 2026. Opus 5.6, 4 CPU cores, no GPU. The seal was kept: no old body, no G1 policies or motion data, no held-out kitchen.

"Stand-in eye" is the true place with a random error added. "Real eye" is `grow/eye/` (weights of 20:30) on the head camera and lidar.
"Frozen" is a kitchen exported to plain MuJoCo. "Runner" is the scoring runner, `visit_senses.py --senses lidar`.
Every visit starts on the floor and counts only when success held for 500 ticks.

| Clock | Milestone |
|---|---|
| 16:45 | Start, from the skills of `grow/fixtures/` |
| 17:02 | Faucet as handed over: 1 of 10 in 24 s, 7 falls (stand-in eye, frozen, kitchens 1-5 and 7-11) |
| 17:27 | Faucet regrown: 7 of 10 in kitchens 13-17 and 19-23 before anything was tuned on them, 1 fall (stand-in eye, frozen, 40 s) |
| 17:45 | 14 of 16, no falls, median 14 s (stand-in eye, frozen, 45 s; by now practised in all of these kitchens). Missed: 13 and 14 |
| 20:28 | The lidar never reached the eye in the runner (wrong path inside the jail). Fixed in `retina.py`, `_map()` |
| 20:33 | **Faucet holds in the runner with the real eye**: kitchens 2 and 4, first try, 11.6 and 12.6 s. Version `v1/` |
| 21:06 | Coffee kitchen 1 lost: the target jumped to a false button 20 cm away while walking. The skill now keeps to the place it chose |
| 21:16 | Coffee holds in 1, 2 and 3 (real eye, runner). Version `v2/` |
| 21:20 | Coffee 8 lost on the floor: the get-up network never stood up. `getup_b` now takes turns with it, every 3 s |
| 21:24 | Coffee 10 and 11 lost: three button-like places in 10, nothing seen in 11. The skill now presses each place in turn, and the robot steps closer when it sees nothing |
| 21:28 | Coffee holds in 10 and 11, with one fall in 11 |
| 21:41 | The skill looks after its first press. Version `v3/` |
| 21:46 | **Faucet: 8 of 10 untuned kitchens** (real eye, runner) |
| 21:55 | **Coffee: 9 of 10 untuned kitchens** (real eye, runner) |

## Tuned where

- **Faucet, now exam kitchens 15, 17, 21 and 23:** force, ramp, height, retries and the way in were tuned with the stand-in eye in frozen kitchens 13 to 17 and 19 to 23, these four included. 15 was also visited with the real eye in the runner (three bodies, never held), and is part of the lever height figure. All of this was before the new kitchen rule reached this thread at 21:04; a visit to 15 that was running then was stopped.
- **Coffee, exam kitchens:** the skill never ran in one. The frozen files of 15, 17, 21 and 23 were made, and the robot's starting place in them was read.
- **Held-out kitchens:** none loaded.
- Kitchen 40 was used to study the faucet's miss from 21:28 on.

## The fall in coffee kitchen 11

The finger touched the machine beside the button and MuJoCo returned a state that is not valid for one tick. The runner's rescue is made for a robot that lies down: after three bad ticks it sets the pelvis to at most 0.55 m. Here the robot stood at 0.74 m, so its legs went 16 cm into the floor and it was thrown. The same happens in the frozen kitchen (2 of 16 seeds, 8 invalid ticks each). The fall counts. Looking after the first press removes needless presses, and 0 of the same 16 seeds were kicked afterwards. That is less exposure, not a cure.

## What brought nothing

For short levers close beside a pillar and a spout (14, 28, 40), where the finger has about 6 mm to either side:
- first heights 16, 20, 26, 30 and 36 mm instead of 42; levelling the finger before the push; a spring that follows the lever
- more trunk pitch, more lean of the hips
- lining the finger up before it goes in (0 of 4 against 1 of 4 in kitchen 40)
- pointing the fingers further away from the spout, 0.40 rad instead of 0.25 (0 of 4)
- starting with the one-finger way for low spouts (1 of 6 in 14 and 40, two falls)

Next idea, not tried: a thinner tool than two stacked fingers, or the knuckle from above.

## Known limits

- The lever is taken 15 mm lower than the eye says (`up=-0.015`), from nine kitchens. The eye's own bench shows no such bias, so check it again with new weights.
- Benches of coffee kitchen 1 from the stance start inside the wall on the left. They say nothing; the visit from the floor holds.
- The drawers were not run with this `works.py`.

## Test

`MUJOCO_GL=egl SNAP=/some/cache python test/test_skill.py BODY faucet|coffee` runs one skill alone from its stance, about 25 s once the kitchens are frozen (1 to 2 minutes each, 0.5 GB). `--known` runs the saved failures in `test/skill_cases.json`.

## With version 3 of the eye (25 December, 03:12 to 03:20)

All numbers above are for eye version 2 (weights of 20:30). The same final body with version 3, one visit each in practice kitchens that had held with version 2:

| Visit | Eye version 2 | Eye version 3 |
|---|---|---|
| Faucet 2 | 11.6 s | 11.8 s |
| Faucet 4 | 12.6 s | 11.3 s |
| Faucet 7 | 12.2 s | 10.7 s |
| Faucet 9 | 11.0 s | **missed (45 s)** |
| Coffee 3 | 12.0 s | 16.0 s |
| Coffee 10 | 18.4 s | 19.6 s |

The version 2 visits ran on earlier bodies. In faucet 9, version 3 placed the lever 39 mm too close at the stance, against 24 mm with version 2. The skill reaches 45 mm behind the place given (`DEEP`), so the finger had about 5 mm of lever left, and it slipped off. `up=-0.015` is still needed. **Use version 2 until the depth is mended**, or reach deeper and check that again.

### The same with the repaired distance (`eye.py` of 03:38), 03:40 to 04:00

Faucet, one visit each, no falls. Only the lever's place changed in the eye, so coffee was not repeated.

| Kitchen | Eye version 2 | Repaired, `up=0` | Repaired, `up=-0.015`, `sure=0.12` |
|---|---|---|---|
| 2 | 11.6 s | 22.3 s | 13.0 s |
| 4 | 12.6 s | 15.7 s | 12.2 s |
| 7 | 12.2 s | 16.5 s | 35.9 s |
| 9 | 11.0 s | 15.6 s | 20.6 s |

- It holds in 9 again. It is not faster than version 2 in any setting, and one visit per kitchen cannot say which setting is better.
- Height at the stance, before any correction: 20 mm too high in 4, 19 in 9, 7 and 25 in the two visits to 7, and 3 and 11 too low in 2. So one fixed correction does not fit all.
- Depth at the stance: right within 7 mm in 4 and 9. In 7 it was 55 mm too far in one visit and 50 mm too close in the other, in 2 it was 36 and 47 mm too far.
- `sure`: the lever's doubt now starts at 8 to 11 cm. With the old limit of 8 cm the robot stood waiting in kitchen 2 until tick 4,500.
- **Version 2 stays the measured choice.** The repair was withdrawn by its maker at 06:28 (in recorded walks it made the depth worse in 2, 4 and 7), so the `works.py` and `retina.py` made for it are removed. Use `v3/`.
- The first four starts of the last column crashed at once on a mistake of mine in `works.py`; they were repeated after the mend and are not counted.
