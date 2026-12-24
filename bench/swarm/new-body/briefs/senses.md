# Brief: senses
Grow perception from lidar, IMU and wrist depth. Cards: detector, tracks_and_depth, looking, obstacles, navigation. Senses: `sensors/SENSORS.md`, `g1_senses.py`, `plain_kitchen.py`.
Deliver `where.py` (pelvis position, yaw and velocity from IMU, joints, feet and lidar, without the simulator's truth), `room.py` (floor, counter fronts and heights, free space, low obstacles) and `near.py` (what the wrist camera and touch say about the thing in front of the hand).
Bars, over 10 seeds of the plain kitchen: position within 3 cm and 1 degree after 60 s of motion; counter front within 1 cm; every obstacle over 10 cm found before contact. Say how each figure changes with the lidar off.
You need motion before a walking policy exists: replay a scripted pelvis path, or use `grow/walk-*` when it lands.
