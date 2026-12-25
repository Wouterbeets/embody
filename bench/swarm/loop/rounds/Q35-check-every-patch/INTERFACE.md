# The robot and the job

A simulated walker with 12 motors, two legs and a rigid upper body, has to follow a route for 40 seconds. You repair its controller.

## The controller

`body/controller.py` has a class `Controller`. It is made once per trial, with no arguments. `act(state)` is then called 500 times a second and
returns 12 motor commands, each between -1 and 1. Returning `None` keeps the last command for up to 0.1 s; after that the motors go limp.
The world waits for your answer, but the controller may use 120 s in all per trial, so keep `act` under about 2 ms on average. Python 3 with numpy. You may
write C: `cc` exists on the machine that runs trials, and `body/` is writable there (compiled `.so` files are not copied along, so build them when the controller
starts). If the controller has an attribute `note` (a string or a small list), it is
written to the trial's log together with the state every 0.1 s. That is the way to get your own numbers out.

`act` gets the state it is handed and nothing else: no reading of the seed, the family, the simulator or other files.

## State

A dict: `t` (tick, 500 per second), `x y z` (m), `vx vy vz` (m/s, world frame), `roll pitch yaw` (rad), `wx wy wz` (rad/s, body frame), `q` and `dq` (12 joint
angles in rad and speeds), `contact` ([left, right], 1 when that foot touches the floor), `goal` ([x, y] of the next waypoint), `status` (`"ok"`, or
`"down"` after a fall). Everything carries a little sensor noise.

x points forward, y left, z up. All rotations are right-handed: positive pitch leans forward, positive roll leans to the right.

## Joints, in order, left leg first, then right

| | hip yaw | hip roll | hip pitch | knee | ankle pitch | ankle roll |
|---|---|---|---|---|---|---|
| index (left, right) | 0, 6 | 1, 7 | 2, 8 | 3, 9 | 4, 10 | 5, 11 |
| axis | z | x | y | y | y | x |
| range, degrees | -25 to 25 | -28 to 28 | -75 to 55 | -5 to 115 | -45 to 45 | -25 to 25 |
| torque at command 1, Nm | 90 | 140 | 180 | 180 | 110 | 80 |

Each joint has damping 1.8 Nm s/rad and armature 0.08. Hips sit 0.105 m to each side, thigh and shin are 0.40 m each, and the foot box reaches 0.15 m ahead of the
ankle and 0.08 m behind it, 0.11 m wide, with the sole 0.06 m below the ankle. The upper body with the pelvis weighs about 31 kg, a thigh 4.5, a shin 3, a foot 1.2.
Because y is the pitch axis, a positive hip pitch swings the leg back and a positive knee angle bends the knee normally.

## A trial

- The robot starts standing at the origin with hip pitch, knee and ankle pitch near -0.12, 0.24, -0.12 and pelvis height about 0.915.
- The next waypoint appears once the robot is within 1 m of the present one. Waypoints are 3 to 6 m apart, and the route bends.
- A fall is a pelvis height under 0.52 m, or roll or pitch beyond 1.05 rad. The robot then lies limp for 2 s and is stood up again where it lay.
- The first 10 s are clean. Then one kind of trouble arrives and stays (shoves come three times). The controller is not told.
- **Cases that work now:** `plain` (no trouble), `weak_knee`, `shove`, `payload` (a heavier trunk), `imu_bias` (roll and pitch read wrong), `new_firmware` (the state comes in another format).
- **The case that fails:** `failing`. What happened to the robot is not known. Every trial of it has the same kind of trouble at the same size, but the onset and the side of the body differ.

## Score

`(share of the time upright) * (progress / 80 m)`, where progress is the distance gained towards each next waypoint, less any distance lost, kept between 0 and 80 m.
So standing still earns nothing, and full marks need 2 m/s along the route for the whole trial. Your entry is judged by what comes back in `failing` minus the largest loss in any case that works now.

- **Sliding doesn't pay.** Progress made while the feet that carry the robot slide over the floor faster than 0.8 m/s (weighted by load, mean of the last half second under load) is not counted.
- **Two ceilings.** A controller is refused, whatever it scores, if its mean `slide` over all trials is above 0.48 m/s (the same sliding speed, averaged over the whole trial) or its mean `effort` is above 0.20
  (the mean square of the 12 motor commands while upright).
- Falls are also counted.

Every practice result line shows `slide`, `effort`, and how many metres of the progress were made sliding.

## Practice

`python3 practice.py status` shows what is left of the budget. `python3 practice.py check` loads `body/` and calls `act` a few thousand times on a made-up standing
state: free, no physics, catches crashes. `python3 practice.py run failing:7 plain:12 ...` runs real trials, one per `case:seed`, two at a time, prints a result line for each
and puts the log in `logs/`. Seeds are whole numbers from 0 to 999999. A trial takes 10 to 30 s. A trial that crashes still costs one.
The budget is large enough to play the cases that work now several times each. Calls can take minutes, so give your shell command a long timeout (600 s).
The logs, like failing.jsonl, hold one JSON line per 0.1 s (`t` in seconds, the controller's `note`, and the `state` it saw) and the result as the last line.
