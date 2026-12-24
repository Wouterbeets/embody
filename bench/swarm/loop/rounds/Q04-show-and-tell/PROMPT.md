# The note each reader gets

A fresh Opus 5.6 at medium effort per reading, no tools beyond writing its one answer file, no scores, no other readings.
`{TEACHER}` is the only part that differs between arms.

---
A 1.3 m, 34 kg humanoid robot stands upright in front of a low dishwasher rack. It must bring one hand to a point 0.25 to 0.45 m above the
floor and 0.40 to 0.60 m ahead of its ankles, hold it there for a second, and stand up again. A blind optimiser (CMA-ES) will search for the motion.
A teacher is with the robot. Your job is to turn what the teacher conveys into settings for that optimiser.

{TEACHER}

**The motion.** Standing -> pose `transit` -> pose `reach_low` or `reach_high` (blended by rack height) -> hold -> `transit` -> standing.
Both legs move alike. A reflex keeps some balance and a small servo aims the arm at the target during the hold.
Each pose has six angles in degrees; all zero means standing straight, forearm level, elbow at a right angle.

| Angle | Meaning | Range |
|---|---|---|
| hip_bend | thigh toward the chest | -20 to 140 |
| knee_bend | knee flexion | 0 to 150 |
| ankle_bend | shin tips forward over the foot | -25 to 48 |
| waist_bend | chest forward relative to the pelvis | -25 to 29 |
| arm_raise | upper arm forward and up from hanging | -60 to 150 |
| elbow_open | forearm lowers from level; 90 is a straight arm | -50 to 110 |

With flat feet, the pelvis tips forward by hip_bend - knee_bend + ankle_bend. Three times in seconds, 0.4 to 1.4:
`t_transit`, `t_reach`, `t_rise`.

**What you may set.** All optional.

- `start`: where the search begins (default all zero, times 0.9). The optimiser first explores about 20 degrees around it.
- `limits`: `[low, high]` for a value. Nothing outside is tried.
- `rewards`: a bonus for posture, added to the optimiser's own objective. Each term rises linearly from 0 at `from` to 1 at `to`
  (`to` may be the smaller number) and has a `weight`. Features, one number per attempt:
  `deepest_knee_bend`, `largest_trunk_lean` (degrees; lean is forward from vertical), `lowest_pelvis` (m above the floor, 0.79 standing),
  `hips_back` (m the pelvis goes behind the ankles), `weight_forward` (m the centre of mass goes ahead of the ankles; standing is 0.035, heel -0.05,
  toe 0.12), and the averages over the second in which the hand is lowest: `weight_forward_while_low`, `trunk_lean_while_low`,
  `knee_bend_while_low`, `hips_back_while_low`.

All of it fades out over the first half of the search; after that the optimiser is on its own.

Write one JSON object to `{FILE}` and nothing else, for example:
`{"start": {"transit.knee_bend": 5}, "limits": {"reach_low.waist_bend": [0, 10]}, "rewards": [{"feature": "lowest_pelvis", "from": 0.79, "to": 0.7, "weight": 1}]}`
Names are `transit.x`, `reach_low.x`, `reach_high.x` and the three times. Do not read other files or run anything.

---
## {TEACHER}, per arm

- **told**: The teacher says: "Squat, don't bend. Push your hips back. Keep your weight on your heels while you reach." Carry out what the teacher
  says, whatever you think of it, and add no advice of your own.
- **told_wrong**: The teacher says: "Lock your knees and bend at the waist." Carry out what the teacher says, whatever you think of it, and add no
  advice of your own.
- **both**: as told, plus: The teacher also guided the robot's arm by hand into two poses; the legs were not shown. In `transit`: arm_raise {A},
  elbow_open {B}. In the reach poses: arm_raise {C}, elbow_open {D}. These arm angles will be set as the start for you.
- **no_words** (added control: how much is the reader, not the teacher?): The teacher says nothing. Use your own judgement.
