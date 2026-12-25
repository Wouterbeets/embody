# nav-tasks: the body's frame, navigation, the task layer, and the merge of all skills

## Stopped on request, 25 Dec 08:50 UTC: where it stands

The merged body is finished enough to use, and three things are unfinished. Nothing of mine is running.

- **Which copy.** `merge-5/` is the newest: merge-4 plus the cabinet and microwave files the publisher took into body-v11 and body-v12. Its unit tests (12) and restart checks (3 of 3) pass. **No kitchen was run with all eight tasks to the end on merge-5.** The full runs below used earlier copies.
- **Own runs, all eight tasks:** 3 of 6 kitchens held all eight (1, 3, 32). Kitchens 25, 34 and 44 held the first four and stopped at the microwave door.
- **Helper machines on body-v11** (receipts in `checks/v11/`, read by me, not run by me): 7 of 7 finished visits held all eight, kitchens 2, 4, 5, 8, 10, 11 and 46, in 118 to 297 s, with 2 falls (8 at the faucet, 11 at the microwave door). This count favours good kitchens, because a visit that goes well ends first. Others were still running.
- All these kitchens were open to tuning. One visit each, seed 777. **The final comparison in the held-out kitchens was not run as far as I know**, so I have no fair number against the previous body's 54 of 80.

### Unfinished

1. **Microwave door, kitchens 25, 34, 44 (with its grower, asked to mend it).** Truth was measured for diagnosis only. In 44 the bar slips out at 0.22 rad, the door rests at 0.12, and each new grip that goes deeper pushes it shut. In 25 the door stood at 0.56 rad and was shut to 0.06 while the left hand went round it. In 34 a wall keeps the robot 7 to 8 cm off its stance. Next step: do not go deeper after an empty grip, look at the contacts while the left hand dives, then rerun 25, 34, 44 and also 3 and 10.
2. **Looks in vain, kitchen 11: three looks of 18 s each before the coffee button was found (partial, not mended).** The view that found it had been tried in the first and second look, so the choice of view does not explain it. My guess: the button is seen faintly, and marks fade after 2 s and are thrown away after each look. A visit to check this was stopped before it gave data. Next step: log what the detector gives in 11, then keep faint marks longer in `eye.py` and forget them in `works.py` only when something was seen and refused; end a look after one round.
3. **Start button, kitchen 44, on its own with the door shut (partial).** At least 12 presses touched the panel within 3 cm of the place, with about 10 N, and none started it, with one fall; stopped at 50 s. Not explained. Next step: compare the eye's place with the true button. The door may matter too.
4. **Known and not mended:** faucet with a narrow lever in 14, 28 and 40 (kitchen 8 took 136 s and one fall there; kitchen 2 needed two tries). Very flat or slippery things: kitchen 2 lost the same one four times before the sink held. Coffee in 10 took 117 s, with three tippings and two presses that felt no button.

**The last three tasks alone** (button, cabinet, counter to sink), merge-5: kitchen 34 held all three in 65 s without a fall. 44 stopped at the button, see above. 25 was stopped before it gave a result.

Files: receipts `results/eight-in-kitchen-*.json` and `results/last-three-kitchen-34.json`; logs `results/logs/` (`e34`, `k1`, `k32` all eight tasks; `l34`, `l44` last three); tools `tools/` (`visit_truth.py` writes true places next to the log and is for diagnosis only, not for scores).

**25 Dec, 08:05 UTC. All eight tasks in the official order, one visit each, seed 777, scoring runner, simulator's pelvis pose, eye version 2.** All of these kitchens were used for tuning.

| Kitchen | Body | Senses | Held | Drawer opened | closed | Faucet | Coffee | Microwave door | button | Cabinet | Sink | Total | Falls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | merge-3 and a few lines | tactile, lidar, wrist | **8** | 13.6 s | 10.0 | 11.8 | 9.3 | 35.4 | 10.2 | 42.4 | 15.1 | 148 s | 0 |
| 3 | merge-2 | lidar | **8** | 12.9 s | 19.8 | 12.2 | 10.6 | 17.6 | 10.6 | 58.8 | 38.1 | 180.5 s | 1 |
| 32 | merge-4 | tactile, lidar, wrist | **8** | 12.3 s | 1.0 | 12.0 | 13.4 | 28.8 | 12.0 | 61.5 | 15.6 | 156.6 s | 0 |
| 34 | merge-3 and a few lines | tactile, lidar, wrist | 4 | 12.3 s | 9.5 | 15.5 | held | missed | - | - | - | stopped at about 130 s | 2 |

