# Wall cabinet: OpenCabinet

Written 25 December, 08:04 UTC. State of the judged round: 2 of 31 kitchens judged, the rest still running.

## Where it stands

| Check | Result |
|---|---|
| **The bar: 5 of 10 kitchens never seen before, from the floor** (stand-in eye, my bench, two rounds, see below) | **4 of 10. Not met** |
| Judge, real eye, senses tactile, lidar, wrist, one 90 s visit per free kitchen, seed 777 | **2 of 2** held |
| Old body, for comparison | 9 % |

The judged round is not a clean score. I had run all of these kitchens except 22 before, and tuned in most; of 22 I had seen pictures. A fair number needs kitchens nobody has practised in: the final comparison gives it.

## The files

`body/` holds what was handed over: `cabinet.py`, `works.py` (nav-tasks' live folder of 25 December, 07:45 UTC, plus my lines), `works.patch` (my lines only) and `test_cabinet.py`.

Quick test, under a second, exit code 0 is a pass: `PYTHONPATH=$BODY python -m pytest -q test_cabinet.py`

Cases for `cases.json`: `[1, 777, "OpenCabinet", 90]`, `[2, 777, "OpenCabinet", 90]` (a pair of doors), `[19, 777, "OpenCabinet", 90]` (tips once, then has to take a half-open door round).

## How it works

1. **Look.** Marks made while getting up are forgotten. The first view needs 5 votes, about a second.
2. **Choose the door.** Two handles 3.5 to 14 cm apart at one height are a pair, the right door goes first. One handle alone is a single door, hinged on the far side from its handle. A single handle within 12 cm of the line the robot was laid down on is taken for one of a pair.
3. **Open it.** The far hand feels for the front, goes under the lower edge, presses up with 15 N and flicks the door out. The near hand's finger comes up behind it and sweeps it round to 1.78 rad. What the door does to that finger (over 2.5 N on average) says whether a door was there.
4. **Second door:** arms home, stand before the other one, the same again.
5. **After a miss** the next try changes: within one stance the near hand enters from the front if it swept through air; from a new stance, the near hand first tries to take round a door that may stand half open.

Each step has a promise that is checked (`PHASES` in `cabinet.py`), and each miss is one `work.miss` line with the numbers.

## Judge, real eye, version as handed over

| Kitchen | Held after | Falls | Misses on the way |
|---|---|---|---|
| 1 | not run yet | | |
| 2 | 41 s | 0 |  |
| 3 | not run yet | | |
| 4 | not run yet | | |
| 5 | not run yet | | |
| 7 | 43 s | 0 |  |
| 8 | not run yet | | |
| 9 | not run yet | | |
| 10 | not run yet | | |
| 11 | not run yet | | |
| 13 | not run yet | | |
| 14 | not run yet | | |
| 16 | not run yet | | |
| 19 | not run yet | | |
| 20 | not run yet | | |
| 22 | not run yet | | |
| 25 | not run yet | | |
| 26 | not run yet | | |
| 28 | not run yet | | |
| 31 | not run yet | | |
| 32 | not run yet | | |
| 34 | not run yet | | |
| 37 | not run yet | | |
| 38 | not run yet | | |
| 40 | not run yet | | |
| 43 | not run yet | | |
| 44 | not run yet | | |
| 46 | not run yet | | |
| 49 | not run yet | | |
| 50 | not run yet | | |
| 52 | not run yet | | |

Logs: `logs/judge-final/`. Kitchens 2 and 7 ran on the version before, which differs in one number: two handles had to be 4.5 cm apart to count as a pair, now 3.5.

## New kitchens, stand-in eye (true handle place plus 2 cm of random error), my bench

| Round | Kitchens | Held |
|---|---|---|
| 24 December, 20:45 UTC version, 90 s | 13-17, 19-23 | 1 of 10 |
| Later version, 180 s | 25, 26, 28, 31, 32 | 1 of 5 |
| Later version, 75 s | 34, 37, 38, 40, 43 | 3 of 5 |
| Same version, 90 s | 44, 46, 49, 50, 52 | 1 of 5 |

The 4 of 10 above are the last two rounds. All free kitchens were used up by then, so later versions have no clean score. The version after them held 18 of 30 on kitchens it had all seen.

## What the real eye and the judge brought to light

- **The skill stalled after the first door.** The frame waited for "arms home" when they were home already; a bet cannot be opened on something already true. Repaired in `works.py`, for every skill.
- **The first look was 6 to 9 cm off** in kitchens 7 and 8, from marks made while getting up. Looking again from close up does not help: from there the handle is out of the picture.
- **The line the robot is laid down on is not always the middle of the cabinet:** 7 is 9 cm off, 49 10 cm, 14, 20 and 22 about half a metre. After other tasks it can be off anywhere, as in kitchen 2 of the eight-task visit.
- **A fall can shift the believed floor by 47 cm** (kitchen 5). Reported; mended by nav-tasks in `where.py`.
- **Stepping back after tipping** put the finger 3 to 4 cm short of the edge.
- **A door left half open** made later tries feel the cabinet frame instead of the door.

## What did not help

Hooking round the free edge; pressing harder (20, 25 N); standing taller for high cabinets; a hand kept close to the chest; entering from the front as the first way; four tries from one stance (42 of 43 doors that opened did so on the first or second).

## Not solved

- Big machines right under the doors (13, 38, 49), high doors (14, 16), a microwave beside the free edge (28): the hand cannot come up where it must.
- Tipping while the arms rise or the far hand feels for the door.

## Exam kitchens

Kitchens 15, 17, 21 and 23 are closed to practice since 24 December, 21:04 UTC. Before that I had used them: one visit each in the round of 20:45 UTC, traces of the failures in all four, pictures of 17, 21 and 23, and 17 also in a trial of a taller stance (two seeds). That trial failed and its setting was dropped; no setting was chosen on these four. What I saw of them (lower edge 5 cm higher in 17 and 23, a built-in microwave under the doors in 23, one on the worktop in 21) is general knowledge that I cannot unlearn. None was loaded after the rule. The ten held-out kitchens were never loaded.

## Notes on the bench

- My saved scene of kitchen 22 starts the robot below the floor, so my bench never tested it. The judge does.
- In kitchen 44 a loose joint of the scene itself (`door_obj_joint0`) spins up to 265 rad/s and can freeze the simulation; it does so without the skill.
- Judged visits need 5.4 GB each with the wrist cameras; three at a time run out of memory.

## Seal

I did not fetch or read the science branch, `swarm/loop/`, `kitchen-setup/`, `sensors/hands/` or `sensors/wrist/`, and downloaded no G1 policies or motion data. Nothing was pushed to GitHub.
