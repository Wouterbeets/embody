# senses: where am I, what is around me, what is at my hand

Times are UTC on 24 Dec 2026. Numpy only at runtime. Opus 5.6, one machine with 4 cores, no training: everything here is geometry and filtering.

| Clock | Milestone |
|---|---|
| 11:51 | Start |
| 12:13 | `where.py` meets its bar on ten unseen rooms |
| 12:17 | `room.py` finds every low box; worktop front up to 3 cm off. Traced to a fault in the simulated lidar (below) |
| 12:35 | `room.py` meets its bar on ten unseen rooms; `near.py` measured |
| 12:39 | Checked on walk-a's policy in full physics; walks on the estimate alone at 12:41 |
| 13:01 | Final numbers on the finished code |

## Bars

Ten rooms (seeds 0 to 9), never used for tuning (that was seeds 20 to 23). Each run: 1 s flat on the back, 2 s getting up, 60 s of walking about.
The motion is scripted, not driven: see "How it was measured".

| Bar | With lidar | Without lidar |
|---|---|---|
| Place within 3 cm after 60 s | **met**: worst 1.4 cm at the end, 1.7 cm at any moment | not met: 0.2 to 17.5 cm at the end |
| Heading within 1 degree after 60 s | **met**: worst 0.4 at the end, 0.5 at any moment | not met: 0.8 to 8.3 degrees |
| Counter front within 1 cm | **met at the end of all ten runs**: worst 0.7 cm. At any moment: nine runs stay under 1 cm, seed 1 peaks at 1.3 cm (2.5 % of its samples) | not met: 0.1 to 24 cm at the end, from the eight waist rays |
| Every obstacle over 10 cm found before contact | **met**: 30 of 30 boxes (11 to 57 cm high), each while still 0.66 m or more away; no ghosts | not met: 0 of 30 |

Also: velocity off by 1.2 cm/s (rms); worktop height within 1.5 cm at worst; counter known 1 s after standing.
If the lidar dies 20 s after standing, the remaining 40 s end 1.0 to 8.4 cm and at most 1.1 degrees off, because the filter has learned the gyro's drift by then.

### On a real walk (walk-a's policy, the kit's judged World, 4 rooms, 60 s, 11 to 14 m each)

| | Place, worst at any moment | Heading, worst | Counter front, worst | Low boxes |
|---|---|---|---|---|
| Lidar | 1.4 cm | 0.35 deg | 0.9 cm | 12 of 12 |
| No lidar | 20 cm | 10 deg | not measured | not measured |

**Closed loop:** with `where.py` feeding the policy and the steering in place of the simulator's pelvis and foot places, the same four rooms were walked for 60 s each without a fall; the estimate was never more than 1.6 cm off.
These runs start standing. A real getup has not been tried; `getup-2` was not ready.

### At the hand (`near.py`, fresh scenes)

| | Trials | Result |
|---|---|---|
| Door or worktop surface | 600 pictures | found every time; distance off 0.1 mm, tilt under 0.1 deg |
| Handle bar, 8 to 18 mm thick | 200 | found 96 %; off across the bar 1.6 mm median, 3.0 mm at the 90th percentile; direction 0.4 deg median |
| Loose thing on a worktop | 200 | found 99 %; middle off 10 mm median, 25 mm at the 90th percentile (its far side is hidden) |
| Bare door | 200 | something wrongly reported in 6 % |
| Closing on a fixed bar, 10 to 60 mm | 40 | contact felt 100 %, thumb-opposed grip 95 %, grip or hook 100 % |
| Closing on nothing | 20 | no false grip |
| The same without force cells (joints stopping short) | 60 | 100 % and no false grip, but no place and no force |

These scenes are clean: flat door, one thing, good depth everywhere but at edges. Mirrors, glass and clutter are untested. Without the wrist camera `look()` returns None.

## A fault in the simulated lidar

`g1_senses.py` casts its rays with `mj_multiRay` and excludes the torso. In MuJoCo 3.3.1 that call sometimes looks straight through the
worktop's edge ahead of the robot and reports the cabinet 3 cm behind it. In a direct test at 0.43 m, up to 100 % of the rays aimed at the edge were wrong;
the same rays cast one at a time with `mj_ray` were all right, and so was `mj_multiRay` without the exclusion.
**All figures above use rays cast one at a time** . With the sensor as it was then:

- place and heading: no change that matters (worst 1.7 cm, 0.5 deg)
- counter front: still under 1 cm at the end of every run (worst 0.6 cm), but up to 3.3 cm off at moments, and over 1 cm in up to 16 % of a run's samples
- low boxes: still 30 of 30

