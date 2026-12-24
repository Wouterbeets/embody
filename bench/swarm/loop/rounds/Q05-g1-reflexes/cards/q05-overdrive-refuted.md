---
track: g1-floor
claim: Overdriving a new velocity command for a moment does not make the robot follow it faster
status: refuted
evidence: +0.001 at 30 and 60 percent for 0.3 s, -0.001 at 60 percent for 0.6 s, 18 trials on good floor
breaks: not tried on slippery floors, where it was switched off by design
---
The first second after a change is the largest loss left (about 0.80 against 0.93 later). Slowing the change also failed, so the limit is in the network or the physics, not in the command.
