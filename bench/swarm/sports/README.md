# Humanoid sports

Fast code plays the event and bets on what should happen next. When a bet fails, the row is saved for a model to
read, and the model rewrites the skill. The arbiter is the unchanged 95-line [`embody.py`](kit/embody.py).

Everything here is simulated and runs on four CPU cores. **No human demonstrations or motion capture are used**
unless an event's own README says so in its first paragraph.

## Two kinds of event

**Published.** [HumanoidBench](https://arxiv.org/abs/2403.10506) (Unitree H1, MuJoCo) at a pinned commit, with its
own environments, rewards, terminations and episode lengths. `kit/referee.py` calls the official `step()`.
Published numbers are the averages in Table V of the paper (robot with hands, 10M steps for DreamerV3 and SAC,
2M for TD-MPC2). Compare with care: those learners saw only the benchmark's reward, while ours also use shaping
rewards, a stride clock and left-right symmetry, and about 7 million practice steps for the
sprint and up to 48 million for the stairs. The courses are fixed and the policies know their layout.

| Event | Pass mark | DreamerV3 | TD-MPC2 | SAC | Here |
|---|---:|---:|---:|---:|---:|
| run (5 m/s for 20 s) | 700 | 634 | 93 | 5 | **931** |
| walk (1 m/s for 20 s) | 700 | 800 | 782 | 32 | **966** |
| stand (20 s) | 800 | 623 | 809 | 208 | **976** |
| hurdle (ten 37.5 cm bars) | 700 | 126 | 46 | 13 | **923** |
| basketball (catch and shoot) | 1200 | 19 | 42 | 22 | rehearsed throws: **1319**, 10 of 10 baskets; no rehearsal: **1171** and **1084**, 9 and 8 of 10 (note 1) |
| balance_simple (wobble board) | 800 | 20 | 41 | 62 | **970** |
| balance_hard (the pivot rolls too) | 800 | 46 | 48 | 43 | **901**, 2 of 10 fall |
| stair | 700 | 131 | 70 | 14 | **951** |
| slide | 700 | 437 | 119 | 6 | **955** |
| pole | 700 | 658 | 226 | 46 | **985** (straight lane between the poles) |
| maze | 1200 | 272 | 244 | 145 | **1811** |
| crawl (tunnel) | 700 | 879 | 957 | 330 | **985** (walks folded, no hands on the floor) |
| highbar (`h1strong`) | 750 | 8 | 0 | 12 | **435**, pass mark not reached (note 3) |
| powerlift | 800 | 254 | 92 | 117 | 347, **no lift** (note 4) |

Note 1: with rehearsal, the body tries throws in its own copy of the simulator and picks one that goes in; the published learners had no
such copy. Without it, nothing is simulated ahead. That was scored twice, on seeds 1010 to 1019 and 1020 to 1029, and both are under the pass
mark. The same two versions made 156 of 160 baskets on unused practice seeds. The robot without hands scores 1230 with rehearsal, 9 of 10.

Note 3: full giant circles with a short handstand. Two of the ten runs lose the grip. These ten seeds contain no bad start: 40
practice seeds average 369. Published values for highbar and powerlift are final averages from the benchmark's `logs/main_results.json`.
That file also lists PPO at 36 for highbar, but it holds the identical PPO curve for 17 different events, so we leave it out.

Note 4: the robot stands still and never lifts the bar. The reward pays for standing and for a bar on the floor, so this beats
the published score without doing the event.

"Here" is the robot with hands on seeds 1000 to 1009; each event's `result-*.json` has every run and the robot without hands.

**Ours.** Unitree G1 events that HumanoidBench lacks: jumping, kicking, throwing, hitting a moving ball. No published
score exists for them, so each needs a written rule, a simple baseline and a limit on joint speed and torque.

| Our event (G1) | Final score, ten unseen seeds | Hand-written baseline |
|---|---|---|
| 100 m, lane 1.22 m wide | mean **16.78 s**, best 16.40 s, 10 of 10 finish (note 6) | |
| Standing long jump | mean **1.69 m**, best 1.76 m, 10 of 10 valid | |
| Running long jump | mean **2.52 m**, best 2.77 m, 10 of 10 valid (note 6) | |
| High jump, bar raised 5 cm at a time | mean **1.06 m**, best 1.10 m, no mat (note 6) | |
| Tennis ball for distance | mean **27.5 m**, best 28.8 m, 10 of 10 legal | 3.3 m, 6 of 10 legal |
| Tennis ball at targets 3 to 8 m away | **52 of 60** within 25 cm, mean miss 16 cm; the aim is corrected after each miss | |
| Javelin (300 g), overhand | mean **13.7 m**, best 14.3 m, 10 of 10 legal | no legal throw |
| Javelin, underarm | mean 11.2 m with illegal throws as zero, best 16.6 m, 7 of 10 legal | |
| Table tennis, 100 serves | **85** returned, 98 touched, 67 land within 30 cm of the target, no falls (note 2) | |
| Batting, 100 pitches | **98** hit fair, mean **66.1 m** over all pitches, best 86.0 m, no falls (note 2) | |
| Penalties, 50 kicks, empty goal (note 5) | **41** goals, 19 within 50 cm of the target, 2 falls | without rehearsal: 16 goals, 0 within 50 cm |
| Longest kick, 30 kicks (note 5) | mean flight **14.6 m**, best 19.8 m; the ball stops at 30.4 m on average | without rehearsal: 4.8 m flight |
| Keeper, 100 shots on target at 6 to 12 m/s (note 5) | **81** saved | without rehearsal: 22; standing still: 9 |
| Shoot-out, 50 kicks | 15 goals, 22 saves, 13 off target | |

Note 2: the racket and the bat are fixed to the hand. The impact on the bat pushes the wrist to 1.37 times its published top speed for
a moment, so read the batting distances as simulator results.

Note 5: the robot rehearses in a rougher copy of the simulator while the world waits. The goal and spot distance are scaled by 0.733 to
the robot's height, the ball is a full size 5. The keeper is told where and when a shot will cross as soon as it is struck, and ends
every shot on the ground.

Note 6: the robot is 1.3 m tall. In the running long jump and the high jump it rehearses the last strides in a copy of the simulator,
about 50 s of computing per attempt while the world waits. In the 100 m, impacts turn a joint at up to 2.1 times its no-load speed for a
moment. The motors cannot drive a joint that fast, but a real one might not survive it. Many high jump landings would damage a real robot.

The javelin was scored on seeds 1010 to 1019, because a withdrawn earlier version had used the first ten.

## Rules

1. Develop on seeds 0 to 999. Seeds **1000 to 1009** are for the final score only. Once they have been looked at,
   later versions are scored on the next unused ten, and the README says so.
2. Report mean, spread, falls and every seed. Do not drop bad episodes.
3. Never change the physics, reward, reset noise or termination of a published event for scoring. The trainer's
   faster physics is for training only.
4. Report the robot: `h1` (no hands) and `h1hand` (hands, as in the paper's table) are different bodies.
5. The body may use what the benchmark's own observation contains (`qpos`, `qvel`, and the fixed course).
6. Look at the video before believing the score. If the score comes from a loophole in the reward, say so.

## Use

```sh
sh kit/setup.sh                                  # a few minutes; ~/hb and ~/humanoid-bench
~/hb/bin/python kit/test_kit.py                  # vector reward equals the official one
~/hb/bin/python kit/ppo.py events/run/event.py --out /tmp/run1 --hours 2
cp /tmp/run1/best.npz events/run/policy.npz
~/hb/bin/python kit/referee.py events/run/body.py --env h1-run-v0 --seeds 0:4 --video 0 --out /tmp/res/run.json
```

- `kit/h1.py`: batched H1 bodies, official reward terms, gait clock. The policy sees every second half-stride
  mirrored, so left and right are exactly symmetric. Subclass `Event` for a new event (`events/run/event.py` is 25 lines).
- `kit/ppo.py`: the trainer, about 7,000 steps a second on four cores; `event.py:Class` picks one event of several in a file. `--init` continues from another policy (`.pt` or an exported `.npz`), also
  when the event appended observations. `--set KEY=VALUE` overrides class attributes, `--set FAST=false` finishes on
  the exact physics (3x slower).
  FAST physics has no self-collision, so a policy can learn arm swings that hit its own thighs. One sprint scored 869
  on `h1` and 17 on `h1hand`, because the hand struck the thigh in the first half second. Penalise
  `hand_clearance()` below 0.24 m, and call `self.carry_hands((self.seed - 1) % 4 / 3)` in `Train.setup` to train
  with and without the weight of the hands.
- `kit/referee.py`: official scoring with the betting loop, video, and `wakes.jsonl` with every failed bet.
- `events/<name>/`: `event.py` (training), `body.py` (skills, facts and bets), `policy.npz`, `result.json`, `README.md`.
- `kit/g1.py`: the Unitree G1 with Dex3 hands for our own events, same interface as `kit/h1.py`. Menagerie model, Unitree's
  measured torque-speed curves and rotor inertias, servo and contact summary in C (`g1_step.c`, compiled on first use).
  Comes with a running policy (`g1_run.npz`, 0 to 6 m/s, turns and stops): subclass `Lane`, or `G1` and set `cmd`.
  Put a ball, goal or bar in `ARENA`; bodies or geoms named `prop0`, `prop1`... are reported when the robot touches them.
  `--init kit/g1_run.npz --std 0.15 --warm 15` fine-tunes it. Check with `kit/test_g1.py`.
