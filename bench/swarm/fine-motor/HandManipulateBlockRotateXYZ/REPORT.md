# BlockRotateXYZ: work in progress, nothing confirmed yet

Published (last step, reinforcement learning from state): 92% without touch, 93% with 92 touch sensors.

| body | development score |
|---|---:|
| no touch, reflex after 6.5M practice steps, planner episodes mixed in | 54% of 100 |
| touch, reflex after 3.5M practice steps, no planner | 61% of 100 |

These two are not a touch comparison: the practice recipes differ. A no-touch run with exactly the touch run's recipe has started.

The skill comes from off-policy practice in the task's own simulator (`../inhand/practice.py`), the same family of method as the
published numbers. No demonstrations. The planner (`../inhand/plan.py`) resets the simulator and is used in practice only.
What the code around it adds: the block's 24 symmetries are folded away, fingertip positions are given relative to the block,
and the sign of the quaternion is kept. That sign matters: 20% of starts need a turn of more than 180 degrees to score.
