# Adroit hand: door, hammer, pen, relocate

`hand.py` is shared: the hand's kinematics in numpy (lengths and axes read once from the task XML into `hand.json`), a damped
inverse solver, motor commands that do not ring, and `Glance`, which tells how old the current picture is.

| task | exact eyes | camera eyes | best published, no demonstrations |
|---|---:|---:|---:|
| [door](door/REPORT.md) | 100.0 | 100.0 | reaches 90 |
| [hammer](hammer/REPORT.md) | 100.0 | 99.3 | 99.0 |
| [relocate](relocate/REPORT.md) | 100.0 | 99.3 | reaches 90 |
| pen | in progress | | reaches 90 |

Success at any step, 150 fresh seeds, touch off. Sources and caveats are in [the kit's README](../README.md). The bodies are given object
poses, and the 99.0 was reached from images.

**Lessons that should carry to another hand**

1. Late eyes are survivable if the body remembers where its hand was. Compare the picture with the past hand, not the present one.
2. Once the hand holds something, its joints are a better sensor for that thing than the camera.
3. Touch was worth nothing on these three tasks. A late, blurred picture plus joint angles was enough.
4. Lifting while the fingers are still closing beat waiting for a firm grip.
5. Tune on every sensor setup at once. Numbers tuned on one can score 0 on another.