**Fixed since** in the shared `g1_senses.py` (a70f41e1) by the publishing thread, so the benches here no longer carry their own stand-in. Re-recorded with the fixed sensor, rooms 0 to 3 give the same picture: counter front at worst 0.6 cm at the end (1.3 cm at any moment), 12 of 12 low boxes, one false blocked cell in room 1. `results/room_lidar_batched_rays.json` holds the figures from before the fix and can't be made again with it.

## How it works

- **`where.py`**: the IMU carries the pose from tick to tick. Every 5 ticks each loaded, flat foot holds it in place. Each lidar frame is laid on a map of 25 cm flat patches the lidar drew itself, with each of its ten slices placed by its own pose. A Kalman filter with 21 states joins them. The frame is private: origin at the first pelvis place, heading as the IMU began, z = 0 on the floor.
- **`room.py`**: a 5 cm floor grid in three height bands (ankle, waist, head) counts what came back and what passed through. Worktop edges are found on it, then the edge's cross-section (front, height, lip, recess) is fitted to the ranges themselves.
- **`near.py`**: takes the main surface out of the wrist depth picture and describes what stands out from it. `touch()` tells grip, hook and where.
- **`kin.py`, `body_table.json`**: the links, distilled from the kit's model by `make_body_table.py`; agrees with it to 1e-7 m.

### Use

```python
where, room, near = Where(), Room(), Near()
pose = where.tick(state)          # pos, quat, R, yaw, vel, sigma_xy, sigma_yaw, lidar (is it alive?)
room.tick(state, where)           # room.fronts, room.obstacles(), room.gap(p), room.ahead(p, heading), room.known(p)
near.tick(state)                  # near.look("r"), near.touch("r")
```

**Cost:** 0.50 ms a tick for `where`, 0.33 ms for `room`, on average, together under the 1 ms rule but using most of it. It is lumpy: a tick is 0.04 ms, but the one on which a lidar frame lands takes about 36 ms (69 ms at worst). In real time that work must go on a thread; in the simulator it only waits. `near.look` is only paid for when called and was not timed.

## What failed

1. **Trusting planted feet for heading** to survive without lidar. It helped in my scripted motion (worst 3.8 to 2.0 deg over four practice rooms) and ruined real walking (worst 5 deg before, 6 to 24 deg after), because the policy's feet twist while it stands. Taken out. This is the main reason the lidar-off figures miss.
2. **Letting full map cells take points from their unfilled neighbours**: only one side of the noise got in and walls crept by 5 cm.
3. **Removing the robot's own arms by where a noisy point landed.** It keeps the too-long readings beside a hand. Now decided by the ray's path.
4. **Choosing rays for the edge fit by where they ended**: picks the noise too. Now chosen by where they point.
5. **20 cm patches** were about twice as far off as 25 cm ones on the practice rooms.

## How it was measured, and what that leaves open

`motion.py` moves the pelvis along a path with gait sway, plants the feet in turn (each creeps 4 mm and twists 0.6 deg a step, my guess) and solves the legs by inverse kinematics, so all senses agree with each other. It adds two or three low boxes to the plain kitchen, which has none. The start on the back and the rise are scripted as well.

- The boxes stand still from the start, and all 30 were on the map by the time the robot stood. Nothing was tested that appears or moves later. The lidar cannot see floor nearer than about 0.9 m when standing, so such a thing would go unseen there.
- The plain kitchen has flat walls and boxes. RoboCasa rooms, with rounded and cluttered fronts, are untested.
- The plain kitchen's robot (menagerie) has a waist 1 cm shorter than the kit's. The bench corrected it; the shared `plain_kitchen.py` (a9a46641) now does so itself.

## Sealing

I read the kit, `SENSORS.md`, `g1_senses.py`, `plain_kitchen.py` and `test_senses.py`, and later the reports of walk-a, walk-b and getup-2, walk-a's code and nav-tasks' 20-line frame reader. The folder `swarm/sensors/lidar/` holds what looks like a finished solution to this same task (`whereabouts.py`, `lidar_map.c`). The rules don't name it; I saw the file names only and did not open them.

## Next

- Put the lidar work on a thread, or spread it over ticks.
- Try a real getup, and things that move or appear.
- Without lidar, take heading from the head or wrist camera; feet won't give it.

## Reproduce

```bash
pip install mujoco==3.3.1 numpy scipy mujoco-menagerie; export MUJOCO_GL=egl
python motion.py --seeds 0-9                       # records to /dev/shm/tours
python bench.py where --seeds 0-9                  # also: --no-lidar, --lidar-dies 20
python bench.py room  --seeds 0-9
python bench_near.py
python walk_physics.py --seeds 0-3 --body WALK_A_DIR --closed
```
Raw results are in `results/`.
