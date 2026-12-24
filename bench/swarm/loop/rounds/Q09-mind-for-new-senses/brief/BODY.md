# This body

`walker/` is a 12-motor walking robot's controller, called 500 times a second: `Controller().act(message)` gets one telemetry message and returns 12 motor commands from -1 to 1.
It starts a trial with no memory of earlier ones. Only what is written in `walker/` carries over. It has Python 3, numpy, the standard library and a C compiler (`ref_walk.c` is built at the start of each trial).

The walking itself is fine. **Its senses are the problem**: some change in the telemetry is more than the reader can handle.

## What the walker needs, in the body's own format

| Field | Meaning |
|---|---|
| `x y z`, `vx vy vz` | position and speed of the torso in the world, m and m/s. z is about 0.91 when standing |
| `roll pitch yaw` | torso angles, rad, applied in the order yaw, pitch, roll (Rz Ry Rx) |
| `wx wy wz` | gyro, rad/s, about the torso's own axes |
| `q`, `dq` | 12 joint angles and speeds, rad and rad/s: left hip yaw, hip roll, hip pitch, knee, ankle pitch, ankle roll, then the same for the right leg |
| `contact` | left foot, right foot on the ground, 0 or 1 |
| `goal` | next waypoint, x and y in m. It moves on when the robot comes within 1 m |
| `status` | `ok`, or `down` after a fall |

Sensor noise (sd): positions 0.002 m, velocities 0.008 m/s, torso angles 0.004 rad, gyro 0.015 rad/s, joints 0.003 rad and 0.015 rad/s.

## A trial

40 s. The robot starts standing still at x = y = 0 with yaw 0 and knees slightly bent: `q` is about `[0, 0, -.12, .24, -.12, 0]` for each leg. A fall means z below 0.52, or roll or pitch beyond 1.05 rad.
Then it lies there for 2 s with its motors off, and somebody stands it up on the spot in the same starting pose, keeping its heading. The gyro doesn't feel that.
The score is time upright times progress along the route. The body falls within about half a second of losing its balance, so it must read the very first changed message well.
Each message is handled before the world moves on, but a trial that takes over ten minutes scores zero.

## Logs

`trial-*.jsonl.gz` has one line per message: `tick`, `message` as the robot got it, `command` as the body answered, and the body's own `note`.
`python3 replay.py walker LOG` feeds a log's messages to an edited body and shows its notes, crashes and speed. The robot in a log doesn't react to new commands, so a replay checks the reading, not the walking.