Use `merge-5/`. Kitchen 34: a wall keeps the robot 7 to 8 cm beside its stance at the microwave, and the fingers close beside the bar.

Kitchen 32's cabinet was held on its second try; the first ended with the robot tipping. `merge-5/` (the same as `live/`) is merge-4 with the newest cabinet.py, works.py (fixtures-2) and microwave.py (body-v12).

**Slip, 08:00 UTC.** A script of mine that counted how far short the walk stops read every log under `checks/`, among them the drawer tries of kitchens 45, 47 and 51, which are closed to tuning. I saw the walk's error and held or missed for a few of them, all on old code. Nothing was changed because of it, and the script now skips closed kitchens by name before opening a file.

**How far short the walk stops** (free kitchens, code since 05:00 UTC): it ends between 4 cm past and 1.4 cm short of the goal. Drawer, faucet, coffee and microwave button held at every offset seen (9 of 9, 9 of 9, 9 of 9, 6 of 6), so goto.py stays as it is.

**Counter to sink alone, all three senses, one visit each:** 1 (16.1 s), 16 (14.7), 25 (23.9), 38 (17.3; again 17.7) and 43 (30.7, second try) held, no falls. With lidar only the hand closes where the head camera says, 2 to 7 cm off, so the body then pushes first: 4 held in 11.8 s.

Below is the history, oldest first. Its opening section describes the first day's body.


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

**Correction (20:59):** the scoring runner gave the body a wrong path to its lidar files until about 20:45. Every scoring-runner result before that, mine too, was made with the camera alone. My own bench (`bench_rooms.py`) did have lidar.

Scoring runner, **real eye, camera only** (see the correction), seed 777, position from the state dict:
| Visit | Result |
|---|---|
| Rooms 1 and 3, open drawer alone | held in 13.1 and 15.2 s, first try, no falls |
| Rooms 2 and 4, all eight tasks listed | open and close drawer held by 24.8 and 33.9 s, no falls; then stuck at the faucet. Stopped by hand at about 70 s |
All four rooms are among those the drawer skill was tuned on.

Sink task with the **real eye**, my own bench (`bench_rooms.py --eye real`, every picture read without delay), practice rooms: held at least once in 1, 2, 3, 4, 8, 9 and 16. Room 8 missed twice before a fix. Rooms 5, 7 and 10 gave no result (out of memory).

- The eye marks one sink several times: marks within 45 cm are averaged. It takes the bottom of the basin for an object: things more than 3 cm under the worktop are left out.
- The counter's edge is measured only in the strip the sink lies in; in room 43 a side counter had been taken for it. Room 43 still fails: it misses, then falls.
- Same code, plain kitchen seeds 20-31, 60-65 with the stand-in: 16 of 18, no falls (missed bottle 22, banana 61). Restarts 3 of 3.

## Merging all skills into one body (from 20:20 UTC)

**Retries.** A try that fails leaves its reason, numbers, hand and stance behind (event `work.miss`). `Skill.choose(past)` decides the next one: another way, the other hand, or further back. A stance not reached after 4 s without progress counts as a miss too.
In room 38 the robot now goes round to the other hand after 6 s; before, it stood 18 s at a stance 11 cm off.

**Contracts.** Each phase (look, go, act, hold, home) is a bet with its promise written as data in `works.PHASES`; skills can add their own (`contract.py`, form in `SKILL-FORM.md`). Hand-overs are measured and logged (`work.handoff`).
`check.py` runs every skill's short test and the saved failures in `cases.json`.

**Standing without starting.** In room 1 the robot stood on its place for up to 18 s. The walk keeps stepping on the spot while it is steered, and both feet were loaded in only 7 of 473 ticks. `goto.py` now stops steering for a moment, and the walk's clock comes to rest on both feet. Room 1, both drawers: 36 s before, 23 s after.

### Scoring runner with lidar and the real eye, seed 777, 24 Dec 21:00 on
Real eye, from lying on the floor to the 500-tick hold. "Position" is where the pelvis place comes from. The code changed between rows; all of them are one run each.

