# walk-c: walking from an off-policy learner

Finished 16:56 UTC, 2026-12-24 (started 11:51). **Bar met.** `bench_loco.py` from the floor, with body-v1's getup in front: getup 12/12, counter 8/8, **push 8/8, walk 9/9**, no invalid ticks.

## Against walk-a (plain PPO, body-v1)

| | walk-c | walk-a |
|---|---|---|
| Bench shoves / walks | 8/8, 9/9 | 8/8, 9/9 |
| Mean walk error in the bench | 0.025 | 0.030 |
| 600 N, random direction, standing | **100/100** | 89/100 |
| 600 N, random direction, walking | 66/100 | 69/100 |
| Decisions used | 35.0 M | 42.5 M (reported by its thread) |
| Training minutes, 4 cores | 194 | **72** (reported) |

The shove rows are the same 200 shoves for both (`trainer/bench_stand.py --first 1000 --extra 200`), never used to pick a version. Standing: 11 shoves only walk-c survived, 0 only walk-a, a real difference. Walking: 13 against 16, no difference. Each walker ran behind the same getup and started standing.

So: fewer decisions, more minutes. Each decision costs learning time here, and PPO was quicker by the clock.

## What it is

81 inputs, layers 512, 256, 128, 21 outputs at 50 Hz (legs, waist, shoulder pitch and roll, elbow). Factory gains. The mean tick costs 0.03 ms; p99 is at most 0.61 ms.

- **The gait clock starts itself.** It runs for a command, and for one second after an unasked drift over 0.35 m/s, first swinging the foot on the side the body is falling to. Standing therefore needs no separate catch reflex.
- **A slow speed trim outside the network** (`Walk.trim`). The network keeps a steady error of about 5 cm/s. The trim integrates it away, limited to 0.15. On the 20 M version, bench walks went from 8/9 to 9/9 with it.

## Progress of the saved versions

All scored from standing with the final `walk.py`, trim included, on the 8 bench shoves, the 9 walks, and 20 + 20 random 600 N shoves.

| Minute | Bench push | Walk | 600 N standing | 600 N walking |
|---:|---|---|---|---|
| 10 | 2/8 | 0/9 | 0/20 | 2/20 |
| 40 | 5/8 | 8/9 | 1/20 | 0/20 |
| 60 | 6/8 | 9/9 | 11/20 | 4/20 |
| 90 | 6/8 | 9/9 | 13/20 | 4/20 |
| 110 | 7/8 | 9/9 | 15/20 | 6/20 |
| 130 | 8/8 | 9/9 | 19/20 | 5/20 |
| 150 | 8/8 | 9/9 | 20/20 | 7/20 |

The old bar (over 6/8 and 9/9) was passed at about 20 M decisions and 110 minutes.

## What went wrong on the way

- Turning was ignored at first, as in the old body. A second, wider reward for turning fixed it.
- The first good-looking version trembled at rest: 0.34 rad/s mean joint speed against walk-a's 0.01. The bench does not see this. 18 minutes with a cost on motion at rest brought it to 0.003, with no loss on shoves.
- Shoves drawn from 0.25 of the level upward taught too little at the hard end. From 0.45 upward, with the cap raised to 820 N and an hour more training, standing went from 36/50 to 50/50. The three changes were not separated.
- Rig note: the batch's foot sensors use `mjOBJ_BODY`, which reports the foot's centre of mass, not the ankle frame. Orientation needs `mjOBJ_XBODY`.

## Limits

- A third of 600 N shoves while walking still fell it.
- It creeps about 3 cm in 20 s at rest (walk-a: 3 to 4 cm).
- Velocity and height are the state's own pelvis values. Training noise on them was small (3 cm/s), and drift was not tested.
- Arms owned by someone else, crouching, trips and furniture were not trained or tested.
- One training seed. Restarted by hand between stages, so it isn't reproducible with one command; each stage's environment and log is in `trainer/stages/`.

## Sealed

No science branch, kitchen folders, old policies or motion data were read. I read the FastSAC paper's settings (no weights) and ran walk-a only as a finished body, for the comparison.

## Next

Train shoves during walking more often, and arms moved from outside at 1.5 rad/s, before giving this walker to the manipulation skills.
