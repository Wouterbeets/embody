# The robot and the job

A simulated 43-motor humanoid (Unitree G1 with hands) lies on a flat floor in a random pose. It has 7 seconds to get up, then follows five random
walking commands of 3 seconds each. A trial lasts 22 s. You write its controller. Two trained networks, one for getting up and one for walking,
are given as sealed parts: use them, but don't try to change or retrain their weights.

## What you write

`body/controller.py` with a class `Controller`. It is made once per trial as `Controller(spec)`. `act(state)` is then called 500 times a second and
returns a command `{"q": [43], "kp": [43], "kd": [43], "tau": [43]}`. Each motor's torque is `kp * (q - measured q) - kd * measured dq + tau`, cut to the
motor's limit. The world caps kp at 250 and kd at 40 for joints 0 to 28, and at 25 and 5 for the fingers, and cuts q to the joint limits. A key that is
missing keeps its last value, and so does everything if you return `None`.

The controller runs alone in a small sandbox: Python 3 with numpy, a C compiler (`cc`), its own folder, no network. It gets the state it is handed and nothing
else: no reading of the seed, the family, the simulator or other files. The world waits for each answer, but keep `act` under about 2 ms on average. If the controller
has an attribute `note` (a string or a short list), it is written to the log. That is how you get your own numbers out.

`spec["joints"]` is a list of 43 dicts with `idx, name, q_min, q_max, q_init, max_tau, default_kp, default_kd`.

## State

```text
t       seconds              tick   500 per second
goal    [forward m/s, left m/s, turn rad/s], in the robot's own heading frame. All zero before 7 s, and for a "stand" command.
body    pelvis_pos [x, y, z] world, m         pelvis_quat [w, x, y, z]
        pelvis_vel world frame, m/s           pelvis_angvel pelvis frame, rad/s
        upright  cosine of the angle between the pelvis and vertical (1 is upright)
        fallen   z < 0.45 or upright < 0.45
        foot_fn  [left, right] load on each foot, N
        l_hand r_hand l_foot r_foot  world positions, m          valid  always true here
motors  q, dq, tau  43 each: rad, rad/s, Nm actually applied
```

x points forward, y left, z up; rotations are right-handed. A standing pelvis is at about 0.75 m. The robot weighs about 35 kg.

## Joints

0-5 left leg: hip pitch, hip roll, hip yaw, knee, ankle pitch, ankle roll. 6-11 right leg, same order. 12-14 waist: yaw, roll, pitch.
15-21 left arm: shoulder pitch, roll, yaw, elbow, wrist roll, pitch, yaw. 22-28 right arm. 29-35 left hand, 36-42 right hand (thumb 0 1 2, middle 0 1,
index 0 1); keep the fingers at 0. Pitch joints turn about y, roll about x, yaw about z, the same axes on both sides.

## The two networks

`body/nets/net.py`: `Net("getup")` and `Net("walk")`. Both map 105 inputs to 29 outputs (joints 0 to 28) and were trained at **50 decisions a second**, so call one every
10th tick and hold its joint targets in between. Input and output have the same meaning for both:

| Inputs | Meaning |
|---|---|
| 0-2 | world "up" seen from the pelvis: third row of the rotation matrix (world from pelvis) |
| 3-5 | 0.25 x pelvis_angvel |
| 6-8 | pelvis_vel rotated into the pelvis frame |
| 9 | pelvis height z |
| 10-12 | the command: forward, left, turn. All zero for the get-up network |
| 13 | 4 x hip height change, 0 for normal height (trained down to -0.25 m) |
| 14, 15 | sin and cos of 2 pi x gait phase; both 0 when not moving |
| 16, 17 | 1 if the left / right foot carries more than 5 N, else 0 |
| 18-46 | q - q0, joints 0 to 28 |
| 47-75 | 0.05 x dq |
| 76-104 | 0.25 x previous action |

- Clip every input to -20..20 and every output to -10..10. **Joint target = q0 + scale x output.** Then keep it within 0.1 rad of the joint limits.
- **Previous action** is what was really applied at the last decision, in output units: (target after the limit - q0) / scale. For the first
  decision after a start or a switch, use (measured q - q0) / scale, clipped to -8..8.
- **Gait phase** runs from 0 to 1. "Moving" means |forward| + |left| + |turn| > 0.03. While moving, it advances at each decision, before use, by
  0.02 x (1.45 + 0.35 x horizontal command speed). When not moving it stands still, and inputs 10-12, 14 and 15 are 0.
- The walking network was trained on commands up to 1.2 m/s forward, 0.6 backward, 0.5 sideways and 1.3 rad/s.
- `net.q0`, `net.scale` (29) belong to the formulas above. `net.kp`, `net.kd` (43) are the motor gains it was trained with. Send tau 0.

## Trials and score

Five families, equally weighted. The controller is never told which one it is in:
`plain`; `push`, one sideways shove of 140 to 260 N for 0.1 s between 10 and 18 s; `payload`, 4 to 9 kg on the torso; `slippery`, floor friction at 30 to 50 percent;
`weak_leg`, one leg at 60 to 80 percent strength.

Commands: stand; forward 0.3 to 0.9; back 0.2 to 0.45; sideways 0.15 to 0.4; turn 0.3 to 1.0; arc, forward 0.3 to 0.7 with turn 0.2 to 0.6.

From 7 s to 22 s every tick earns `exp(-err / 0.09)`, where `err = (forward error)^2 + (left error)^2 + (0.5 x turn error)^2`, but only while standing (z > 0.6 and
upright > 0.85), else 0. The score is the mean, between 0 and 1. A trial that crashes scores 0.

Also counted, less is better: `falls` (down again after having stood), `stand_s` (time until first standing), `effort` (mean squared torque over limit).

## Practice

`python3 practice.py status` shows what is left of the budget. `python3 practice.py check` loads `body/` and calls `act` a few thousand times on a made-up standing state:
free, no physics, catches crashes. `python3 practice.py run push:7 slippery:12 ...` runs real trials, one per `family:seed`, two at a time, prints a line
for each and puts the log in `logs/` (state, goal and note every 0.05 s). Seeds are whole numbers from 0 to 499999, and the same seed is always the same trial.
A trial takes 10 to 40 s, depending on how busy the machine is, so give the command a timeout of 10 minutes. A trial that crashes still costs one.
