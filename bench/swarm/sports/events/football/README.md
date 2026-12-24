# G1 football

Unitree G1 (menagerie, with hands) takes penalties, kicks for distance and keeps goal. Simulated; no published score exists for any of this.
**No human motion data.** The legs start from the kit's own running policy (`kit/g1_run.npz`, trained
without demonstrations) and are retrained here with a ball.

## Results
Seeds 1000 to 1009, played once with the code frozen beforehand. Every kick and shot is in `results/`. No seed was dropped.

| Event | With rehearsal | Without rehearsal | Baseline |
|---|---:|---:|---:|
| Penalties, empty goal | **41 of 50** | 16 of 50 | |
| ... within 0.5 m of the target | 19 of 50 (17 of 26 low, 2 of 24 high) | 0 of 50 | |
| ... mean miss, of those that reached the line | 0.81 m (47) | 2.07 m (28) | |
| ... mean ball speed, falls | 11.4 m/s, 2 | 7.6 m/s, 6 | |
| Longest kick, mean flight | **14.6 m** (sd 4.1, best 19.8) | 4.8 m (best 14.7) | |
| ... where the ball stops | 30.4 m (best 43.9) | 16.0 m (best 36.5) | |
| ... falls | 0 of 30 | 1 of 30 | |
| Keeper, shots on target at 6 to 12 m/s | **81 of 100** | 22 of 100 | stands still 9, empty goal 0 |
| ... near a post (over 1.5 m from the middle) | 24 of 39 | 2 of 39 | 0 of 39 |
| ... faster than 10 m/s | 29 of 45 | 3 of 45 | 3 of 45 |
| Shoot-out, kicker against keeper | 15 goals, 22 saves, 13 wide or short, of 50 | not played | |

Per seed, with rehearsal: goals of 5: 5 4 5 3 4 3 4 5 3 5. Mean flight (m): 11.5 15.0 13.5 17.6 17.3 14.4 12.4 14.4 13.3 16.8. Saves of 10:
9 8 9 8 7 7 9 9 8 7. **Rehearsal does most of the work**: before acting, the robot tries variations in its own rougher copy of the simulator and does the
best one (see "How it plays"). High targets go in but rarely where they were aimed.

## Pitch
Lengths that depend on a player's height are scaled by 1.32 / 1.80 = 0.733: goal 5.37 m wide and 1.79 m high, penalty spot 8.07 m out.
The ball is a full size 5 (radius 11 cm, 430 g) with air drag and no swerve from spin. On the turf it bounces 0.7 to 0.8 m from a 2 m
drop and rolls 6 m from a 1 m ramp, inside FIFA's tests for artificial turf (0.6 to 0.85 m, 4 to 8 m).

## Robot
Every motor follows Unitree's measured torque-speed curve and rotor inertia (`kit/g1.py`): one torque limit when pushing with the motion,
another against it, full up to a rated speed and none at the no-load speed. Earlier versions of this file described an older, simpler fade.
The judge runs 1 ms physics with all of the menagerie's collision hulls, self-collision and loose finger joints. The menagerie's sole is
four points, so the ball meets the hull of the real foot mesh instead. The floor is a plane, which MuJoCo treats as solid all the way down.
The controller reads the simulator's own robot and ball state, decides every 20 ms, and is told the target.

## Rules (written before training)
Development uses seeds 0 to 999, the final score seeds 1000 to 1009.

1. **Penalties.** Each seed is five kicks. The robot starts standing 1.2 to 3.2 m behind the ball, up to 0.5 m to the side, turned up to
   17 degrees, with small joint noise. The target is drawn from four: 0.7 m inside a post, on the ground or 1.1 m high. A goal needs the
   whole ball over the line, one kick with the foot, and no second touch. Reported: goals in an empty goal, *on target* (the ball crosses the
   goal plane within 0.5 m of the target), mean miss, ball speed, and falls within 2 s of the kick.
2. **Longest kick.** Each seed is three kicks from the same kind of start, any run-up. Reported: carry (spot to first landing), distance when
   the ball stops or after 12 s, ball speed, falls. The goal is not solid in this event. A kick after which the robot is not standing 2 s later counts but is marked.
