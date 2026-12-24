# None, each sense alone, all together: written before the runs

- **One body, five arms.** `make_body.sh` puts every module into the K54 champion; the arms differ only in what is on the wire: nothing; `lidar,imu`; `wrist`; `tactile`; all four.
- **Fresh kitchens.** Seeds 300 to 339 of `plain_kitchen.py`, used by nobody before. MuJoCo 3.3.1, 90 simulated seconds each.
- **Main number.** Kitchens finished (object in the basin for a second, hand away), each arm against nothing, exact two-sided sign test on the kitchens that differ. Also: finished at the first try, median time, falls.
- **Lidar is a different kind of arm.** With it the body loses the simulator's exact pose and beams and must work them out. It passes if it finishes at most 4 kitchens fewer; it is not expected to win.
- **Wrist and touch pass** if they finish more kitchens than nothing with p < 0.05. **All** is compared with nothing, and with the best single sense.
- With 40 kitchens a small gain cannot be told from luck; it will be called that.

**Changed before any result was used.** Three faults in the kitchen, all repaired; every run made before the repairs is thrown away and played again.

1. The G1's waist joints were 9 and 10 mm off the robot the body was built for, so the head camera and the lidar sat 10 mm too low.
2. The first repair of that put the camera inside the shell of the head, which blinded it. The shell is now transparent to it. (The arms had reached 14 kitchens by then: 12, 11 and 12 finished with a blind head, nearly all on a late try.)
3. Lidar beams could look through the worktop's edge (`mj_multiRay` with a body left out, MuJoCo 3.3.1). They are now cast one at a time.
