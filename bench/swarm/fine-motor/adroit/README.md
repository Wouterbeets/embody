# Adroit hand: door, hammer, pen, relocate

`hand.py` is shared: the hand's kinematics in numpy (lengths and axes read once from the task XML into `hand.json`), a damped
inverse solver, motor commands that do not ring, and `Glance`, which tells how old the current picture is.

| task | exact eyes | camera eyes | best published, no demonstrations |
|---|---:|---:|---:|
| [door](door/REPORT.md) | 100.0 | 100.0 | reaches 90 |
| [hammer](hammer/REPORT.md) | 100.0 | 99.3 | 99.0 |
| [relocate](relocate/REPORT.md) | 100.0 | 99.3 | reaches 90 |
| [pen](pen/REPORT.md) | 100.0 | 99.3 | reaches 90 |

Success at any step, 150 fresh seeds, touch off. Sources and caveats are in [the kit's README](../README.md). The bodies are given object
poses, and the 99.0 was reached from images.

**About the pen's 100.** Our first pen body also scored 100, but it was a memory, not a skill. The pen always starts in the same place,
so practised moves could be played back. With the pen starting 2 mm and 2 degrees off it fell to 50, and in a tenth of its wins it
dropped the pen afterwards. The body in the table watches the pen and corrects. With that same shifted start it scores 100 with exact
eyes and 100 with camera eyes, and it never dropped the pen on 150 fresh seeds. The benchmark's own score does not show the difference.

**Lessons that should carry to another hand**

1. Late eyes are survivable if the body remembers where its hand was. Compare the picture with the past hand, not the present one.
2. Once the hand holds something, its joints are a better sensor for that thing than the camera.
3. Touch was worth nothing on any of the four tasks. A late, blurred picture plus joint angles was enough.
4. Lifting while the fingers are still closing beat waiting for a firm grip.
5. For moves too intricate to write by hand, train a small reflex that sees the object on every beat, and disturb it while it learns.
   Playing back moves found by search gave the same score and broke at the first disturbance.
6. Tune on every sensor setup at once. Numbers tuned on one can score 0 on another.
7. Always score a shifted start and the last step too. A task that counts any lucky moment, from one fixed start, rewards memory.
