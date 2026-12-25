The entry is `body/controller.py`: pure Python, about 0.15 ms per call. It walks reliably at about 1.4 m/s; expect a mean of roughly 0.6.

**What it does**
- The stance leg turns a wanted body force and moment into joint torques.
- The swing foot is placed by capture point, with inverse kinematics.
- It compensates for swing reactions, a tipping foot, IMU bias, a weak knee and floor slip.
- It converts both `new_firmware` state layouts seen (2.0 and 3.1). An unreadable state makes it hold the last command.

**Practice scores** (all 60 trials, 17 of 40 minutes)

| Version | Trials | Falls |
|---|---|---|
| Top speed 1.6 | weak_knee:2 0.683, ice:2 0.642, shove:1 0.683 | 0 |
| Top speed 1.75, rejected | new_firmware:4 0.343, imu_bias:5 0.284 | 4 and 5 |
| Top speed 1.55, the basis of the entry | imu_bias:5 0.657, new_firmware:4 0.472 | 0 and 2 |

In the 1.55 trials, slide was at most 0.20 and effort at most 0.08.

**Not tested**
- After the last trial I raised the initial slip estimate, which slows the start slightly, and added the hold-last-command guard. Both passed only `check` and a log replay.
- `payload` was last run on an earlier version: 0.519, 2 falls.
- Each late version had only two or three trials, so the falls estimate is rough.

**What I wish I had known**
- Above about 1.6 m/s, yaw instability from the swing leg causes most falls. A tipping stance foot loses its grip against yaw, so keep it flat first.
- The legs collide, so narrow steps fail.
- `new_firmware` changes the state layout mid-trial.
- Two sign errors of mine (speed integral, foot-spin damping) cost about 20 trials.
