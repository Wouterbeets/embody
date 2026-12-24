# Lidar pose: the body works out where it is

`whereabouts.py` + `lidar_map.c` replace what the simulator hands the champion for free: pelvis position, heading and speed, hand and foot places, and the eight waist beams.
They use the head lidar, the IMU, the joint angles and the foot loads. Foot loads still come straight from the simulator.

**Hook** (`motor.patch`, three lines): import `Whereabouts`, make `self.where = Whereabouts()` in `Body.__init__`, call `self.where.observe(state)` first in `Body.observe`.
Without `senses.imu` it does nothing: the hooked body then repeats the champion's run exactly (checked on seed 3).

**How:** speed comes from the IMU, pulled to what the loaded soles say. Each lidar frame is undistorted, matched to a voxel map and corrects the pose at the tick it was taken.
On waking it lies still for 0.3 s to build a first map, turn it square to the walls and find the floor. It cannot start while standing.

**Build:** `gcc -O3 -march=x86-64-v3 -ffast-math -shared -fPIC -o liblidar_map.so lidar_map.c -lm`

**Check:** `python eval_pose.py --body DIR --seed 3 [--mode legs|upright|noisy]`
