# Wobble board: `balance_simple` and `balance_hard`

The robot stands on a 30 cm x 110 cm board on a ball. In the hard event the ball rolls too. Touching the floor, or the
ball, with the robot or the board ends the episode. No human demonstrations or motion capture are used.

## Final score, seeds 1000 to 1009

The code was frozen in commit `5e10938` before these seeds were run, once. Pass mark 800.

| Event | Robot | Mean | sd | Min | Falls | Best published |
|---|---|---:|---:|---:|---:|---:|
| balance_simple | h1hand | **970** | 2 | 965 | 0 of 10 | 62 (SAC) |
| balance_hard | h1hand | **901** | 145 | 468 | 2 of 10 | 48 (TD-MPC2) |
| balance_simple | h1 | **878** | 66 | 683 | 1 of 10 | |
| balance_hard | h1 | **805** | 239 | 89 | 1 of 10 | |

Published averages are for the robot with hands. Every seed is in `results/`. Over 32 development seeds the same code
averages 958, 885, 906 and 823 in that order, so `h1` on the hard board is only just past the mark: about one opening in
ten is lost. Our training differs from the published runs: shaped rewards, assisted starts, and separate skills per
robot and board. The video shows plain balancing; the score does not come from a loophole in the reward.

## How it plays

`body.py` has two skills, both small networks that read the benchmark's own `qpos` and `qvel`, written in the robot's
heading frame around the ball (`event.py`).

- **catch**: the official start puts the weight 7 cm behind the ball. Bet: within two seconds the body is calm, meaning
  half a second with its weight over the ball and hardly moving.
- **hold**: the body is calm. Bet: half a second later its weight is still over the ball, head up, board off the floor.
  On the simple board a two-line rule pulls the feet back together when they drift apart.

`{simple,hard}[_hands]_{catch,hold}.npz` are the skills; `hard_hands.npz` serves as both.

## Rounds

Development seeds on the official scorer, `h1` unless noted. "Practice" is the trainer's faster physics.

| Round | What failed | What changed | Score |
|---|---|---|---:|
| 1 | Plain PPO from the official start: from 1.2 s to 1.6 s of balance in 2.5M steps | dropped | |
| 2 | LQR around a balanced pose (`lqr.py`) falls within a second. The foot mesh touches the board at one point that jumps between heel and toe | dropped | |
| 3 | | Training wheels: a spring on the board that each practice world loses as it copes. Gone after 5M steps | simple 598 |
| 4 | Falls at 9 to 19 s: the soles creep on the board | practice from drifted states, cost on creeping | 665 |
| 5 | Less exploration noise plus the weight of the hands made it worse | reverted | 310 |
| 6 | 926 in practice, 654 on the referee: practice had no self-collision, but the upper arms rest on the torso | that contact is simulated | 724, hands 854 |
| 7 | The remaining falls are mostly in the opening | separate catch skill | 623, hands 856 |
| 8 | Practice caught 100%, the referee 71%: the legs hit each other in the catch | every robot part collides in practice | 848, hands 912 |
| 9 | Hard board: holds when started balanced, tips over within 1.5 s from the official start | start up to 7 cm nearer to balance; each world earns its way back to the official start | hard 509, hands 926 |
| 10 | The same skill is much better with hands: their weight helps | a hard catch for `h1` alone | hard 781 |
| 11 | One network for opening and hold wavers from minute to minute. Switching to hold as soon as the weight is over the ball, mid-swing, loses the catch | switch only when calm | hard 823 |
| 12 | Simple board, `h1`: the feet still drift fore and aft, whatever the training cost | the stance rule in `body.py`: practice hold 844 to 905 | simple 906 |

Later snapshots of a run were often worse than earlier ones, so snapshots were saved every minute and chosen by playing
them on the exact physics from development starts.

## Train and score

```sh
B='BUMP=["torso","shoulder","elbow","hip","knee","ankle","pelvis"]'
python kit/ppo.py events/balance/event.py --out /tmp/a --hours 0.5 --gamma 0.99 --std 0.3 --kl 0.016 --set "$B"      # training wheels
python kit/ppo.py events/balance/event.py --out /tmp/b --hours 0.7 --gamma 0.99 --init /tmp/a/policy.pt --std 0.2 --warm 5 \
  --set "$B" 'MODEL="h1_pos_balance_hard"' HELP=0 HEAD_START=0.07 EASY=0 HORIZON=150 SLIDE=0.05                       # hard catch
python kit/referee.py events/balance/body.py --env h1hand-balance_hard-v0 --seeds 0:32
```

These are the shapes of the runs, not a one-command reproduction: the skills came from the chain of rounds above.
