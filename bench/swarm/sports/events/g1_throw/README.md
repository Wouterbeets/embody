# G1 throwing

A simulated Unitree G1 with Dex3 hands throws a tennis ball for distance, a tennis ball at targets 3 to 8 m away, and
a light javelin. This is our own event, so there is no published score to compare with. No human demonstrations or
motion capture are used.

## Rules (written before tuning)

**Robot.** `mujoco_menagerie` G1 with hands, pinned in `setup.sh`, 1 ms steps, 0.25 ms while the object leaves the hand, infinitely deep floor. Each motor is
limited to Unitree's published torque, and the torque fades to zero at its published top speed (`rig.py`, `MOTOR`).
Above that speed a motor only brakes, and a throw in
which any leg, waist or arm joint passes its top speed by more than 5% before the release does not count (added after round 8, whose
search had learned to whip the wrist at 1.6 times its limit). Fingers can be flung open faster by the object itself.
**Object.** Tennis ball: 58 g, 67 mm. Javelin: 300 g, 69 cm, 25 mm shaft, small tail fins. It starts inside the closed
fingers and is held by contact and friction alone. There is no weld and no force on it except contact, gravity and air.
**Start.** Standing still behind the line x = 0, facing along x, front toe 5 cm behind the line.
**Noise per seed.** Object mass ±5%, friction 0.8 to 1.0, every motor's strength ±3%, every joint's start angle
0.01 rad (1 sigma).
**Foul (scores zero).** Any part of a foot past the line, or any other part of the robot on the ground, before 2 s
after landing; or a landing outside the ±14.46° sector (distance events only).
**Distance.** From the line, along x, to the object's first contact with the ground. The javelin must land point
first; its mark is where the point lands. Best and mean of the ten seeds are both reported, one throw per seed.
**Accuracy.** Each seed is six throws, one in each distance band 3-4, 4-5, 5-6, 6-7, 7-8 m and one anywhere in 3-8 m, at a random
bearing within ±15°. The target is a point on the ground. Error is the distance to it from the first contact. A hit is
within 25 cm (a 50 cm hoop). Report mean error, hits at 10, 25 and 50 cm, and fouls. A foul counts as a miss.
**What the body may read.** Its own joints, the pelvis pose and velocity, and the target. In the hand, the ball's position
comes from joint angles, not from the simulator.
