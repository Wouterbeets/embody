# Random poles and mazes, seen by lidar: the test, fixed before any scoring

Written 24 December 2026, before a controller for it existed.

**Question.** The obstacle-course body knows the benchmark's one pole field and one maze by heart. Can the same robot cross pole
fields and mazes it has never seen, when all it learns about them comes from a head lidar?

**Layouts.** `layouts.py` draws them from a number. Practice uses seeds 0 to 4999. The final test is seeds 5000 to 5049 of each kind,
already written to `final/` with their checksums. Nobody looks at them or runs on them until the version to be scored is committed.
- Poles: random places in the benchmark's lane, with the benchmark's number of poles per square metre. Every field can be crossed with 45 cm between
  the pelvis and the nearest pole centre.
- Maze: random 3 x 3 rooms on the benchmark's footprint, 1.5 m corridors, 1.2 m walls. The goal is at least four rooms away, so there are dead ends.

**What the body may use.** Its joint readings and its own position and speed, which the benchmark's observation gives exactly; lidar returns from
`bench/swarm/sensors/g1_senses.py` (Livox Mid-360 model, 10 frames a second, noise, dropouts and delay) at the H1's head. For the maze also the
goal's coordinates, as a destination, but not the way there. It may not read the model, the layout file or anything derived from them.

**Passing one layout.**
- Poles: 20 s, as in the benchmark. Never falls, ends at least 10 m down the lane (the benchmark's 0.5 m/s), and never touches a pole.
- Maze: 30 s. Never falls, and at the end stands upright within 0.4 m of the goal. Wall touches are allowed and counted.

**Passing the test.** At least 45 of the 50 layouts, for each course, on the H1 with hands. The H1 without hands is reported too, and so is the official
pole score (pass mark 700).

**Compared on the same 50 layouts.**
1. `known`: the frozen obstacle-course body (8d1aa56), which walks the benchmark's own lane and route.
2. `lidar`: the new body.
3. `told`: the new body with the true layout in place of the lidar, to show how much of any failure is seeing and how much is walking.

Falling means the head drops below 1.1 m. The final layouts are run once per version and every run is reported.
