---
track: robo12
claim: The telemetry changes its layout once, mid-trial, and two new layouts cover everything seen
status: practice
evidence: 24 scored new_firmware trials of two bodies that read all three layouts: no trial lost to reading
breaks: a fourth layout turns up: none was seen in 120 practice trials
---
Only the state message changes. Commands and physics stay the same. It happens once, between 10 and 16 s, and which layout comes depends on the seed. A dot below means nesting. The `status` key is gone in both, so a body
that tests `status` goes limp for good.

- Layout "2.0": `seq` (tick), `state` ("ok" or "down"), a nested `base` with `base.pos`, `base.vel`, `base.rpy`, `base.gyro` (three numbers each, same units and order as before), `joints.pos` and `joints.vel` (12 numbers, same order), `feet.L`, `feet.R` (0 or 1), `nav.goal`.
- Layout "3.1": `seq`, `state` ("OK" or "DOWN", capitals), `imu.roll_deg`, `imu.pitch_deg`, `imu.yaw_deg`, `imu.gyro_dps` (three, degrees per second), `odom.x_m`, `odom.y_m`, `odom.z_m`, `odom.v_mps` (three, world frame as before), `joints.<name>.pos_deg` and `.vel_dps` with the names `l_` or `r_` plus `hip_yaw`, `hip_roll`, `hip_pitch`, `knee`, `ankle_pitch`, `ankle_roll`, `feet.left`, `feet.right` (true or false), `nav.waypoint`.

Convert to radians and to one internal state on the first line of `act`. Then this family is a clean trial and scores as high as the body can walk: 0.88 at 1.6 m/s, 0.95 at 1.9 m/s.
