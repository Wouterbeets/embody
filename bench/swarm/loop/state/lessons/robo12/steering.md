---
track: robo12
claim: Steering is worth more than any other change to the champion's gait, and missed waypoints cost more than slow corners
status: practice
evidence: champion 0.44 without steering; the same gait with steering, the reader and the tilt fix 0.88
breaks: a waypoint inside the turning circle: aiming at it makes the robot orbit it for good
---
Turn a heading towards the waypoint at a limited rate, about 0.5 rad/s, up to 0.65 for sharp corners, less when faster (rate times speed below about 1 m/s2). Walk in that heading's frame. Lean the foot placement into the turn: move
the next foothold outward in proportion to turn rate times speed. Without that, turns were the main cause of falls. When the bearing error is above 0.7 rad and the waypoint lies inside the turning circle, walk
straight on until it can be reached, then turn. A torque-controlled walker can turn faster (0.9 rad/s) if it slows down in proportion to the bearing error.
