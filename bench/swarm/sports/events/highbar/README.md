# High bar (`h1strong-highbar_hard-v0`)

No human motion data. In progress. Hang from the bar, swing up, and stand on the hands above it. Pass mark 750;
the best published final average in the benchmark's `logs/main_results.json` is 36 (PPO), then DreamerV3 at 8.

- `bar.py`: the official model, and a copy for training without fingers, about 9 times faster at its longer step.
- `event.py`: seven commands drive both sides alike; observation, start states and training reward.
- `body.py`: facts and bets for the referee.

## Rounds (dev seeds)

| Round | What failed | Change | Score |
|---|---|---|---:|
| 1 | Kipping pushed the bar out of the palms after about 2 s | charge for grip load, nearly straight arms, smoother commands | 7 |
| 2 | Training scored 460 from the hang, the official model 43: there the thighs hit the pelvis at 0.46 rad (the joint allows 2.53) and the fist resists twisting, and the copy had neither | same thigh limits, palms hinged to the bar, drag that grows with grip load; the same commands now give the same swing for 5 s | 43 |
| 3, 4 | Learned to hang still: a small swing pays almost nothing | none worked: fewer easy starts, then pay for energy | 14, 7 |
| 5 | Swung in training (260 from a still hang), hung still in the official model. There the feet hit the hands when the body folds; in the copy they passed through | pay for each gain in swing energy; start from small swings | 12 |
| 6 | Same policy, copy now with solid hands and legs that may spread: 446 in training, but the real grip slips after a few hard swings | | 27 to 188 |
| 7 | Trained on the official model with its real fingers at a 4 ms step, 25 minutes in: giant swings over the bar, but it does not stop in the handstand. 2 of 8 lose the grip | | 314 (8 seeds) |
