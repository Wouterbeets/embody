# Wall cabinet: OpenCabinet

Written 25 December, 09:02 UTC. **Stopped on request; the judged round is partial.**

## Where it stands

| Check | Result |
|---|---|
| **The bar: 5 of 10 kitchens never seen before, from the floor** (stand-in eye, my bench) | **4 of 10. Not met** |
| Judge, real eye, up to 90 s, over several versions of the code: free kitchens held at least once | **18** of 31 (1, 2, 3, 5, 7, 8, 9, 10, 11, 19, 25, 26, 31, 32, 34, 40, 43, 46) |
| Same, missed in every visit | 13, 20, 28 |
| Same, never judged to the end | 4, 14, 16, 22, 37, 38, 44, 49, 50, 52 |
| Judge, newest version (`cabinet.py` as in `body/`) | 13 missed in 90 s; 40 held in 21 s; 46 held in 66 s |
| Old body, for comparison | 9 % |

The 18 is not a success rate: the code changed between visits, most kitchens were tuned in, and a kitchen counts if any one visit held. **No version was judged on all kitchens.** A fair number needs kitchens nobody has practised in.

## Next step

1. Judge the newest version on all 31 free kitchens (`wip/queue.sh`, two at a time, about three hours). So far: 40 and 46 held, 13 missed.
2. If nothing that held before is lost, merge `cabinet.py` into the body. nav-tasks' live folder has the version before it.
3. Then the exam kitchens, once.
4. Best known lead: with the pelvis more than about 44 cm from the door front, the near hand does not reach in behind the door (50, on my bench).

## The files

`body/` holds what was handed over: `cabinet.py`, `works.py` (nav-tasks' live folder of 25 December, 07:45 UTC, plus my lines), `works.patch` (my lines only) and `test_cabinet.py`.

Quick test, under a second, exit code 0 is a pass: `PYTHONPATH=$BODY python -m pytest -q test_cabinet.py`

Cases for `cases.json`: `[1, 777, "OpenCabinet", 90]`, `[2, 777, "OpenCabinet", 90]` (a pair of doors), `[19, 777, "OpenCabinet", 90]` (tips once, then has to take a half-open door round).

## How it works

1. **Look.** Marks made while getting up are forgotten. The first view needs 5 votes, about a second.
2. **Choose the door.** Two handles 3.5 to 14 cm apart at one height are a pair, the right door goes first. One handle alone is a single door, hinged on the far side from its handle. A single handle within 12 cm of the line the robot was laid down on is taken for one of a pair.
3. **Open it.** The far hand feels for the front, goes under the lower edge, presses up with 15 N and flicks the door out. The near hand's finger comes up behind it, sweeps it round and pushes on until the door stands against its stop. What the door does to that finger (over 2.5 N on average) says whether a door was there.
4. **Second door:** arms home, stand before the other one, the same again.
5. **After a miss** the next try changes: within one stance the near hand enters from the front if it swept through air; from a new stance, the near hand first tries to take round a door that may stand half open.

Each step has a promise that is checked (`PHASES` in `cabinet.py`), and each miss is one `work.miss` line with the numbers.

## Judge, real eye: every visit

Seed 777, one visit each. "Stopped" means I ended it early, it ran out of memory, or the time cap was short: it says nothing about the skill. Versions are in time order; body hashes are in the receipts.

| Kitchen | Version | Held after | Falls | Judged for |
|---|---|---|---|---|
| 1 | first | 19 s | 0 | 19 s |
| 2 | first | stopped | 0 | 40 s |
| 2 | d | 43 s | 0 | 43 s |
| 2 | pair test | stopped | 0 | 9 s |
| 2 | N | 41 s | 0 | 41 s |
| 3 | e | 23 s | 0 | 23 s |
| 5 | e | stopped | 4 | 70 s |
| 5 | pair test | stopped | 0 | 20 s |
| 5 | L | 43 s | 0 | 43 s |
| 7 | e | stopped | 0 | 60 s |
| 7 | pair test | stopped | 1 | 60 s |
| 7 | L | stopped | 0 | 30 s |
| 7 | N | 43 s | 0 | 43 s |
| 8 | first | stopped | 0 | 45 s |
| 8 | first | stopped | 0 | 45 s |
| 8 | d | stopped | 0 | 60 s |
| 8 | e | 48 s | 0 | 48 s |
| 8 | pair test | 49 s | 1 | 49 s |
| 8 | O | 22 s | 0 | 22 s |
| 9 | first | stopped | 0 | 40 s |
| 9 | c | 45 s | 0 | 45 s |
| 10 | e | 22 s | 1 | 22 s |
| 11 | L | 42 s | 0 | 42 s |
| 13 | O | stopped | 0 | 30 s |
| 13 | P | missed | 0 | 90 s |
| 19 | L | missed | 0 | 90 s |
| 19 | M | 61 s | 0 | 61 s |
| 20 | L | stopped | 1 | 70 s |
| 20 | O | missed | 1 | 90 s |
| 25 | e | 45 s | 0 | 45 s |
| 26 | first | stopped | 0 | 60 s |
| 26 | c | 40 s | 0 | 40 s |
| 28 | e | missed | 1 | 90 s |
| 31 | e | 42 s | 0 | 42 s |
| 32 | e | 53 s | 0 | 53 s |
| 34 | first | stopped | 0 | 40 s |
| 34 | c | 43 s | 0 | 43 s |
| 40 | O | missed | 0 | 90 s |
| 40 | P | 21 s | 0 | 21 s |
| 43 | d | 18 s | 0 | 18 s |
| 46 | O | stopped | 0 | 50 s |
| 46 | P | 66 s | 0 | 66 s |

Senses: up to version e lidar and imu (the first visits to 1 and 2 with all four); from L on tactile, lidar and wrist, as in the final comparison. Logs: `logs/judge/`. What changed:

- **first**: ported to the merged body. **c, d**: the stall after the first door repaired. **e**: a fresh look after two tries instead of four.
- **L**: moved to nav-tasks' live body; longer first look, pairs recognised by two handles, no stepping back after tipping. **M, N**: a half-open door is taken round first on a retry. **O**: handles 3.5 cm apart may be a pair.
- **P (newest)**: the finger pushes on until the door meets its stop; less drag is enough for a door that stood half open.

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
- **Doors wider than the assumed 45 cm** stopped at 87 % (kitchen 40; 90 % is needed). The finger now goes on until the door resists with 9 N. On my bench 40 went from missed to held in 23 s; 3, 5 and 34 still held (one seed each).
- **A door left half open** made later tries feel the cabinet frame instead of the door.

## What did not help

Hooking round the free edge; pressing harder (20, 25 N); standing taller for high cabinets; a hand kept close to the chest; entering from the front as the first way; four tries from one stance (42 of 43 doors that opened did so on the first or second).

## Not solved

- Pair in a corner where the right door stops half way (20), cause unknown.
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
