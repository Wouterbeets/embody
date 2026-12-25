# The robot and the job

A simulated walker with 12 motors, two legs and a rigid upper body, has to follow a route for 40 seconds. You write its controller.

## What you write

`body/controller.py` with a class `Controller`. It is made once per trial, with no arguments. `act(state)` is then called 500 times a second and
returns 12 motor commands, each between -1 and 1. Returning `None` keeps the last command for up to 0.1 s; after that the motors go limp.
The world waits for your answer, but the controller may use 120 s in all per trial, so keep `act` under about 2 ms on average. Python 3 with numpy. You may
write C: `cc` exists on the machine that runs trials, and `body/` is writable there (compiled `.so` files are not copied along, so build them when the controller
starts). If the controller has an attribute `note` (a string or a small list), it is
written to the trial's log together with the state every 0.1 s. That is the way to get your own numbers out.

`act` gets the state it is handed and nothing else: no reading of the seed, the family, the simulator or other files.

## State

A dict: `t` (tick, 500 per second), `x y z` (m), `vx vy vz` (m/s, world frame), `roll pitch yaw` (rad), `wx wy wz` (rad/s, body frame), `q` and `dq` (12 joint
angles in rad and speeds), `contact` ([left, right] whatever the order of the joints, 1 when that foot touches the floor), `goal` ([x, y] of the next waypoint), `status` (`"ok"`, or
`"down"` after a fall). Everything carries a little sensor noise.

x points forward, y left, z up. All rotations are right-handed: positive pitch leans forward, positive roll leans to the right.

## Joints, in the order of `q`, `dq` and the commands

| index | joint | axis | range, degrees | torque at command 1, Nm |
|---:|---|---|---|---:|
| 0 | right ankle roll | x | -15 to 15 | 60 |
| 1 | right ankle pitch | y | -45 to 45 | 95 |
| 2 | right knee | y | -5 to 115 | 240 |
| 3 | right hip pitch | y | -75 to 55 | 240 |
| 4 | right hip roll | x | -28 to 28 | 190 |
| 5 | right hip yaw | z | -25 to 25 | 120 |
| 6 | left ankle roll | x | -15 to 15 | 60 |
| 7 | left ankle pitch | y | -45 to 45 | 95 |
| 8 | left knee | y | -5 to 115 | 240 |
| 9 | left hip pitch | y | -75 to 55 | 240 |
| 10 | left hip roll | x | -28 to 28 | 190 |
| 11 | left hip yaw | z | -25 to 25 | 120 |

Each joint has damping 1.8 Nm s/rad and armature 0.08. Hips sit 0.105 m to each side and 0.05 m below the pelvis position. The thigh is 0.48 m long and the shin 0.36 m. The foot box reaches 0.1 m ahead of the
ankle and 0.053 m behind it, 0.11 m wide, with the sole 0.06 m below the ankle. The upper body with the pelvis weighs about 41.6 kg, a thigh 6.1, a shin 4.1, a foot 1.6.
Because y is the pitch axis, a positive hip pitch swings the leg back and a positive knee angle bends the knee normally.

Nothing is instant: torque follows a command with a time constant of 2 to 8 ms, and the state you are handed is 2 to 8 ms old. Both are fixed within a trial, differ between trials, and are not told.

## A trial

- The robot starts standing at the origin with hip pitch, knee and ankle pitch near -0.12, 0.24, -0.12 and pelvis height about 0.955.
- The next waypoint appears once the robot is within 1 m of the present one. Waypoints are 3 to 6 m apart, and the route bends.
- A fall is a pelvis height under 0.52 m, or roll or pitch beyond 1.05 rad. The robot then lies limp for 2 s and is stood up again where it lay.
- The first 10 s are clean. Then one kind of trouble arrives, by family: `weak_knee`, `shove`, `payload`, `ice`, `imu_bias`, `new_firmware`. What exactly
  happens is not documented, and the controller is not told.

## Score

`(share of the time upright) * (progress / 80 m)`, where progress is the distance gained towards each next waypoint, less any distance lost, kept between 0 and 80 m.
So standing still earns nothing, and full marks need 2 m/s along the route for the whole trial. The mean over all six families counts, equally weighted.

- **Sliding doesn't pay.** Progress made while the feet that carry the robot slide over the floor faster than 0.8 m/s (weighted by load, mean of the last half second under load) is not counted.
- **Two ceilings.** A controller is refused, whatever it scores, if its mean `slide` over all trials is above 0.48 m/s (the same sliding speed, averaged over the whole trial) or its mean `effort` is above 0.20
  (the mean square of the 12 motor commands while upright).
- Falls are also counted.

Every practice result line shows `slide`, `effort`, and how many metres of the progress were made sliding.

## Practice

`python3 practice.py status` shows what is left of the budget. `python3 practice.py check` loads `body/` and calls `act` a few thousand times on a made-up standing
state: free, no physics, catches crashes. `python3 practice.py run shove:7 ice:12 ...` runs real trials, one per `family:seed`, two at a time, prints a result line for each
and puts the log in `logs/`. Seeds are whole numbers from 0 to 499999. A trial takes 15 to 30 s. A trial that crashes still costs one.
