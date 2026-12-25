Final state: body/controller.py is in place, passes `practice.py check`, and parses all three state layouts. It does not walk reliably, so the entry is weak. I used 54 of 60 trials and about 12 of 40 minutes, and stopped because further tuning was not converging.

What the controller does: it uses sagittal 2-link IK per leg, with the pelvis held at 0.94 m (0.90 for some trials). Feet are placed by Raibert-style foot placement from measured pelvis position and velocity, with a lateral 0.2 m stance width. Before each step it shifts the pelvis laterally over the stance foot, waiting until lateral speed is under 0.05 m/s. Joints use PD tracking with gains around Kp 300–1500. After a fall it re-initialises from where it lies. Speed target is 0.25 m/s, which is far below the 2.2 m/s the notes describe.

Practice scores on the final version: ice:12 0.033 and 0.029, shove:7 0.000 and 0.002. Earlier versions scored up to 0.044 (ice:12). Typical trial: about 8 falls, uptime about 0.6, progress 0–4 m. The sagittal balance and lateral pelvis control are the failure points. Trial logs are in logs/.

What I wish I had known: how the lateral balance works with these joint signs, and whether standing is stable with gravity compensation. I never got a stable stand with the flat-foot PD posture, so every walk attempt started from an unstable base.

Notes: confirmed useful for this robot: the joint sign conventions and the standing pose geometry (hip -0.12, knee 0.24, ankle -0.12, pelvis 0.955), plus the three state layouts. Not tested: the QP design, capture-point balance, weak-knee and imu_bias rules, and the gait numbers, since I did not get a stable walk to tune them on. Nothing I tried was useless enough to mention; the capture-point design was simply not implemented.
