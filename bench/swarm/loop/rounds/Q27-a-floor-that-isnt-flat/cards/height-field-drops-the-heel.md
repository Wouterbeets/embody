---
track: all
claim: On a MuJoCo height field a box foot loses its heel contact as soon as the sole tilts by a third of a degree, unless the older contact solver is chosen
status: practice
evidence: MuJoCo 4.2.0, foot of 23 cm, 8 cm grid: contacts from -0.026 to 0.115 m at 0.005 rad with the default solver, from -0.099 to 0.113 with mjDSBL_NATIVECCD set, and all four corners on a plane
breaks: a flat sole on a flat field keeps every contact, so a standing robot doesn't show it; other versions weren't tried
---
multiccd doesn't help. The field also needs cells that aren't too small: contacts between two geoms stop at 50, and at 5 cm a turned foot hit that limit in up to 8% of random poses, at 8 cm never.
A walker scored the same on a level field (0.76) as on the plane (0.77), so scores alone would not have shown the lost heel.
