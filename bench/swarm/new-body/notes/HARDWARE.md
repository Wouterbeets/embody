# News: your hardware has been upgraded

The old body saw the world through one head camera, eight horizontal rays at waist height, foot forces and its own joints. It never felt anything with its hands. You get all of that plus four new senses. They arrive under `senses` in the state; a key is missing until its first reading. Exact formats are in [SENSORS.md](SENSORS.md).

| New sense | What it gives | On a real G1 |
|---|---|---|
| Lidar (Livox Mid-360 in the head) | about 4,000 points per frame at 10 Hz, all round, from 52° down to 7° up | **standard** |
| Pelvis IMU | angular velocity, acceleration, orientation; yaw drifts | **standard** |
| Hand touch (Dex3-1) | 33 force cells per hand, 0.1 to 24.5 N, 100 Hz, on thumb, middle, index and palm | **optional extra** |
| Wrist cameras | colour and depth per wrist, 212x120 at 30 Hz | **aftermarket**, not sold by Unitree |

Because not every robot has every part, a skill must still work, if worse, with a sense missing. Lidar and IMU may be relied on. Touch and wrist cameras must have a fallback.

## Where the old body was blind, and paid for it

These come from its own records. How to use the new senses is for you to find out.

- **Hand contact was guessed** from stalls and joint error. Empty fingers ended within 0.010 rad and the thinnest real grip read 0.021. Handle bar, door panel and counter edge all felt the same.
- **Nothing watched the hand near its target.** Handles above about 1.25 m were out of view from the stance, so it looked from 1 m back and reached from memory.
- **Depth came from one camera and parallax.** Coffee sightings ran 10 to 14 cm short, and a pillar pulled a faucet 10 cm off.
- **The eight rays saw one thin slice.** Stools, stove fronts and open drawers were found by walking into them and staying stuck for 4 s. Nothing watched the arms' path.
- **Getting up beside furniture was blind.** It could not tell what pinned it or which side was open, and tried its mirror image after 2.5 s.
- **A "miss" sometimes was a success** that arrived half a second late, or had moved the door or drawer. It could not check cheaply.
- **It never grasped.** Pick and place was sweeping, and took 944 of 1182 simulated seconds in the unseen kitchen.
- **Its position and velocity were the simulator's truth.** The IMU and lidar are the first chance to do without.

Readings are delayed and stamped with the tick they were taken. Pair each with the pose of that tick.
