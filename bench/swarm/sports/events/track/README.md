# G1 track and field

100 m, standing long jump, running long jump and high jump for a simulated Unitree G1 with hands (1.3 m, 34.4 kg).
No published score exists for these, so the rules below were written before any tuning. No human motion data is used.
The running policy we start from was trained by reward alone in an earlier project (`bench/kitchen42/runs/10-merged-body`).

## Rules (written first)

**Robot.** `kit/g1.py` with `train=False`: real link shapes, self-contact, moving fingers, 2 ms steps. Torque is cut by Unitree's
measured torque-speed curves, so a joint cannot drive itself past its no-load speed. The body reads the true simulated state
(pelvis pose and velocity, joints, the fixed position of line and bar). Every 20 ms it sets joint targets.

**Every attempt is different.** The seed draws shoe grip (0.8 to 1.1), up to 1 kg more or less on the torso, motor strength
(95 to 105 %), start pose noise, 5 cm sideways and 0.05 rad of heading. Seeds 0 to 999 are for development, 1000 to 1009 for the score.

| Event | Rule | Score |
|---|---|---|
| 100 m | Standing start behind the line, clock starts with the first command. A foot outside the 1.22 m lane, or a fall before the line, is no result. | Time when the torso crosses 100 m |
| Standing long jump | Both feet behind the line, standing. One jump from both feet, which must leave the ground within 20 ms of each other: the first ground contact beyond the line ends it. | Line to the rearmost mark any body part makes from then until 1 s later (as in athletics: falling back costs distance) |
| Running long jump | As above with a run-up of at most 40 m, leaving the ground from one foot. | Same |
| High jump | A free 2 kg bar, 4 m long and 30 mm thick, rests on two pegs. Run-up at most 15 m, leaving the ground from one foot. No mat. Good if the whole robot passes and the bar still lies on its pegs 2 s later. | Highest bar cleared, 5 cm steps, three misses in a row and out |

Also reported for each jump, 2 s after landing: `stayed_up`, nothing but the feet ever touched the ground, and `standing_at_end`,
it is upright again, perhaps after going down on a knee. Every seed counts, failed ones too.

