# Q01: lying sensors and new telemetry

**Track** `robo12`. **Why** The first champion scored worst on `new_firmware` (0.24) and `imu_bias` (0.34).

**Known.** Firmware 2 and 3 rename and nest every field, and 3 switches to degrees. An unknown format makes the champion go limp, so it falls until
the end of the trial. The tilt bias is constant from its onset, 0.06 to 0.12 rad in pitch and half that in roll, while the gyro stays honest.

**Do.** Two separate ideas, scored separately, then together:
1. Read any of the three formats. Better: recognise fields by what they must equal (continuity with the last known reading), so a fourth
   format never seen before would also work. Test that with formats you invent.
2. Estimate the tilt bias from gyro, foot contact and leg angles, and subtract it.

**Target.** `new_firmware` and `imu_bias` within 0.05 of the champion's `payload` score, with no family more than 0.02 worse. 48 practice trials per comparison.

**Extra finding wanted.** Does the body need a mind for the renamed fields, or is a rule enough? Say what the rule can't handle.
