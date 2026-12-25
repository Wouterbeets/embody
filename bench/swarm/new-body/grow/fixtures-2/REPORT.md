# Wall cabinet, microwave door, microwave button

Status at 21:03 UTC, 24 December. Work in progress; code in `wip/` (`overhead.py` is the cabinet skill, `up/walkup.py` takes it from the floor), logs in `logs/`.

**Every number below uses the stand-in eye** (true handle place plus 2 cm of random error, worktop front plus 1 cm), on my own bench, not the judge. Kitchens 1-5 and 7-11 were tuned on. No held-out kitchen was loaded.

## Wall cabinet, version of 20:45 UTC (written 21:03 UTC)

From the floor, 90 s cap, stand-in eye, my bench. `overhead.py` 6ec12aa5, logs in `logs/frozen/`.

| Kitchens | Held |
|---|---|
| Tuned on, single door: 1, 3, 4, 8, 10 (two seeds each) | 10 of 10, in 18 to 51 s |
| Tuned on, pair of doors: 2, 5, 7, 9, 11 (two seeds each) | 9 of 10, in 31 to 64 s (kitchen 7, seed 1 missed) |
| **Never tuned on: 13-17, 19-23 (one visit each)** | **1 of 10** (kitchen 19) |

**The bar is 5 of 10 on kitchens not tuned on, so it is not met.** The setting that finished this version (`FROM`, when the second hand moves in) was chosen on the same tuning kitchens, so 19 of 20 is flattering.

Known differences in the ten new kitchens: the lower edge is 5 cm higher in 14, 16, 17 and 23; a built-in microwave sits directly under the doors in 23; a microwave stands on the worktop in 21; in 22 my saved copy starts the robot below the floor, so it never ran and says nothing about the skill. 13, 15 and 20 have ordinary heights and fail for reasons not yet understood. These ten are tuning kitchens from now on.

What brought the tuning kitchens up:
- `BACK_MAX` 0.055 to 0.03 m and sitting when a knee runs straight: leaning back against the pull locked a leg.
- `FORE`: weight up to 4 cm forward when the feet are held off by the lower cupboards. The finger had been sitting at the very edge of the door. Kitchens 3 and 8 went from 0 to all tries.
- A loop variable reused the name `turn`, so the waist stayed straight for the second door and the wrist pulled against the chest. My mistake; pairs 2 of 10 to 5 of 10.
- `FROM` 0.20 to 0.12 m: the second hand comes up behind the door earlier. Pairs 5 of 10 to 9 of 10.

What did not help: pressing harder (20, 25 N: 1 and 0 of 8), more bow or bend, standing 2.5 cm taller for the high cabinets (0 of 16).

## Wall cabinet, first version (superseded; bar: 5 of 10 from the floor)

| Kitchen | From standing, seed 3 | From standing, seed 4 | From the floor, 60 s, seed 0 | From the floor, 60 s, seed 1 |
|---|---|---|---|---|
| 1 | yes | yes | yes, 38 s | no (door 73 % open) |
| 2 | yes | yes | no (1 of 2 doors) | no (1 of 2 doors) |
| 3 | yes | yes | no | no |
| 4 | yes | yes | yes, 18 s | yes, 19 s |
| 5 | yes | yes | yes, 32 s | no |
| 7 | yes | no | no (1 of 2 doors) | no |
| 8 | not run | not run | no | no |
| 9 | yes | yes | yes, 35 s | no (1 of 2 doors) |
| 10 | yes | yes | yes, 19 s | yes, 22 s |
| 11 | yes | yes | yes, 54 s | no (1 of 2 doors) |
| Total | 9 of 9 | 8 of 9 | **6 of 10** | **2 of 10** |

From the floor that is 8 of 20 together: below the bar once both seeds count. The code changed between the standing and the floor columns, so the standing numbers belong to an earlier version. The old body's single attempt was 9 %.

Kitchen 8 has failed in every run: a microwave hangs lower beside the cabinet and the far hand cannot come up there.

### How it works
One finger of the hand on the free-edge side feels for the front of the door, goes under the lower edge, presses up with 15 N and flicks outward. The other hand's finger waits below, comes up behind the door and sweeps it wide. The side force at the end tells whether a door is there; if not it tries again.

### What was learnt going from standing to the floor
- Fingers caught under the worktop edge while the arms rose. A path with the elbows behind and wrists bent back reaches only 9 cm forward.
- The stance has to be close: 17 cm from pelvis to worktop, not 21. With 21 the finger stops 4 cm short.
- Hip height 0.72 m above the ankles works; at 0.74 the legs run straight and it tips (0 of 4), at 0.70 it does not reach.
- The upper arm must not go further back than 2.85 rad or it jams overhead.
- A waiting hand held by joint angles hooked an oven handle; it now waits at a place in the room.

### What still fails (seed 1)
Near hand misses the door as it swings (13 times in 10 kitchens), tipping while pulling (10), falls (3).

## Microwave door and button
Moved to a thread of its own; my measurements are in `microwave/NOTES.md`. No door opened.

## Seal
I did not fetch or read the science branch, `swarm/loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/`, and downloaded no G1 policies or motion data.
