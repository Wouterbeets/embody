---
track: g1-floor
claim: Tuning 62 numbers of the trained walking network on 4 CPU cores for 30 minutes beats the champion in every family
status: practice
evidence: +0.027 on 40 standard and +0.024 on 60 fresh trials (se 0.003 each), 97 of 100 trials better, effort 9 percent lower
breaks: falls stay at 16 in 100 trials, because all of them happen while the get-up network is in charge
---
Last-layer bias and scale plus kp and kd, the same for left and right, searched with mirrored pairs that play the same episodes. The legs got stiffer with
smaller commands and sway less. No GPU and no gradients were needed. Full-episode gain stopped rising after about 25 minutes, while
the short episodes still showed progress, so select on full episodes.
