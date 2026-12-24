# The hypothesis harness on the control benches

Seven older physical-control benches, run through [hypothesis-harness](https://github.com/wouterbeets/hypothesis-harness) in several versions:

| Version | What it is |
|---|---|
| **base** | The unmodified harness, `33fc508` |
| **pick** | The first improved harness, `d84542a`: ranges, `hold`, `steer`, fading scores |
| **control** | `pick` plus patches 0001 to 0004 here: nested sensors, stated odds, less work per step, `--live` |
| **next** | The same ideas merged and corrected in the harness's own pull requests 2 and 3. Tested on the kitchen, the probes and in real time |
| **fast** | `next` plus patch 0006: the action leaves sooner. This is now the harness's main branch, `73aac72`, apart from one detail that only matters in lockstep |

The bodies were written by agents, in most cases with knowledge of the bench's source, and minds are scripted unless marked live. So these numbers test the harness. They are not fresh records.

## In lockstep: the world waits for each action

| Bench | base | pick | control |
|---|---|---|---|
| pendulum, 2 to 7 links balanced, 12 seeds each | all, but only with a bet on the clock | all, with a real bet on the physics and no false wake | not run |
| pendulum, motor flips at 3 s, 12 seeds each | all for 2 to 6 links, 2 of 12 for 7. Only if the body checks its own prediction, outside the bets | all for 2 to 6 links, **9 of 12** for 7, with a plain bet | not run with this bet |
| franka_kitchen, one bet per task, 12 runs | **0/7** in all | **7/7** in 11, 6/7 in one | same as pick |
| franka_kitchen, bets split over two subjects | 7/7 in 11, 6/7 in one | same | not run |
| floor_to_sprint, stands up / walks | 8/8 seeds / 4/4 seeds | 6/6 / 4/4, same times | 6/6 / 4/4, same times |
| unitree_g1, stands up from the floor | 3/4 seeds | 3/4, same times | 3/4, same times |
| unitree_g1_hard, uptime %, seeds 501 / 502 | 90.85 / 90.0 | 90.85 / 90.0 | 90.85 / 90.0 |
| the same, betting "upright for the next 50 ticks" | 50.92 / not run | 90.85 / 90.0 with `hold` and `steer` | same |
| the same, betting on the tilt itself | 50.04 / not run, 12,753 misses | not possible after the format change | 90.85 / 90.0, 3 misses |
| robo_evo, uptime %, seeds 401 / 402 | 100 / 79.97 | 100 / 79.97 | 100 / 79.97 |
| robo, stands for 10 minutes, seed 1 | 100 | 100 | not run |
| robo, walks for 10 minutes, seeds 1 / 2 | 7.22 / 62.6 | 7.22 / 62.6 | not run / 62.6 |

No bench scores lower on `pick` or `control` than on base.

## In real time

500 Hz, 60 s, CPU only, one run at a time on an idle 4-core machine, scripted mind that answers after a fixed delay. `next` and `fast` ran with `--live`. Mean uptime % over two seeds and two repeats, lowest to highest run in brackets.

**unitree_g1_hard, dual_stack (seeds 501 and 502)**

| Mind takes | base | pick | next | fast |
|---|---|---|---|---|
| 0 s | 39.8 (33 to 48) | not run | 67.3 (54 to 75) | **81.9** (80 to 85) |
| 5 s | 31.5 (30 to 33) | not run | not run | **70.8** (68 to 74), on main `73aac72` |
| 10 s | 38.2 (33 to 46) | 30.4 (28 to 33) | 39.8 (36 to 45) | **67.3** (65 to 70) |

**With a live mind, and embody's own runtime on the same machine**

| What runs | Mind | Uptime %, seed 501 | seed 502 | Mean |
|---|---|---|---|---|
| Harness, main `73aac72` | live, answers in 6.5 to 13.9 s | 60.0, 67.5 | 72.5, 57.5 | **64.4** |
| Harness, main `73aac72` | scripted, 5 s | 74.4, 67.5 | 73.9, 67.5 | 70.8 |
| No harness, body wired straight to the world | scripted, 5 s | 77.2, 67.5, 75.0 | 72.5, 72.5, 75.0 | 73.3 |
| Embody's own runtime | scripted, 5 s | 31.4, 32.2 | 30.2, 30.0 | **31.0** |
| Published: embody's own runtime, faster machine | live, 5.0 and 10.3 s | 85.0 | 75.0 | 80.0 |

So on equal hardware the harness more than doubles embody's own runtime, and the published 80% is mostly the machine. [How that was found, and what is left](benches/unitree_g1_hard/FINDINGS.md#where-the-gap-to-80-comes-from).

Most of the gain comes from the time per step. Base needs 1.3 to 2.1 ms (median) of the 2 ms it has, `fast` needs 0.8 to 1.0. Base therefore falls over even in the first 30 seconds, when no mind is needed.

**robo_evo, dual_stack (seeds 401 and 402)**

| Mind takes | base | pick | next | fast |
|---|---|---|---|---|
| 4.5 s | 81.4 (71 to 92) | not run | 83.3 (72 to 92) | 74.9 (71 to 79) |
| 10 s | 80.0 (72 to 87) | 79.3 (70 to 85) | 72.6 (70 to 77) | 76.8 (68 to 87) |

Published: 92.49 and 87.48, with repairs after about 4.5 s. This bench does not separate the versions. Runs of the same version differ by up to 22 points, so a small loss on `fast` cannot be ruled out either. Every version stays below the published mean of 90. In lockstep, restarting the gait at the swap explains the loss.

Published numbers, and every condition that differs from them, are in each bench's `FINDINGS.md`: [pendulum](benches/pendulum/FINDINGS.md), [franka_kitchen](benches/franka_kitchen/FINDINGS.md), [floor_to_sprint](benches/floor_to_sprint/FINDINGS.md), [unitree_g1](benches/unitree_g1/FINDINGS.md), [unitree_g1_hard](benches/unitree_g1_hard/FINDINGS.md), [robo_evo](benches/robo_evo/FINDINGS.md), [robo](benches/robo/FINDINGS.md). Those files mostly describe base.

## Primitives, tested one at a time

`probes/probe.py`, results beside it.

| Primitive | base | pick | control |
|---|---|---|---|
| `expect` on a noisy sensor, with a perfect model | 1% of bets kept | holds with a range | same |
| `expect` on a nested sensor (`imu.rpy.0`) | fails | fails | holds |
| betting that something stays true | refused, wakes every tick | holds with `hold` | same |
| `within: 10` | acts on 10 ticks of 100 | holds with `steer` | same |
| `until` / `void` on a flag | holds | holds | holds |
| choosing again after the world flips, 10,000 kept bets behind it | 12,223 ticks | 4 ticks | 4 ticks |
| false wakes from a true 99% bet, 5,000 bets | 53 | 45 | 0 if the bet states its odds, and a real break still wakes it within 3 ticks |
| edit gate: endless loop, stale helper module, replay of the log | holds | holds | holds |
| 500 Hz world, mind thinks for 2 s: slowest 1% of actions | 2.1 s late | 2.2 s late | 1.6 ms late with `--live` |
| same: longest silence | 81 ticks | 81 ticks | 3 ticks with `--live` |

## What needed work, in order of damage

1. **The robot is left alone while the mind thinks.** At 500 Hz, two seconds is 1,000 unanswered ticks, and the backlog is then worked off late. `--live` in `control` keeps the old reflex acting on the newest state and swaps the new one in between two steps. On turn-based worlds this option should stay off.
2. **The harness used most of each 2 ms step itself.** Patches 0003 and 0006 cut that by about half.
3. **A bet longer than one tick took the robot's hands off.** `steer` in `pick` fixes it. That is the kitchen's 0/7 to 7/7.
4. **Equality on sensors.** Ranges in `pick` fix it for flat readings, dotted paths in `control` for nested ones.
5. **A running gait dies with each swap.** On robo_evo this costs one seed 20 points of uptime in lockstep. No version fixes it yet.
6. **`pick` could sleep through a plan that never works.** With one bet per task and no `steer`, it missed 3 bets in a row and woke in only 1 of 12 kitchen runs. Patch 0005 makes it wake twice in each. `next` drops the sleeping rule and wakes 3 times, like base.
7. **A bet judged every 10 ticks finds a fault too late.** With 6 and 7 links the motor flip then ended 3 of 24 runs well. A new one-tick bet on every tick finds it in 1 to 10 ticks and saves 21 of 24. The scripted mind was adjusted too, to weigh the newest tick most.

## Run it

`setup.sh` lays out the folders. Then, for example:

    python benches/franka_kitchen/run.py --help
    python benches/pendulum/run.py --hh /home/user/swarm/versions/pick --links 4 --arm band --flip 1500 --mind repair --seeds 1-6 --out out.json

Every `run.py` takes the harness folder as `--hh`.

Real time, as in the table above:

    python benches/unitree_g1_hard/run.py --hh /home/user/swarm/versions/main --wall --no-rt --arms dual_stack --bet min --delay 5 --hh-arg=--live --out out.json
