# Hurdles

HumanoidBench `hurdle`: ten solid bars, 37.5 cm high, one every 7 m, at 5 m/s for 20 s. Pass mark 700; best published
average 126 (DreamerV3, robot with hands). No human motion data: the policy learned from the reward alone.

Work in progress.

## Rounds

| Round | Change | Practice seeds, official referee |
|---|---|---|
| 0 | sprint starter, unchanged | 60 (h1, seeds 0-3), 4 falls of 4 |
| 1 | bar height follows success, restarts from own run-ups, 11 minutes of training | 212 (h1, seeds 0-7), 8 falls of 8, 2 to 5 bars |
