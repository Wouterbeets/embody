**Entry:** `body/` (`controller.py`, `wbc.c`). 60/60 trials and 14.9/40 minutes used.

**What it does:** the champion's whole-body solver and capture-point stepping, refitted to this robot. I added heel lift for the 45° ankle stop, toes-up landing, joint payload/weak-knee estimation, and an ice detector (stance foot slides or twists) that lowers assumed friction, speed and turn rate. It walks about 1.85 m/s.

**Scores (last trials per family; settings changed slightly between them):**

| family | seed: score |
|---|---|
| new_firmware | 1: .879, 2: .877 |
| shove | 2: .869, 7: .875, 9: .893 |
| weak_knee | 4: .838, 6: .841 |
| payload | 4: .871 |
| imu_bias | 5: .892 |
| ice | 11: .539, 1 fall (.281 before detector) |

Estimated mean about .81, from few seeds. Most were also tuned on. Slide is about .18, effort about .15.

**Not run:** after the last trial I lowered the slip threshold from 0.20 to 0.15. It only passed `check` and a rough log replay. The detector never ran on the other five families; replay suggests no false alarms there.

**Cliff:** clean walking also falls above about 2.0 m/s. I wasted 6 trials on script or code errors.

**Wish I'd known:** the ankle stop is the main limit, and ice matters.

**Notes that held**
- Solver design, momentum-based velocity, hips 0.06 m down (INTERFACE.md says 0.05).
- Both firmware layouts, tilt-jump repair, weak-knee detection.
- Shove timing and rerunning failed seeds.

**Wrong or misleading here**
- "Ice: no effect, run one trial": cost most; I tested it at trial 58.
- 2.2 m/s and setting 2.4–2.5: falls. 2.2 gives 1.85.
- Pelvis 0.79–0.80 m: too crouched; 0.83 works.
- Weak knee "3 cm taller", barely slower: fell. 1 cm and setting 2.05 worked.
- Payload "easy without compensation": fell until mass and knee estimates were coupled.

**Missing:** ankle limits and heel lift.

**Unused:** hand-set twist limit, 0.115 m toe pressure (foot too short).