3. **Keeper.** Each seed is ten shots from the spot, all on target, uniform over the goal mouth, 6 to 12 m/s. The keeper stands on its line in
   the middle and must stay on its line until the shot. A save means the ball does not cross. Baselines: a robot that only stands there, and
   an empty goal. Diving is allowed; every save is also marked as standing or fallen.
4. **Shoot-out.** The striker of event 1 against the keeper of event 3, both in one world, five kicks per seed.

## How it plays
`body.py` and `keep.py` are fast code with bets; the arbiter is the unchanged `embody.Loop`. A lost bet is a row in `<event>-wakes.jsonl`.

- **Kick.** A learned policy (`strike.npz`, trained with `kick.py` and `kit/ppo.py`) runs up and strikes. It bets on contact, on the launch
  direction (within 4 degrees, or 8 m of flight for the long kick) and on where the ball crosses.
- **Rehearsal** (`rehearse.py`). From 1.3 m before the ball, a rougher copy of the simulator plays 128 variations of the next half second,
  three times over. The third time it repeats the 16 best with small disturbances and does the one that is best on average. This is done
  again every 60 ms.
- **Keeper.** It side-steps towards the shot, goes down 0.95 s before the ball arrives, starts from the nearest of 184 dives found by
  search (`dives.npz`, `dive.py`), and rehearses 64 variations every 0.1 s on the way down.

## What the scores do not show
- Rehearsal needs a simulator and the exact state of robot and ball. It takes seconds per plan while the simulated world waits, so this is
  not a controller for a real robot. `--plain` gives the score without it.
- The rehearsing copy is not the judge (welded fingers, no arm or trunk collisions, coarser steps far from the ball), but it is the same engine
  with the same masses, motors and turf. A real pitch would differ more.
- The keeper is told where and when the shot will cross as soon as it is struck. It ends every shot on the ground and never gets up; the
  next shot starts with it standing.
- The kicker does not know where the keeper is. In the shoot-out it only learns from which corners scored in the kicks before.

## Rounds
Practice seeds 0 to 5. Penalties are 20 kicks unless noted.

| Round | What failed | What changed | Practice score |
|---|---|---|---|
| 1 | nothing yet | policy trained on ball speed and heading | 3 of 20 goals |
| 2 | ball left 10 to 30 degrees off the plan | rehearse the last steps, 64 variations | 14 of 20 |
| 3 | search too narrow | 128 variations, wider | 18 of 20, 6 on target, 1.08 m mean miss |
| 4 | high corners: rehearsal promised 12 m/s upwards, the judge gave 6 | 1 ms steps and a round friction cone in the rehearsal; launch error 4.2 to 1.2 degrees | 15 of 20, 6 on target, 0.83 m; long kick 7.4 to 13.2 m of flight |
| 5 | the luckiest rehearsal did not survive the judge | disturb the finalists, take the best average | 18 of 20, 10 on target, 0.72 m; long kick 12.2 m over 18 kicks |
| keeper 1 | trained keeper saved 16% | dropped it; searched library of dives | 17 of 40 saves |
| keeper 2 | too slow to the corners | side-step first, rehearse on the way down | 27 of 40 |
| keeper 3 | ball touched but still crossed | ask for the block well in front of the line | 33 of 40 |
| keeper 4 | a blown-up rehearsal world could win | throw such worlds out; larger library | 31 of 40 (32 before the fix) |

Also tried without gain: 17 more minutes of training for lofted kicks, and choosing long kicks without the disturbances (equal within noise).
Two referee faults were found by reading results: a penalty was cut off 2.2 s after the kick, before a slow ball could reach the line (now it
may roll until it stops), and MuJoCo's sliding contact popped shots off the turf (shots now start 5 mm above it).

## Run it
```
sh setup.sh
export OMP_NUM_THREADS=1
~/fb/bin/python test_football.py                                         # ball on turf and in flight
~/fb/bin/python play.py penalty --seeds 1000:1010 --film 1000 --out out     # also long, keeper, shootout, stand, empty; --plain
~/fb/bin/python film.py out/penalty-1000-0.npz kick.mp4
```
On four cores: penalties about 23 minutes, longest kick 16, keeper 11, shoot-out 32. `--plain` takes about a minute.
