# The hypothesis harness on the control benches

Seven older physical-control benches, run through [hypothesis-harness](https://github.com/wouterbeets/hypothesis-harness) in three versions:

- **base**: the unmodified harness, `33fc508`
- **pick**: the improved harness, `d84542a` (ranges, `hold`, `steer`, fading scores, and others)
- **control**: `pick` plus the four changes in [patches](patches/), made for robots that run at 500 Hz

Partial: rows marked "running" are filled in as they finish.

## Version by bench

In lockstep the world waits for each action. The bodies were written by agents, in most cases with knowledge of the bench's source, and minds are scripted unless marked live. So these numbers test the harness. They are not fresh records.

| Bench, lockstep | base | pick | control |
|---|---|---|---|
| pendulum, 2 to 7 links balanced, 12 seeds | 6/6 on both seed sets, only with a bet on the clock | same, with a real bet on the physics and no false wake (4 to 7 links: seeds 1 to 6) | running |
| pendulum, motor flips at 3 s, seeds 1 to 6 | 6/6 for 2 to 6 links, 1/6 for 7, only if the body checks its own prediction | running, native bet: 6/6 for 2 to 4 links | running |
| franka_kitchen, one bet per task | **0/7** on 12 of 12 runs | **7/7** on 11 of 12 runs, 6/7 on the other | running |
| franka_kitchen, bets split over two subjects | 7/7 on 11 of 12, 6/7 on the other | same | running |
| floor_to_sprint, stands up / walks | 8/8 seeds / 4/4 | running | running |
| unitree_g1, stands up from the floor | 3/4 seeds | running | running |
| unitree_g1_hard, dual_stack uptime, seeds 501 / 502 | 90.85 / 90.0 | 90.85 / 90.0 | running |
| robo_evo, dual_stack uptime, seeds 401 / 402 | 100 / 79.97 | running | running |
| robo, standing for 10 minutes, seeds 1 / 2 / 3 | 100 / 100 / 29.99 (the same without a harness) | running | running |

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
2. **A bet longer than one tick took the robot's hands off.** `steer` in `pick` fixes it. That is the kitchen's 0/7 to 7/7.
3. **Equality on sensors.** Ranges in `pick` fix it for flat readings, dotted paths in `control` for nested ones.
4. **Learned state dies with each swap.** On robo_evo this costs one seed 20 points of uptime. No version fixes it yet.
5. **`pick` can sleep through a plan that never works.** With one bet per task and no `steer`, it missed 3 bets in a row and woke in only 1 of 12 kitchen runs. base woke 3 times in each.

## Run it

`setup.sh` lays out the folders. Then, for example:

    python benches/franka_kitchen/run.py --help
    python benches/pendulum/run.py --hh /home/user/swarm/versions/pick --links 4 --arm band --flip 1500 --mind repair --seeds 1-6 --out out.json

Every `run.py` takes the harness folder as `--hh`.
