# Hurdles

HumanoidBench `hurdle`: ten solid bars, 37.5 cm high, one every 7 m, at 5 m/s for 20 s. No human motion data: the
policy learned from reward alone.

| Robot | Held-out seeds 1000-1009 | Falls | Bars passed | Bars touched | Pass mark | Best published average |
|---|---:|---:|---:|---:|---:|---:|
| `h1hand` (as in the paper) | **923.2** (sd 2.3, min 917.6) | 0 of 10 | 100 of 100 | 10 of 100 | 700 | 126 (DreamerV3) |
| `h1` | **844.6** (sd 1.3, min 842.0) | 0 of 10 | 100 of 100 | 2 of 100 | 700 | |

One policy runs both robots. It was frozen (commit 33d2488) before the held-out seeds were opened, and they were opened
once. Every seed is in [`result/`](result). The two robots score differently because the reward averages effort over all
actuators, and the idle fingers count as saved effort.

![over a bar](result/still2.jpg)

## What to know before comparing

- **Practice differs from the paper's.** About 35 million practice steps in two hours on four CPU cores, on top of the
  kit's sprint starter. The published DreamerV3 and SAC figures used 10 million steps and no curriculum. Practice had shaped
  rewards, movable bars and restarts from the robot's own run-ups; scoring used the official environment unchanged.
- **Touches.** Where contacts were checked, a touch was a foot landing on top of the bar. The benchmark allows it.
  An earlier version did this on up to 8 bars of ten and still scored 822; rounds 5 to 9 are mostly about removing it.
- **Not a claim about a real H1.** The benchmark limits torque but not joint speed. In one checked run the knees peaked
  at 32 rad/s.
- **The course is fixed.** The policy knows the bars stand every 7 m and uses its own x position. Other spacings were not tried.
- **The loop had little to do.** There is one skill, so nothing was chosen, and all 340 held-out bets were kept. Bets and
  wakes earned their place in practice, where they showed which bar was lost.

## How it works

- `event.py`, `Body`: what the policy sees. The kit's body observation plus its place between two bars, both bar heights
  and the distance to the nearest bar.
- `event.py`, `Train`: the practice ground. Two movable bars per robot; the height rises 4 mm when a bar is passed and drops
  1 cm on a fall. Two cores practise with hands and two without.
- `body.py`: the `hurdle` skill and its bets: next bar behind it in time and upright, then five-metre splits.

```sh
~/hb/bin/python kit/referee.py events/hurdle/body.py --env h1hand-hurdle-v0 --seeds 1000:1010 --out /tmp/res/hurdle.json
~/hb/bin/python kit/ppo.py events/hurdle/event.py --out /tmp/h --hours 1 --init events/run/policy.npz      # fast physics
~/hb/bin/python kit/ppo.py events/hurdle/event.py --out /tmp/h2 --hours 1 --init /tmp/h/policy.pt --std 0.2 --ent 0 \
    --steps 64 --batch 4096 --set START=0.38 FAST=false                                                     # exact physics
```

The numbers below came from the staged settings in the rounds table, not from a single run of these two commands.

## Rounds

| Round | Change | Practice seeds, official referee |
|---|---|---|
| 0 | sprint starter, unchanged | 60 (h1, seeds 0-3), 4 falls of 4 |
| 1 | bar height follows success, restarts from own run-ups, 11 minutes of training | 212 (h1, seeds 0-7), 8 falls of 8, 2 to 5 bars |
| 2 | same, 24 minutes | 521 (h1, seeds 0-7), 7 falls, 4 to 10 bars; with hands 121 |
| 3 | one policy for both robots: half the cores practise with the hands' weight; 80% of bars at full height; 7 more minutes | **796** (h1, seeds 0-7), 1 fall, ten bars in every run; with hands 346, 7 falls, 2 to 10 bars |
| 4 | lost bets with hands traced to the hands striking the robot's own thighs, which practice had switched off; limbs now collide in practice; 7 more minutes | **822** (h1, seeds 0-7) and **911** (h1hand, seeds 0-7), no falls, ten bars in all 16 runs |
| 5 | video and contacts showed a foot landing on top of 2 to 8 of the ten bars: allowed, but a step and not a hurdle. A touch now costs 4 a tick and a touched bar earns nothing; less noise (0.25); 18 more minutes | **834** (h1, seeds 0-11) and **919** (h1hand, seeds 0-11), no falls, ten bars in all 24; touched 1.9 and 3.5 bars per run |
| 6 | 11 more minutes on the fast physics: fewer touches, but 7 falls in 24 under the referee. Not kept: it had learned the practice physics | 779 and 475 |
| 7 | the referee's own time step in practice (`FAST=false`), 8 minutes | 824 and 914 (seeds 0-9), no falls, touched 2.1 and 2.5 |
| 8 | practice bars of up to 44 cm that the policy is told are 37.5; 20 minutes | **837** and **921** (seeds 0-9), no falls, touched 1.0 and 1.0 |
| 9 | 16 more minutes of the same | **845** and **924** (seeds 200-239, 40 runs each), no falls, ten bars in all 80, touched 0.2 and 1.0 |

What the rounds taught: model limb-to-limb contact as soon as the robot has hands; a cheap penalty turns an obstacle into a
step; finish on the referee's time step, because more practice on the fast one made it worse; and practise over bars taller
than the real ones.
