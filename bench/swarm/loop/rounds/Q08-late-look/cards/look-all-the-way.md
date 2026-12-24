---
track: all
claim: With known frame times, using every camera frame during a reach hits as often as a late look and takes 0.4 s less.
status: practice
evidence: 45, 46 and 44 hits of 60 against 41, 42 and 49 for the late look and 38, 30 and 43 for one early look (main, 0.3 s delay, tiny errors)
breaks: when the frame times are wrong and the camera is slow (29 of 60 at 0.3 s, no better than one early look)
---
The late look's schedule is not what helps. It saves frames nobody has to save, because the camera runs anyway, and it pays with a slower reach.
A Kalman filter that takes every frame and forgets at the rate the odometry drifts gets the same corrections without choosing a moment.
On the main set its gain over one early look is +0.12 with an interval that starts at 0.00, so expect less than the point estimate.
With tiny errors there is nothing to gain (+0.02).
