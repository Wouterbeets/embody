# Wobble board: `balance_simple` and `balance_hard`

The robot stands on a 30 cm x 110 cm board on a ball. In the hard event the ball rolls too. Touching the floor, or the
ball, with the robot or the board ends the episode. No human demonstrations or motion capture are used.

SCORES

## How it plays

`body.py` has two skills, both small networks that read the benchmark's own `qpos` and `qvel`, written in the robot's
heading frame around the ball (`event.py`).

- **catch**: the official start puts the weight 7 cm behind the ball. Bet: within a second it is over the ball.
- **hold**: the weight is over the ball. Bet: half a second later it still is, head up and board off the floor.

## Rounds

Scores are development seeds, H1 without hands unless noted. "Practice" is the trainer's faster physics.

| Round | What failed | What changed | Score |
|---|---|---|---:|
| 1 | Plain PPO from the official start: 1.2 s to 1.6 s of balance after 2.5M steps | | |
| 2 | LQR around a balanced pose (`lqr.py`): falls within a second, even with four-point feet in the design model. The benchmark's foot mesh touches the board at one point that jumps between heel and toe | dropped | |
| 3 | | Training wheels: a spring on the board that each practice world loses as it copes. Gone after 5M steps | 598 |
| 4 | Falls at 9 to 19 s: the soles creep on the board until a foot is off centre | practice from drifted states, cost on creeping | 665 |
| 5 | Less exploration noise alone made it worse | reverted | 310 |
| 6 | 926 in practice, 655 on the referee | The practice physics had no self-collision, and the upper arms rest on the torso. That contact is now simulated (`BUMP`), the creep cost is linear | 724, with hands 854 |
| 7 | All early falls are in the first two seconds | separate catch skill, trained on the opening only: no gain | 623, with hands 856 |
| 8 | Practice caught 100%, the referee 71%: the legs hit each other in the catch | every robot part collides in practice too | 848, with hands 912 |
