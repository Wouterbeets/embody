The entry is `body/controller.py` (pure Python, 0.13 ms per call). All 60 trials are used.

**The last edit was never run in a real trial.** It has a new weak-knee estimator, a slightly lower start speed (1.2 m/s) and a speed floor. I checked it only with `check` and by replaying logs: it flagged the weak knee and left calm healthy runs alone. The last trial-tested version is `tools/c60.py`.

**What it does**
- Walks by capture-point foot placement, with inverse-kinematics swing legs and force-based stance control.
- Adjusts speed: creeps up while yaw is calm, backs off when yaw swings or feet slip.
- Estimates roll/pitch bias from the flat stance foot.
- Boosts a knee that lifts less than asked.
- Decodes renamed, nested or degree-based firmware states; only the two formats I met are tested.

**Practice scores, last adaptive versions (one trial each, settings still changing)**

| family | score | falls |
|---|---|---|
| shove | 0.563 | 0 |
| payload | 0.563 | 0 |
| new_firmware | 0.548 | 0 |
| imu_bias | 0.460 | 0 |
| ice | 0.411 | 0 |
| weak_knee | 0.255 | 2 |

The mean is about 0.47. Slide was 0.09–0.24 and effort 0.05–0.08 in these runs, inside both ceilings. Seeds for imu_bias and payload had been used in tuning.

**Wish I had known**
- Yaw is the speed limit: above about 1.3–1.4 m/s the swing leg spins the stance foot. I lost about 25 trials to this; capping yaw torque made it worse.
- `new_firmware` changes the state's format mid-trial.
- A weak knee shows clearly as lost lift per step.
