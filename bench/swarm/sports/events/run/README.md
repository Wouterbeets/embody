# Sprint

HumanoidBench `run`: 5 m/s for 20 s from a standing start. Pass mark 700, best published average 634 (DreamerV3, robot with
hands). No human motion data: the policy learned from rewards alone.

| Seeds 1000 to 1009, official referee | Mean | Lowest | Falls | Bets kept |
|---|---:|---:|---:|---:|
| `h1hand` (hands, as published) | **930.7** | 930.3 | 0 of 10 | 218 of 218 |
| `h1` (no hands) | **867.0** | 866.0 | 0 of 10 | 218 of 218 |

The same policy runs both robots. The score with hands is higher because the reward averages motor effort over all motors, and the
42 hand motors do almost nothing.

## Rounds

| Round | What failed | Change | Practice seeds: hands / no hands |
|---|---|---|---:|
| 1 | first bet lost: 5 m not reached in 3 s | 6 minutes of training, then 9 more | 902 / 847 |
| 2 | speed dips below 5 m/s | train for 5.4 m/s | 100 / 861 |
| 3 | falls with hands on; blamed on their weight | practise with the hands' weight | 17 / 869 |
| 4 | the real cause: the hand hits the thigh, which practice physics had switched off | keep the hands clear, start again from round 3 | 12 / 123 |
| 5 | limbs still passed through each other in practice | start from round 1 with self-contact on | **931 / 868** |

Round 3 is the lesson: the first explanation was plausible, wrong, and cost a training run. Listing the contacts took one minute.
