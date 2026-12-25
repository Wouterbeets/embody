**Entry:** `body/` (`controller.py`, `wbc.c`). All 60 trials used, about 15 of 40 minutes.

**What it does:** the champion's whole-body least-squares walker, ported to this robot. I fitted the trunk's centre of mass and inertia from logs. Changes:
- 0.30 s steps, lower heading weight, speed setting 2.28
- foot levelling, and an earlier landing when the standing knee runs out
- tilt correction from the flat stance foot
- slip detection that lowers assumed friction and speed

**Scores behind it:** the exact final file ran once: shove 0.952, no falls. Near-identical versions (setting 2.35):

| family | scores |
|---|---|
| shove | 0.90; 0.54 (1 fall) |
| weak_knee | 0.90 |
| ice | 0.76 |

Older versions: payload 0.94, new_firmware 0.87 and 0.90, imu_bias 0.87. I expect roughly 0.8 to 0.87, with a fall in perhaps one trial in eight, mostly from legs colliding. Slide was 0.16 to 0.27 and effort 0.12 to 0.18.

Setting 2.5 fell 15 times in four trials. Four trials were lost to a syntax error: `check` exits 0 even when it fails.

**Wish I had known:** foot twist limits speed here, so take slower steps first.

**Notes that held:** overall design, twisting foot, colliding legs, weak-knee estimate, both firmware layouts, easy payload.

**Wrong or misleading:**
- "Ice: no effect". It caused repeated falls and uncounted sliding.
- The tilt jump detector. The bias drifts in slowly here and was never detected.
- 0.28 s steps at setting 2.5 fell often, even in the clean phase.
- "Ceilings are far away". Effort reached 0.185.
- Masses, lengths, foot size and joint order all differ.

**Not used:** the numpy timing and the slow-to-1.8-before-a-push advice.
