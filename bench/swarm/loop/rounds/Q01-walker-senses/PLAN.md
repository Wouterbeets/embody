# Q01 plan, written before any scoring

Track `robo12`, champion `06ce0d75`. It holds 0.50 (upright all the time, no net progress) wherever its senses work, so the
target is about 0.45 or better on `new_firmware` and `imu_bias`, with no other family more than 0.02 worse.
Comparisons use the standard practice trials, 8 per family, 48 in all. Tuning uses other seeds.

| Arm | One idea | Why it might work | Drop it if |
|---|---|---|---|
| A0 `names` | Hard-coded readers for formats 2 and 3 | The strongest simple rival: nothing can beat it on these formats | never, it is the yardstick |
| A1 `meaning` | Find each field by value: it must continue the last known reading, positions must be the integral of their speeds, and noise must look the same. Units come from a short list | The world changes names and units, not physics | it is more than 0.02 below A0, or fails on invented formats |
| B `tilt` | Integrate the honest gyro. A jump in reported tilt that the gyro did not feel is bias: subtract it from then on | Gyro noise of 0.015 rad/s drifts only about 0.004 rad in 30 s, the smallest bias is 0.03 | `imu_bias` gains less than 0.05 |
| B2 `tilt-legs` | Read tilt from a flat stance foot and the leg angles | Needs no memory of the moment the bias began | it is noisier than B; then say when it would still be needed |
| C | A1 and B together | They touch different moments | the pair loses more than 0.02 to either part in its family |

**Invented formats.** A generator renames, nests, shuffles, changes units and signs, and adds decoy fields. It is written apart
from the reader. Measured: share of fields read correctly after 1, 25 and 250 ticks, and the closed-loop score. Then formats a
renaming rule should not be able to read (quaternion for angles, a missing field, a silent unit change), to find where a mind is needed.

The body sees only the state it is handed. No kit is edited.
