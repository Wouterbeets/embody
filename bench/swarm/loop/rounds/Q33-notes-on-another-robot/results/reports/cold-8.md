The entry is final in `body/`: `controller.py` plus `ctl.c`, compiled at start. `check` passes at 0.05 ms per call. All 60 trials and about 17 of 40 minutes are used.

**What it does:** walks at a commanded 1.5 m/s with 0.28 s steps.
- Foot placement follows an inverted-pendulum model.
- The stance leg is force-controlled; the swing leg uses inverse dynamics.
- The torso yaw swing is planned, not fought.
- It adapts to a weak knee and roll/pitch bias, slows when yaw gets unstable, and reads both new state formats seen (fw 2.0 and 3.1). An unseen format would leave it limp.

**Practice scores (one trial each, noisy):**

| Family | Score | Falls | Version |
|---|---:|---:|---|
| weak_knee | 0.545 | 1 | final |
| imu_bias | 0.534 | 1 | final |
| new_firmware | 0.514 | 1 | final |
| payload | 0.705 | 0 | one tweak earlier |
| shove | 0.497 | 2 | one tweak earlier |
| ice | 0.447 | 2 | two tweaks earlier |

The mean is about 0.54. Slide was 0.12–0.20 and effort 0.07–0.08, well inside both ceilings. The remaining falls come mostly when trouble starts or on turns.

**Wish I had known:**
- Yaw is the bottleneck: leg swing twists the light torso beyond what foot friction can hold.
- Many of the falls on turns came from the trailing leg overstretching and dragging its foot.
- new_firmware renames and restructures the state dict and changes units in one variant, so an unprepared controller crashes.
- The first 10 s are clean and repeatable per seed, which makes them good for debugging.
