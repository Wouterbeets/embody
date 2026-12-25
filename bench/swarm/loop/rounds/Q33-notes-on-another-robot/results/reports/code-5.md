**Controller:** `body` holds `controller.py` and `wbc.c`. It is the champion's whole-body least-squares walker, ported to this robot:
- New joint order, masses, lengths, torque limits and foot size. I fitted the trunk's centre of mass from logs: 0.235 m above the pelvis.
- 7 ms state prediction and a cap on stance-foot twist (0.09 Nm/N).
- Step 0.29 s, speed setting 2.4.
- Slows for 3 s after a weak knee appears, and slows on ice, which it detects from stance-foot slip.

**Practice:** all 60 trials used, 14.7 of 40 minutes. The final file ran only three trials, none of them a fall:

| Trial | Score |
|---|---|
| ice:111 | 0.82 |
| ice:121 | 0.89 |
| imu_bias:120 | 0.99 |

Close predecessors (all since the state prediction went in; ice excluded):

| Family | Scores |
|---|---|
| shove | 0.97–1.00 on five seeds; 0.75 and 0.77 on seed 105, one fall each |
| payload | 1.00, 1.00 |
| new_firmware | 0.99, 0.99, 0.99 |
| weak_knee | 0.94–0.97 on four seeds; 0.81 with a fall on seed 112, 0.94 after the fix |

I expect about 0.95–0.96. Slide should average about 0.38 (ice 0.44–0.51), and effort about 0.17.

**Open risks:**
- Seed 105's fall, a push from behind, is not fixed.
- Firmware layout 3.1 never came up; I checked its parser only on a made-up message.
- Three trials were wasted rerunning an unchanged file after a failed patch.

**Wish I had known:** state prediction and the twist cap matter most. Ice matters here.

**Notes that held:**
- The overall design, momentum-based balance, gait structure and pace rule.
- Stance-foot twist as the first speed limit.
- Hip pitch as the first motor to saturate.
- Tilt-jump repair, weak-knee estimation and firmware layout 2.0.
- Payload being easy, and trials being deterministic.

**Wrong or misleading here:**
- "Ice: no effect, run one trial." It cost up to half the score until handled.
- Tight twist limits: 0.05 made it fall constantly, though I lowered the pelvis in the same run. 0.09 worked.
- Weak knee "only a little slower": it needed a temporary slowdown at onset, and I halved the extra 3 cm of height.
- Trunk centre of mass, hip drop, foot limits and the 12 cm cap on the learned offset were the old robot's numbers.
- "Ceilings are far away": slide is much closer here.

**Missing:** compensation for the sensing and motor delay.

**Not used:**
- Building-from-scratch statistics.
- Slowing before pushes.
- The flat-foot tilt check.
