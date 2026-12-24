# Brief: walk-b
A second, independent attempt at walking (another copy, walk-a, uses plain PPO with a gait clock). Choose a clearly different method: for example a model-based stepper with learned corrections, an off-policy learner, or a symmetric network with a different reward. Cards: walking_policy, policy_training, whole_body_and_stance, falls.
Deliver `walk.py` (class `Walk`, `tick(state, vel) -> command`), weights, trainer.
Bar: `bench_loco.py --only push,walk`: the old body got 6/8 and 9/9. Beat it on pushes. The bench starts on the floor, so begin your trials from `World.reset_stand()` until a getup exists in `grow/getup/`.
