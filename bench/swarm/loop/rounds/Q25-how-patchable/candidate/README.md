# A walker in small parts

A planned walk: feel where the robot is falling, choose where the next foot must land to catch it, and let a small solver find the torques.
Every tick `controller.py` runs the parts below in this order. Each part is one file with its purpose, what it reads and writes, when it starts and
ends, and its promises.

| Part | Decides | Numbers you may want |
|---|---|---|
| `senses/meaning.py`, `senses/tilt.py` | what the raw message means; removes a false tilt | |
| `senses/joints.py` | removes a false zero from a joint angle | |
| `physics/robot.py` (+ `wbc.c`) | where the masses and feet are; torques for the wanted motion | masses, motor limits, friction it counts on, weights |
| `reflexes/weak_knee.py` | how strong each knee really is, and the load on the back | |
| `reflexes/grip.py` | friction of a foot that slides | |
| `reflexes/motors.py` | share of its torque each motor gives, and the ceiling of all when they tire | thresholds |
| `reflexes/route.py` | speed and turn rate | top speed, turn rate |
| `reflexes/capture.py` | the point where the robot is falling to | |
| `reflexes/stand.py` | standing up and the first shift of weight | |
| `reflexes/stride.py` | pressure under the standing foot, place and time of the next step | step time, width |
| `reflexes/swing.py` | path of the foot in the air, and when it has landed | foot clearance |
| `reflexes/stumble.py` | how far off plan the robot is, and slowing down for it | |
| `reflexes/trunk.py` | upright trunk, height, knees off their stops | gains |

**Promises.** A part says what it expects of the robot (`expect`), when that is read (`until`, at most `within` seconds), for how long it must stay true (`hold`)
and what cancels it (`void`). `contract.py` keeps the score. It changes nothing in the walk, but the note in every log line names the
promises lost in the last second, with the value seen, and counts kept and missed. Start there.

**Shared values.** `n` carries everything between the parts, by name and unit; the list is in `contract.py`. Plane points and directions are complex numbers, x + iy.

**To change something:** find the part whose promise broke first, change that file, run `python check.py` (reads and writes match what is declared, no crash).
A new reflex is a new file and one line in `controller.py`.