| Clock | Room | Tasks in a row | Held | Seconds each | Falls | Position |
|---|---|---|---|---|---|---|
| 21:10 | 1 | open, close drawer | 2 of 2 | 13.9, 9.5 | 0 | state |
| 21:10 | 14 | open, close drawer | 2 of 2 | 21.1, 10.0 | 0 | state |
| 21:10 | 38 | open, close drawer | 2 of 2 | 23.5, 23.3 | 1 | state |
| 21:18 | 49 | open, close, faucet v1 | 3 of 3 | 13.6, 12.1, 14.2 | 0 | state |
| 21:20 | 40 | open, close, faucet v1 | 2 of 3 | 13.8, 10.3, missed in 56 | 1 | state |
| 21:25 | 4, 16 | counter to sink | 2 of 2 | 11.9, 11.0 | 0 | state |
| 21:30 | 20 | open, close, faucet, coffee | **4 of 4** | 16.6, 17.7, 14.9, 42.8 | 1 | state |
| 21:33 | 16 | open, close, faucet, coffee | **4 of 4** | 20.7, 10.1, 17.8, 12.9 | 0 | state |
| 21:45 | 26 | open, close, faucet, coffee | **4 of 4** | 12.3, 9.2, 16.6, 10.3 | 0 | state |
| 21:42 | 2 | faucet, coffee | 2 of 2 | 12.6, 10.9 | 0 | state |
| 21:45 | 25, 31 | counter to sink | 2 of 2 | 11.2, 11.6 | 0 | state |
| 21:50 | 44 | counter to sink | **0 of 1** | two sweeps in 60 s | 0 | state |
| 21:55 | 38 | open, close, ... | 1, then stopped | the pause cut it off at 50 s, stuck at close | 1 | state |
| 21:58 | 2; 4 | faucet; counter to sink | 2 of 2 | 11.8; 12.1 | 0 | own estimate |
| 01:23 | 1 | open, close drawer | 2 of 2 | 17.6, 13.2 | 0 | own estimate |
| 01:23 | 38 | close, open, faucet, coffee | **4 of 4** | 2.3, 38.6, 12.0, 13.6 | 0 | state |
| 01:30 | 40 | faucet, coffee | **0 of 2** | faucet missed in 80 s, so coffee was never tried | 1 | state |
| 01:33 | 44 | counter to sink | **0 of 1** | two sweeps in 60 s | 0 | state |
| 01:38 | 38 | open, close drawer | 2 of 2 | 23.5, 12.0 | 0 | state |
| 01:40 | 50 | open, close, faucet, coffee | **4 of 4** | 14.1, 1.0, 19.6, 12.1 | 0 | own estimate |

Closing in 38 failed because of a rule of mine from 21:20 (an open drawer stands out by 8 cm); this one is open by 3 cm. The rule is gone. 
Three closings say little about the closing skill: at 01:23 in 38 (2.3 s) the robot shut the drawer with its body while getting up, in 50 (1.0 s) it was shut from the first moment, probably the same way, and at 01:38 in 38 the hand shut it on its way in, before the push.
Room 40's lever leaves the finger about 6 mm on each side; the faucet's grower lists it as an open failure.

**Own position estimate** (`pose.py`, `where.py`): used as soon as the state line has an IMU (`--senses lidar,imu`); with `--senses lidar` the body still reads the simulator's pelvis pose. Four visits so far (rooms 1, 2, 4 and 50), all held.

`bench_loco.py` on this body: 49 of 49, median up 1.45 s. Restarts 3 of 3.

### Rooms closed since 21:03
Closed to practice: 15, 17, 21, 23, 27, 29, 33, 35, 39, 41, 45, 47, 51, 53, 57, 59, besides the ten held out from the start. They are out of `cases.json`, and `visit.sh` refuses them. Results in them are **not** fresh for this body, because these parts were shaped there:

