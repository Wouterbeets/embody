# nav-tasks: the body's frame, navigation and the task layer

Grown from the kit's notes, rig and blank body only. Times are UTC, 24 Dec 2026. 4 CPU cores, no GPU.

**Both bars are met.** With body version 1's getup and walk plugged in, the counter-to-sink task was held in **10 of 10 kitchens never run before** (seeds 70-79), from lying on the floor to the 500-tick hold, median 14.8 s, no falls. The empty body runs all of `bench_loco.py` without an error and survives three cuts in mid-motion.

## Results of the published code

| Test | Result |
|---|---|
| Counter to sink, floor to hold, seeds 70-79, first and only run | **10/10**, all on the first try, median 14.8 s, 0 falls |
| Same, practice seeds 20-31 and 60-69 | 20/22, median 14.5 s, 0 falls; both misses are bananas (61, 69) |
| Same, killed and restarted at 4.5 s and 10.5 s (seeds 60, 62, 64, 66) | 4/4, 0 falls |
| Same, without lidar (seeds 60, 62, 64, 66) | 4/4, 0 falls |
| `bench_loco.py`, with getup and walk from version 1 | 37/37 (getup 12, counter 8, push 8, walk 9), median up 1.66 s |
| `bench_loco.py`, empty body (no getup, no walk) | 37 trials run, 0 logged errors; it passes 0/37, as it cannot get up |
| `bench_restart.py`: cut while lying, standing, hand out | 3/3 keep axis, counter, trust, tries and hand; 0 falls |
| `test_bets.py` | 8 passed |
| Tick cost in the kitchen | mean 0.8 ms alone, 0.9 to 1.1 ms with four runs side by side; p99 about 4 ms |

The mean tick is under 1 ms only when the machine is not crowded.

## What is weak

- **Bananas.** With the published code 3 of 5 were held (21, 29, 77 held; 61, 69 missed). A banana lying at an angle rolls inward ahead of the hand, past the fingertips, and ends behind the basin. The body has no motion that fetches things from there, so the retries miss too. On a set picked for bananas and bottles, the first sweep held 12 of 16 (starting at the counter, before version 1).
- **The object detector is a stand-in.** `StandInNet` in the plain kitchen reads the true scene and adds noise. No real picture has been used.
- **The pelvis pose comes from the state dict**, which is the simulator's own. The senses grower's estimate is not plugged in.
- **Only counter to sink exists.** Faucet, drawers, doors, microwave and coffee are not built.
- The no-lidar and restart runs are four kitchens each, all kitchens I had already used.
- The plain kitchen has flat walls and boxes. RoboCasa rooms are untested.

## What is here

| File | What it does |
|---|---|
| `body/servo.py` | One tick in, one command out; log; checkpoint every 0.5 s when something changed |
| `body/motor.py` | One owner of the body per tick. A module that raises is benched for 1 s and logged |
| `body/bets.py` | Proposals, choice by tier, want and trust, results that count once |
| `body/robot_core.py`, `tree*.json` | Kinematics, mass and gravity, checked against MuJoCo to about 0.1 mm |
| `body/stance.py`, `body/reach.py` | Planted legs with balance; arm IK, gravity feed-forward, touch force |
| `body/nav.py` | Map, route, getup handover, walking to a goal, standing |
| `body/eye.py`, `body/senses_io.py` | Object tracks from sightings; sensor frames |
| `body/tasks.py` | Look, go, act, fold, retry for counter to sink |
| `body/parts.py` | Loads `getup.py` and `walk.py` if they lie beside it |

Not mine: `getup.*`, `walk.*` and `gait.py` are copied from `body-v1/`; their training records are in `getup.json` and `walk.json`. `embody.py`, `self.py` and `spec.json` are the kit's. I trained no weights.

## Reproduce

```bash
python bench_tasks.py --body body --seeds 70-79 --seconds 60 --sensors /mnt/project-files/swarm/sensors --jobs 4
python /mnt/project-files/swarm/new-body/kit/rig/bench_loco.py --body body --jobs 4
python bench_restart.py body /mnt/project-files/swarm/new-body/kit/rig
```

Raw results are in `results/`; `results/v1_code.md5` fingerprints the code that made them.

## How it went

- **11:51 to 12:35** Frame, stance, arm, navigation and sweep. Practice kitchens with nothing faked: first 3/12, then 10/12, with 43 falls, nearly all between getting up and standing.
- **12:49** Letting the walk take over at the first calm tick stopped those falls: 24/24 clean rises, against 0/24. Practice 12/12.
- **12:51** First held-out run, seeds 0-9: **8/10**, 0 falls. Missed 5 (banana) and 6 (bottle). These seeds were then studied, so they no longer count as unseen.
- **13:00** Both misses had two causes. The hand nudged the thing while coming down, so it now comes down 14 cm outside it instead of 11. On the second try the body went for the decoy; it now takes the thing nearest the path it swept.
- **13:10 to 14:35** Three ideas for the banana. Coming down further out: 12/16 against 10/16, 17 cm fell back to 10/16. Curled fingers: 12 or 13/16, no gain. Fingertips leading by 0.2, 0.4, 0.6 rad: 8, 6, 3 of 12 against 8. Only the first was kept.
- **14:41** Body version 1 and the corrected plain kitchen. The handover is back to 0.2 s of calm, because an earlier one lost 2 of 37 trials with the new getup.
- **14:46** Seeds 60-69: **5/10**. The new walk goes on stepping in place after it stops, so the feet never planted and in four kitchens the arm never started. Planting is now allowed at 0.35 m/s of body speed instead of 0.22: no falls in 44 test stops at 0.32 and 0.40. The same ten then gave 8/10.
- **14:55** Code frozen, seeds 70-79: **10/10**.

