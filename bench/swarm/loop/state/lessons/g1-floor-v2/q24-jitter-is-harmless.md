---
track: g1-floor-v2
claim: A sensing delay that wobbles by up to 6 ms around its mean costs nothing, even for a loop that counts its own torque in flight
status: practice
evidence: 70 trials: champion +0.002 (standard error 0.002), Q06's body +0.004 (0.003), the Q24 hand-in 0.000 (0.003)
breaks: a waist gain well above 14, or a wrong mean: at gain 40 a constant error of 6 ms cost 0.3 to 0.5
---
When you simulate jitter, check the mean delay that results. Keeping the newest reading makes the delay shorter on average and flatters every body.
