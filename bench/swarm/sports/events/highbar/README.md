# High bar (`h1strong-highbar_hard-v0`)

No human motion data. In progress. Hang from the bar, swing up, and stand on the hands above it. Pass mark 750;
the best published final average in the benchmark's `logs/main_results.json` is 36 (PPO), then DreamerV3 at 8.

- `bar.py`: the official model, and a copy for training without fingers, about 18 times faster per physics step.
- `event.py`: six commands drive both sides alike; observation, start states and training reward.
- `body.py`: facts and bets for the referee.

## Rounds (dev seeds)

| Round | What failed | Change | Score |
|---|---|---|---:|
| 1 | Kipping pushed the bar out of the palms after about 2 s | charge for grip load, nearly straight arms, smoother commands | 7 |
| 2 | Training scored 460 from the hang, the official model 43: there the thighs hit the pelvis at 0.46 rad (the joint allows 2.53) and the fist resists twisting, and the copy had neither | same thigh limits, palms hinged to the bar, drag that grows with grip load; the same commands now give the same swing for 5 s | 43 |
