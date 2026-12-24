---
track: g1-floor
claim: Tuning 62 numbers of the get-up network on 4 CPU cores removes about three quarters of the falls while getting up
status: practice
evidence: falls in 500 unseen get-ups 81 to 18, on ice 66 to 8; time not standing 1.43 s to 1.08 s, under load 2.21 s to 1.35 s; not up at 7 s 9 to 1
breaks: a second search from there, with a fall priced at 3 s instead of 1 s, gained nothing in 40 generations
---
Same numbers as Q06 used for walking: last-layer bias and scale, kp and kd, left equal to right. Cost in seconds: time not standing, 1 per fall, 2 if not up at 7 s,
5 x summed effort. Most of the gain came in the first 8 generations (4 minutes). After that single points of the search wander, so the mean of the last 48 centres was
taken. Knees 0.08 rad more bent, upper arms turned 0.10 rad and 0.07 rad further out, stiffer waist and more hip-roll damping.
