# Microwave: what I had when I stopped (17:00 UTC, 24 December)

Nothing opens a door yet. This is geometry, one failed reach test and a plan.

**Geometry** (`survey.txt`, kitchens 1-5 and 7-11, from the simulator, so for benches only; x is measured from the hinge). All doors hinge on the left and open 1.57 rad. The handle is a vertical bar 0.50 to 0.62 m from the hinge, 2 to 5 cm wide, with 1.5 to 3 cm between bar and door: tight for a finger. Bar from about z 1.35-1.50 up. The door's lower edge is at 1.32-1.43. In kitchens 13, 15, 17, 21, 22, 23 the whole thing sits lower, about 0.94-1.1 m. In 2, 4, 7, 9, 10 a housing hides the lower edge, so the cabinet trick (finger under the edge) does not work there.
The door weighs 11-23 kg, has 1 Nm of friction and no spring: about 4 N at the handle moves it and it stays where it is left.

**Reach test** (`mwpose.py`, `pose_k1.txt`, `pose_k2.txt`): right hand with the palm toward the door and fingers pointing right, so finger and thumb pads close on both sides of the bar. 16 postures each in kitchens 1 and 2. **None came closer than about 11 cm** (best: kitchen 1, roll 1.0, 14 cm off). The test itself is weak: in kitchen 2 the arms caught on the oven under the microwave while rising, so those rows say little. Not tried: left hand, lower grip, standing further left.

**Untested plan.** Grip or hook the bar with one hand and pull the door 30 cm out. Then bring the left index finger up from below behind the door and sweep it to 1.66 rad: `OpenLeaves._sweep` in `overhead.py` does this for cabinet doors. Stand in front of the free edge so the door swings past the head.

**Button task.** Success needs the right gripper on `start_button`, then the right hand more than 15 cm away for 500 ticks. Touching `stop_button` switches it off again.
