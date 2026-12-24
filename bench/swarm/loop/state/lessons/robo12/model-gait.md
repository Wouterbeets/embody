---
track: robo12
claim: A model-based walker built from the interface alone reaches 1.6 m/s with few falls in 60 trials
status: practice
evidence: the best body grown from notes without code: 0.854 on 72 fresh trials, no falls on ice, new firmware or a weak knee
breaks: payload: 6 falls in 12 trials, most after 25 s
---
Rigid-body inverse dynamics with the masses and lengths of the interface gives the joint torques. The hip joints sit about 0.06 m below the pelvis position that the state reports. Per step (0.33 s) it does this: capture point from the centre of mass plus angular momentum about the stance foot (not from pelvis speed); foothold
chosen so that the capture point ends in its usual place relative to the new foot; swing foot follows a smooth path with acceleration feed-forward; trunk held upright; centre of pressure kept 1 to 2 cm inside the
sole. Three things turned 3 to 7 falls per trial into none: pelvis at 0.825 m (in this gait) rather than 0.845 or higher, so that no knee ever locks straight; the swing knee bent early, so that the toe does not drag; and floor height taken as 0
instead of from the stance foot. When a torque limit is reached, scale the swing leg's acceleration down rather than cutting torques one by one. After a sideways push take shorter, wider, slower steps for about 0.6 s.