## Faults and oddities outside my folder

- The plain kitchen's robot weighs 34.39 kg, the rig's 36.17 kg. The body carries a model of each and picks by the `robot` text in the spec.
- The walk's marching in place after a stop is worth fixing in training; from a still start it stands still.

## Sealing

I read the kit (including the old body's event log that was added to it), `sensors/` files named in the brief, and the sibling folders under `grow/`. I did not see the old body's code or any of the closed folders' contents.

## Next

1. Fetch things from behind the basin, by grasping with the hands grower's part or dragging back. This is what bananas need.
2. Plug in the senses grower's position estimate, with its lidar work on a thread.
3. The next task family.

## Real RoboCasa rooms (from 15:05 UTC)

Counter to sink in the kit's own rooms (`kit/kitchen/`), floor to 500-tick hold, seed 777, 60 s. `bench/bench_rooms.py` runs the scoring runner's world in-process. Lidar on.
**The eye is a stand-in** (true places with noise, only what the head camera has in view, 15 % of sightings lost). Position comes from the state dict.
Rooms 6, 12, 18 ... 60 were never opened; the bench refuses them.

| Clock | Rooms | Held | Falls after standing | Median |
|---|---|---|---|---|
| 15:40 | 13-17, 19-23, not used before, older code | 4 of 10 | 0 | 15.5 s |
| **16:15** | **25-29, 31-35, not used before, this code** | **9 of 10** | **0** | **12.0 s** |

The bar (8 of 10) is met with the stand-in eye. One seed per room, so 9 of 10 has a wide margin of error. Missed: 28 (peach swept off the counter, first and second try).
Rooms 13, 14, 15 and 20 were used for the fixes and hold now (4 of 4). Rooms 21 and 23, missed at 15:40, were not run again.

What changed on the way:
- **The standing body sank** (hips 1 to 5 cm in 60 s, feet creeping apart by up to 24 cm in 30 s) because the feet pushed each other outward. Each leg now carries its load straight down (`stance.carry`). Height steady to 3 mm over 60 s, 8 of 8 (`bench/t_still.py`). Body v3 and v4 do not have this.
- **Laid down sideways to its task.** The body took the way it lay for the way the counter faces. It now takes it from the side the sink faces, and starts its map of the counter again when that differs (event `task.turned`).
- **Counter edge** followed the raised arms after a fall; it now takes the longest unbroken strip and does not believe jumps.
- **Idle after a miss.** If it is not sure of the thing from where it stands, it looks from another place first. A goal nearly reached counts as reached after four tries.
- Tried without gain, first sweeps only (24 starts): thumb folded along the fingers 10 to 17, hand 5 or 9 cm deeper on its way 17 and 17, turning late 17, against 16. The 5 cm were kept, but one more of 24 proves nothing. Things that slip off along the fingers need a real pick-up.

Same code elsewhere: plain practice kitchen (seeds 20-31, 60-69, 98) 20 of 23, no falls (missed bananas 21, 61 and carton 98); walking and getup bench 37 of 37; restarts 3 of 3.

**Seal:** the old body's code was not seen. Read from the kit: the runner's world, floor, spawn, clutter and tracking files, and on the publisher's request `champion_event_log.md` and parts of `engineers_board.md`.

## All eight tasks in one body (from 16:55 UTC)

`works.py` brings skills that work on fixed things into the bet loop: look, walk to the stance, run the plan, hold, and try again with a small change. Skills come from `fixtures.py`, `arms.py` and `hands.py`, copied unchanged from `grow/fixtures/work/body-real/`. A new skill is one line in `works.SKILL`.
`sight.py` puts the trained eye (`retina.py` and `eye.npz`, copied unchanged from `grow/eye/`) behind the same questions as the stand-in: find, facing, forget. Benches with a stand-in set `EYE=stand-in`.

Scoring runner (`visit_senses.py --senses lidar`), **real eye**, seed 777, position from the state dict:
| Visit | Result |
|---|---|
| Rooms 1 and 3, open drawer alone | held in 13.1 and 15.2 s, first try, no falls |
| Rooms 2 and 4, all eight tasks listed | open and close drawer held by 24.8 and 33.9 s, no falls; then stuck at the faucet. Stopped by hand at about 70 s |
All four rooms are among those the drawer skill was tuned on.

Sink task with the **real eye**, my own bench (`bench_rooms.py --eye real`, every picture read without delay), practice rooms: held at least once in 1, 2, 3, 4, 8, 9 and 16. Room 8 missed twice before a fix. Rooms 5, 7 and 10 gave no result (out of memory).

- The eye marks one sink several times: marks within 45 cm are averaged. It takes the bottom of the basin for an object: things more than 3 cm under the worktop are left out.
- The counter's edge is measured only in the strip the sink lies in; in room 43 a side counter had been taken for it. Room 43 still fails: it misses, then falls.
- Same code, plain kitchen seeds 20-31, 60-65 with the stand-in: 16 of 18, no falls (missed bottle 22, banana 61). Restarts 3 of 3.
