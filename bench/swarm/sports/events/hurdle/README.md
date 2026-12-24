# Hurdles

HumanoidBench `hurdle`: ten solid bars, 37.5 cm high, one every 7 m, at 5 m/s for 20 s. Pass mark 700; best published
average 126 (DreamerV3, robot with hands). No human motion data: the policy learned from the reward alone.

Work in progress.

## Rounds

| Round | Change | Practice seeds, official referee |
|---|---|---|
| 0 | sprint starter, unchanged | 60 (h1, seeds 0-3), 4 falls of 4 |
| 1 | bar height follows success, restarts from own run-ups, 11 minutes of training | 212 (h1, seeds 0-7), 8 falls of 8, 2 to 5 bars |
| 2 | same, 24 minutes | 521 (h1, seeds 0-7), 7 falls, 4 to 10 bars; with hands 121 |
| 3 | one policy for both robots: half the cores practise with the hands' weight; 80% of bars at full height; 7 more minutes | **796** (h1, seeds 0-7), 1 fall, ten bars in every run; with hands 346, 7 falls, 2 to 10 bars |
| 4 | lost bets with hands traced to the hands striking the robot's own thighs, which practice had switched off; limbs now collide in practice; 7 more minutes | **822** (h1, seeds 0-7) and **911** (h1hand, seeds 0-7), no falls, ten bars in all 16 runs |
| 5 | video and contacts showed a foot landing on top of 2 to 8 of the ten bars: allowed, but a step and not a hurdle. A touch now costs 4 a tick and a touched bar earns nothing; less noise (0.25); 24 more minutes | **834** (h1, seeds 0-11) and **919** (h1hand, seeds 0-11), no falls, ten bars in all 24; touched 1.9 and 3.5 bars per run |
| 6 | 18 more minutes on the fast physics: fewer touches, but 7 falls in 24 under the referee. Not kept: it had learned the practice physics | 779 and 475 |
| 7 | the referee's own time step in practice (`FAST=false`), 8 minutes | 824 and 914 (seeds 0-9), no falls, touched 2.1 and 2.5 |
| 8 | practice bars of up to 44 cm that the policy is told are 37.5; 20 minutes | **837** and **921** (seeds 0-9), no falls, touched 1.0 and 1.0 |
| 9 | 16 more minutes of the same | **845** and **924** (seeds 200-239, 40 runs each), no falls, ten bars in all 80, touched 0.2 and 1.0 |
