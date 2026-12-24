# Q08: late look and sensor clock, with real contact

**Why** An earlier campaign of toy worlds confirmed two ideas on fresh seeds: look again late in a reach (+0.151 in its own score), and work out when a camera frame was really taken
(+0.071, about +0.03 against a stronger rival). Neither has met contact physics. Its own reviewers said where each should fail.

**World.** `bench/swarm/sensors/plain_kitchen.py` (also in the shared folder under `swarm/sensors/`): a counter, loose objects and the real G1 model. It needs `mujoco==3.3.1` in its own virtual environment. The kitchen champion runs in it: seed 3 takes 25 s and ends with the object in the sink. If the
full task is too slow, build a standing reach-and-touch task from its robot, counter and objects.

**Arms.** One look before the reach. The late look at 60% of the reach. The late look with an assumed fixed delay, and with the estimated clock. A strong rival: keep looking all the way and trust old frames less.

**Trials.** Vary camera delay (30 to 300 ms), jitter, body sway while reaching, target height and side. Include the predicted failures: a delay of 0.3 s, where a late look should be worse than none, and very
small body errors, where it shouldn't matter.

**Measure** touches within 15 mm, objects knocked over, and time. 60 fresh trials per arm, paired, on seeds you haven't tuned on.

**Result wanted.** Which of the two the kitchen champion should adopt, with a patch against `bench/kitchen60/runs/2-unknown-k54/body` if either holds.
