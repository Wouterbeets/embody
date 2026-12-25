**Final entry:** `body/` (`controller.py`, `wbc.c`, `params.json`). All 60 trials used, 20.7 of 40 minutes.

**What it does:** C compiled at start, 0.1 ms per tick. Each tick solves one whole-body QP with torque and friction limits inside. Capture-point stepping (0.28 s steps), 12 ms delay prediction, tilt-bias removal, knee-strength and payload estimates, and all three message layouts are handled.

**Practice scores:** The exact final file ran once: payload:30, 0.832, no falls. Near-identical settings, no falls in any:
- shove:22: 0.829
- imu_bias:23: 0.790
- weak_knee:21: 0.737

new_firmware (0.515) and ice (0.543) ran only on the first, slow version, without falls. Layout 3.1 was checked only on a made-up message. In these runs slide was 0.06–0.08 and effort 0.14–0.154. I expect about 0.8, with some falls. It walks about 1.75 m/s; pushing average speed towards 1.9 brought falls back.

**Wish I'd known:** the ankle's 45° stop, not balance, blocks a low pelvis here; hip-yaw range and foot twist then cap speed.

**Notes that held:** QP design, capture point from angular momentum, step time, leg collisions, foot twist (it spins above about 0.05 Nm/N), stance hip pitch saturating first, layout 2.0, tilt-jump idea, weak-knee estimate, payload.

**Wrong or misleading:** pelvis 0.80 m (0.84 needed), their task weights (fell more), shortening steps to 0.8, a weak knee needing only slightly less speed (1.4 m/s here). The tilt detector drifted until I used corrected tilt and added the flat-foot check.

**Useless or untested:** 2.2 m/s targets, pacing after 10 s, slowing before pushes.
