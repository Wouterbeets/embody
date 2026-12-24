# Poles and mazes it has never seen, sensed by lidar

The [obstacle-course body](../course/) knows the benchmark's one pole field and one maze by heart. Here the layout is random and the robot has to
sense it. [PLAN.md](PLAN.md) fixed the 50 final layouts per course and the pass rule before a controller existed, and the version scored was
committed (169db48) before anything ran on them.

## Result: passed

Layouts passed out of 50, on the same layouts. The rule asked for 45.

| Version | Poles, H1 with hands | Maze, H1 with hands | Poles, H1 | Maze, H1 |
|---|---|---|---|---|
| `known`: the obstacle-course body | 0 | 4 | 0 | 4 |
| **`lidar`: this body** | **50** | **50** | **49** | **50** |
| `told`: this body, given the true layout | 49 | 49 | 50 | 49 |

- The lidar version never fell in 200 runs. Its one failure is a brushed pole (H1, layout 5004); it still crossed the lane.
- Official pole score of the lidar version: 976 with hands and 953 without (pass mark 700). `known` gets 271 and 296 on these layouts.
- Being told the layout does not help, so seeing is not what limits this body. The two maze failures of `told` are one layout, 5022, where it ends
  up stuck against a wall 2.4 m from the goal.
- In the maze it reaches the goal after 8 s in the median and 14 s at worst. It brushes walls in 18 of 50 mazes with hands and 28 of 50 without;
  the rule allows that, but a real robot would want more room.

Every run was made once. Per-layout results are in `result/`; `result/unknown.mp4` shows both versions on practice layouts 700 and 701.

## Harder variants

Practice layouts, not part of the fixed test. H1 with hands.

| Variant | Passed |
|---|---|
| Maze walls 2.4 m high, so it cannot see over them | 40 of 40 |
| Its idea of its own position drifts (3 cm per root metre walked): poles | 40 of 40 |
| The same drift: maze | 38 of 40 |
| Tall walls and drift together | 39 of 40 |
| `blind`, no lidar at all: poles, maze | 0 of 20, 1 of 20 |

`blind` is the check that nothing about the layout leaks into the code.

## How it works

1. **Lidar.** The Mid-360 model of `bench/swarm/sensors`, with its noise, dropouts and delay, mounted upside down in the H1's head.
2. **Map** (`guide.py`). Returns between knee and head height are counted in 5 cm cells. Points on its own arms and legs are removed using its joint
   angles. Ground it has not seen counts as free.
3. **Way.** Ten times a second, the cheapest path over that map: tight gaps cost more, and so does turning back while beside an obstacle.
4. **Walk** (`body.py`). The next stretch of the path becomes the line that a learned walker follows. The walkers start from the course's
   and were trained further on random winding lines and corridors (`practice.py`), never on these layouts.

## What it does not show

- Its own position and speed come exactly from the benchmark's observation. The drift test is a stand-in for a real position estimate.
- In the maze it is given the goal's coordinates, not the way there.
- The lidar mount is assumed; the H1 model has no lidar. Everything stands still, the ground is flat, and this is simulation only.

## Run

    ~/hb/bin/python events/unknown/trial.py poles --body lidar --robot h1hand --seeds 0:20
    ~/hb/bin/python events/unknown/trial.py maze --body lidar --robot h1hand --seeds 0:20 --tall --drift 0.03
    ~/hb/bin/python events/unknown/trial.py maze --body lidar --robot h1hand --final --out events/unknown/result/maze-lidar-h1hand.json
