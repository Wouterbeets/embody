# Powerlift (`h1hand-powerlift-v0`)

No human motion data. **The robot does not lift the bar.** The score comes from standing still beside it.

**Final: 346.8 on seeds 1000 to 1009** (346.7 to 346.8 on every seed, no falls, bar at 0.20 m throughout). It is a reward loophole, not a lift.

The reward is 0.2 x standing + 0.8 x a smooth function of the bar's height that already pays 0.19 for a bar lying on
the floor. A robot that only stands therefore gets about 347 of 1000, more than the best published final average
(254, DreamerV3, `logs/main_results.json`). Pass mark 800.

## Why it is hard

- The bar weighs 104 kg, because MuJoCo counts the drawn plates as well as the colliding ones. The robot weighs 53 kg.
- One shoulder gives 40 Nm, one elbow 18 Nm, a finger joint 1 Nm. A search over arm and trunk poses with the pelvis
  held in place found poses that carry the bar only with the trunk leaning back 45 degrees and the bar on the chest.
- A bar standing on one plate keeps its centre at 0.95 m by itself. With the robot standing beside it, that would pay about 0.67 a step.

## Tried

| Round | What | Result |
|---|---|---|
| 0 | stand still (`body.py`, policy from `events/stand`) | 347 on each of 8 dev seeds |
| 1 | `tip.py`: learn to push a nearly upright bar the rest of the way, then start lower and lower | learned to stand and let the bar fall |
| 2 | same, a dropped bar ends the lesson, 26 minutes | bar reaches near vertical from 72 to 76 degrees, then the robot falls and knocks it over |

Not tried to completion: getting one end off the floor, which is where any real attempt starts.
