# Obstacle course

Five HumanoidBench courses: stairs, slide, poles, maze and tunnel (`crawl`). One body recognises the course it stands
on and uses the skill trained for it. No human motion data: everything was learned from reward.

Held-out seeds 1000 to 1009, official environment, 20 s an episode:

| Course | H1 with hands (as in the paper) | H1 | Pass mark | Best published average |
|---|---:|---:|---:|---:|
| Stairs (`stair`) | **950** (min 948) | **823** (min 301) | 700 | 131 (DreamerV3) |
| Slide (`slide`) | **955** (min 955) | **890** (min 889) | 700 | 437 (DreamerV3) |
| Poles (`pole`) | **985** (min 984) | **963** (min 963) | 700 | 658 (DreamerV3) |
| Maze (`maze`) | **1811** (min 1801) | **1777** (min 1759) | 1200 | 272 (DreamerV3) |
| Tunnel (`crawl`) | **985** (min 984) | **976** (min 976) | 700 | 957 |

**One fall in 100 episodes:** the H1 without hands, stairs, seed 1006. It went down on the second staircase and never got up, for
301 points; the other nine scored 874 to 885. The referee's `falls` field says 0 there, because this event only ends when the
body is almost level. In 160 practice runs of the same stairs version there was also one fall.

The same policies run both robots; there is one per course. They were frozen (commit 8d1aa56) before the held-out seeds
were opened, and those were opened once. Every seed is in [`result/`](result). The robot with hands scores higher
because the reward averages effort over all actuators, so idle fingers count as saved effort.

![slide, stairs, poles, maze, tunnel](result/stills.jpg)

## What to know before comparing

- **Practice differs from the paper's.** The published figures used 2 or 10 million steps for each course, straight on
  the official reward. Here one walker (8 million steps) was the starting point for four courses, and each course
  then took 6 to 40 million more (stairs the most), with shaped rewards and restarts part-way along the course. Scoring used the
  official environment unchanged.
- **The courses are fixed, and the body knows them.** Stair edges, ramp shape, pole spacing and maze turns are formulas in
  `event.py`, evaluated at the robot's true position. There is no camera or lidar, and other layouts were not tried.
- **Tunnel.** It walks on two feet, folded at the hips, and never uses its hands. The benchmark's reward asks for a level
  trunk with pelvis and head between 0.6 and 1.0 m, so this scores full marks, but it is not a hands-and-knees crawl.
- **Poles.** It does not slalom. The poles are staggered so that y = 0.375 m is a straight lane 0.65 m wide, and it walks
  down that lane with its arms in.
- **Maze.** 1,000 of the points are the benchmark's bonuses for reaching four marks. The rest is walking and
  then standing on the last mark.
- **Not a claim about a real H1.** The benchmark limits torque but not joint speed.

## How it works

- `event.py`, `Walker`: follows a line at a commanded speed. A pole lane is one line, a maze is a list of lines.
- `event.py`, one pair of classes per course: what the body sees and the official score (`Climber`, `Slider`, `Lane`,
  `Route`, `Tunnel`), and the practice ground (`Stair`, `Slide`, `Pole`, `Maze`, `Crawl`).
- `carry_hands`: the robot with hands is the plain one plus 0.8 kg on each forearm, so half of the cores practise with that
  weight and one policy serves both robots at the plain robot's simulation speed.
- `body.py`: the skill for each course and its bets, always the next mark (0.6 m of stairs, 1 m elsewhere, a maze corner,
  a second of standing) reached in time, upright and without a touch.
- `test_course.py`: the training reward equals the official one step for step on all ten environments, and the ground
  formulas match the geometry.

```sh
~/hb/bin/python events/course/test_course.py
~/hb/bin/python kit/referee.py events/course/body.py --env h1hand-maze-v0 --seeds 1000:1010 --out /tmp/res/maze.json
~/hb/bin/python kit/ppo.py events/course/event.py:Maze --out /tmp/maze --hours 0.5 --init walk/policy.pt --std 0.25 --set SOLID=true NUDGE=0.1
```

## Rounds

Practice seeds, 8 to 40 episodes. The two numbers are H1 and H1 with hands.

| Round | What failed | What changed | Score |
|---|---|---|---:|
| 1 | | Walker: random speeds, corners and shoves, 17 minutes | |
| 2 | poles: bets lost, 0.7 m/s against a planned 0.9 | bet allows 90 ticks a metre | poles 960 / 864 |
| 3 | maze: fell after the first corner, in 4 of 12 and 11 of 12 | found by replaying with collisions on: a knee hits the other ankle, an elbow hits the wall. The fast trainer had ignored both | maze 1295 / 540 |
| 4 | | slide from the walker, 10 minutes | slide 890 / 955 |
| 5 | stairs: falls where one flight ends and the next begins | more starts there, a cost for toes that swing in low, a cap on speed | stairs 461 / 513, then 670 / 781 |
| 6 | | tunnel from scratch, starting in a folded pose that balances | tunnel 976 / 985 |
| 7 | round 3 | maze with every collision on and random shoves | maze 1775 / 1811 |
| 8 | poles: falls and grazes with hands (4 in 30) | the same, and wider clearance around the hands | poles 963 / 985 |
| 9 | round 5, and falls at the first step | the same for the stairs | stairs 865 / 923, 2 falls in 80 |
| 10 | round 9 | half an hour booked, 11 minutes used: exact physics, less practice noise, half of the starts at the start line | stairs 872 / 950, 1 fall in 160 |

Clip: [`result/course.mp4`](result/course.mp4) (slide and stairs from practice seed 0, the rest from seed 1000, all with hands).