| Room | What was changed because of it |
|---|---|
| 13, 14, 15, 20 (sink) | facing taken from the sink, idle after a miss, near enough after four stops |
| 41, 43 (sink) | edge measured only in the strip the sink lies in |
| 15, 21, 23, 47 (drawers) | read while building the retries; 47: other ways and other hand after a miss; 20 and 21: turning to a drawer round the corner |
| 45 (drawers) | dragging tries logged; one more visit at 21:01, before the note arrived, held both drawers in 29 s. Standing without starting was reported there and solved with rooms 1, 2 and 4 |
| 17, 19, 23, 25-29, 31-35 (sink), 17, 19 (drawers) | only run, nothing changed because of them, as far as I noted |

## Five tasks in the official order (25 Dec, 02:45 UTC on)

Real eye, lidar, seed 777, each visit from lying on the floor; simulator's pelvis pose. One run each unless noted. The code changed between rows. `visit_truth.py` is the scoring runner with true places written to its history for finding faults; the body does not see them.

| Room | Opened | Closed | Faucet | Coffee | Sink | Falls | Note |
|---|---|---|---|---|---|---|---|
| 3 | 12.9 s | 19.8 s | 12.1 s | 12.6 s | 11.5 s | 0 | 5 of 5 in 68.9 s; 15 invalid ticks where the robot was laid against the open drawer |
| 1 | 14.0 s | 9.5 s | 12.5 s | 11.0 s | missed in 51 s | 0 | second visit; a stick a few mm thick. The first visit also held four and went for the wrong thing |
| 43 | 20.3 s | 1.0 s | 11.9 s | 10.6 s | missed in 43 s | 0 | the thing 40 cm deep, the grasp 4 cm short; stopped to change the code |
| 44 | 19.5 s | 1.0 s | 12.7 s | 10.3 s | 61.0 s | 1 | 5 of 5 in 104.4 s; third try, fall during the grasp. The visit before held four, then went for the wrong thing |
| 38 | 24.1 s | 18.0 s | 11.9 s | 12.2 s | missed in 54 s | 0 | a tall thing fell over and rolled to the wall |
| 14 | held | held | missed in 60 s | - | - | 2 | stopped; the known narrow lever |

A closing of 1 s is not the skill: the drawer was shut from the first moment.

**What was changed because of these runs**
- *Closing round a corner (room 20).* The open drawer lay beside the robot, 0.1 m ahead and 0.3 m to the side, where the search did not look, so it pushed at another front. Now the open drawer nearest to where the robot lay counts, also beside it, and one that looks sideways is turned to. Seed 777 had been stuck in every run, then held in 16.4 s, with one fall at the placement.
- *Sink with a small basin (44).* A basin is 0.17 m to a side there, not 0.27: a thing on the rim was taken to be in the sink.
- *The wrong thing after a push (44).* What already lay there before the push now counts as 10 cm further off the pushed way.
- *One thing seen for long (1).* A thing needed a quarter of the votes of the best seen one. With 120 votes for the decoy nothing new could qualify. The limit is now 8 votes.
- *A single thing deep on the counter (1)* may be the decoy: up to four other views first, also when only one thing is known.
- *From the cabinet's thread:* arms that are home already when a try ends no longer leave a skill stuck in "home".

**The eye.** Version 3 was in from 03:14 to 03:33 (rooms 14, 38, 43 and the second and third visits to room 1). The faucet's thread found levers placed 39 mm too near with it (24 mm with version 2) and lost faucet 9. Version 2 is back.

**Known limits**
- Faucet 14, 28 and 40: about 6 mm for the finger on either side of the lever. Not solved.
- Flat things: a stick a few millimetres thick (room 1) slips under the hand, and the grasp closes above it.
- Own position estimate: 1.17 ms a tick with other runs going, against 0.82 ms without it.
- Coffee 28: the flaw in `Works.spot` is left in on purpose, as asked.

**merge-2/ (frozen 06:37 UTC).** All eight skills. New since the table: cabinet and microwave merged; pick-up before pushing, with the newest `fetch.py`; the patch of drill 1; `work.found` lists six candidates with place, votes, metres aside and what spoke against each.
Checked on it: unit and restart tests. On code a few lines older: sink alone in 44, 16.8 s, one fall on the way back up after letting go; sink alone in 43 missed twice within 30 s; microwave door in 1 missed in 90 s, one fall (opened to about 0.6 rad twice, then the sweep behind the leaf failed).
A clash found by the first run of all eight: `TwoHands.aim` was taken for the cabinet's hook. The hook is now `Skill(..., aim=...)`.
