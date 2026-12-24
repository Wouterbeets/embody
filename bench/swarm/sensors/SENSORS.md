# Extra senses for the simulated G1

`g1_senses.py` adds four senses to any compiled MuJoCo model that holds the G1 with Dex3-1 hands (menagerie or RoboCasa names).
It adds nothing to the model and never touches the physics.

```python
rig = SenseRig(model, data, senses=("tactile", "lidar", "wrist", "imu"), seed=0, out_dir="/dev/shm/senses")
state["senses"] = rig.step(tick)          # once per 2 ms tick, after the physics step
```

In RoboCasa pass `ray_groups` (geom groups the lidar may hit) and `scene_option` (the world's `_vopt`), and rebuild the rig whenever the scene reloads.
Each sense draws its noise from its own stream, so switching one on does not change another's readings.

## What the body receives

A key is missing until its first reading arrives. `tick` is when the reading was **taken**; it arrives later. Pair it with the pose of that tick.

| key | rate, delay | content |
|---|---|---|
| `senses.tactile` | 100 Hz, 4 ms | `l`, `r`: 33 forces in N per hand. Order: thumb pad 4, thumb tip 3, middle pad 4, middle tip 3, index pad 4, index tip 3, palm 4+4+4. Reads 0 below 0.1 N, stops at 24.5 N. |
| `senses.lidar` | 10 Hz, 20 ms | file of float32 x, y, z, age. Metres in the lidar's own frame; `age` is ms before `tick`, because a frame is swept over 100 ms. |
| `senses.wrist_l`, `wrist_r` | 30 Hz, 30 ms | file with RGB (h x w x 3 bytes), then depth (h x w uint16, 0.1 mm, 0 = none). 212x120. |
| `senses.imu` | 500 Hz | `gyro`, `acc` (pelvis frame), `quat` (w x y z; roll and pitch good to about 0.2 deg, yaw drifts). |

Files: 64-byte header `<IIQQIII` = magic, version, seq (bit 63 set while writing), tick, rows, cols, bytes; then the payload. `read_frame(path)` reads one.
In the same process, `rig.frames[name]` holds `(tick, array)`.

Lidar pose in `torso_link`: position (0.0002835, 0.00003, 0.428434), rpy (pi, 0.05112, 0). Wrist camera pose in `*_wrist_yaw_link`: `wrist_pose(cfg, side)`, MuJoCo camera axes, vertical field of view 58 deg.

## What the real robot offers

| sense | real part | fitted? | source |
|---|---|---|---|
| lidar | Livox Mid-360: 360 x (-7..52) deg, 200,000 points/s, 10 Hz, range noise 2 cm at 10 m and 3 cm at 0.2 m, blind below 0.1 m | standard | [Unitree](https://www.unitree.com/en/mobile/g1), [Livox](https://www.livoxtech.com/mid-360/specs) |
| hand cells | Dex3-1: 33 cells per hand in 9 arrays, 10 g to 2500 g | optional on the hand | [Unitree](https://www.unitree.com/Dex3-1/) |
| wrist cameras | none from the factory; Unitree's teleoperation kit describes a bracket for a RealSense D405 per wrist (87 x 58 deg, 7 to 50 cm, up to 90 fps) | aftermarket | [RealSense](https://realsenseai.com/products/stereo-depth-camera-d405/) |

**The lidar's mounting decides what it is good for.** Unitree's `rev_1_0` model has it upside down, so it sees 52 deg down and only 7 deg up: worktops, the floor near the feet, the front of the counter.
The older model has it upright, blind to all of that. The champion's own camera and link offsets match `rev_1_0`, so that is what is modelled. Check which one your robot is.

## Guesses

Marked `assumption` in the config classes. The ones that matter: where the cells sit on the finger (pad and tip are both put on the last link), how cells differ from each other (15 %),
all delays, the tactile rate, and where the wrist camera sits. The lidar casts 4,000 rays per frame, not 20,000, to save time.

## Cost per simulated second (one 2.1 GHz core, plain kitchen)

tactile 5 ms, IMU 40 ms, lidar 50 ms, wrist cameras about 2.4 s in software rendering (set `cfg.wrist.every = 50` for a third of that).

## A place to test without RoboCasa

`plain_kitchen.py` is a counter with a basin, two loose objects and a furnished room, all from `seed`. It speaks the same wire format as `bench/robocasa/world.py`, and the K54 champion runs in it unchanged: it gets up, walks to the counter and sweeps the object in.

```bash
pip install mujoco==3.3.1 numpy scipy                                 # the version the kitchen uses; 4.x refuses the joint settings
export MUJOCO_GL=egl G1_XML=/path/to/unitree_g1/g1_with_hands.xml      # or: pip install mujoco-menagerie
python plain_kitchen.py --body bench/kitchen60/runs/2-unknown-k54/body --seed 3 --log
python test_senses.py
```

The champion's eye was trained on RoboCasa pictures, so here a stand-in feeds it noisy sightings of what the head camera could really see. Compare bodies with each other here; these are not RoboCasa scores.
