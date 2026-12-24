# Wall cabinet, microwave door, microwave button

Status at 16:49 UTC, 24 December. Work in progress; code in `wip/` (`overhead.py` is the cabinet skill, `up/walkup.py` takes it from the floor), logs in `logs/`.

**Every number below uses the stand-in eye** (true handle place plus 2 cm of random error, worktop front plus 1 cm), on my own bench, not the judge. Kitchens 1-5 and 7-11 were tuned on, so these are not fresh-kitchen results. No held-out kitchen was loaded.

## Wall cabinet (bar: 5 of 10 from the floor)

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
Not started. They come next, ahead of more cabinet work, because the final comparison runs them first.

## Seal
I did not fetch or read the science branch, `swarm/loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/`, and downloaded no G1 policies or motion data.
