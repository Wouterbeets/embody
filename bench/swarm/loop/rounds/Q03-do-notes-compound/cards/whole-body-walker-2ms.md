---
track: robo12
claim: A model-based walker can hold 2 m/s in all six families if it controls the height of its centre of mass and keeps the pelvis near 0.80 m
status: practice
evidence: 0.972 with 2 falls in 72 fresh trials on robo12; 0.940 on 24 practice trials of robo12-v3 against 0.962 for its champion, with 0.18 of sliding against 0.42
breaks: weak_knee is its weakest family (0.88 on robo12-v3), then shove (0.91)
---
Each tick a small solver finds joint torques within the limits on torque, friction and foot pressure. Steps last 0.28 s, footholds come from the capture point with angular momentum about the stance foot, and the turn is built into the foothold. The builder's
own list of what mattered: centre-of-mass height weighted far above swing tracking; the knee braked only just before it straightens; the swing foot's height weighted heavily late in the step, or the solver holds the leg up to unload a weak
knee; the swing path bowed outward in turns so that the feet don't collide; early foot contact ignored while the foot is far from its target.
