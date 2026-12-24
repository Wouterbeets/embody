# G1 racket and bat

A simulated Unitree G1 returns table tennis balls to a target, then hits a pitched ball for distance with a bat. This is
our own event, so there is no published score to compare with. No human demonstrations or motion capture are used.

## Rules (written before tuning)

**Robot.** Unitree G1 with Dex3 hands, 29 driven joints, fingers fixed around the grip (`g1_body.xml`, made by
`build_body.py`). Physics steps of 0.5 ms, infinitely deep floor. Joint torque is limited to Unitree's figures and fades
from 85% of each joint's published top speed to nothing at 100%. Overspeed ticks are counted and reported.
**The racket and the bat are fixed to the right hand.** The robot does not have to hold on to them. Ball contact pushes
back on them with the full force. Racket: 170 g, 15 cm blade. Bat: 500 g, 65 cm.

**What the body may see.** Its joints, its pelvis pose and velocity, and the ball's position: 125 sightings a second,
8 ms late, with 3 mm noise per axis. Ball speed and spin are never given.

**Ball.** Table tennis: 2.7 g, 40 mm, hollow. Baseball: 145 g, 73 mm. Both feel air drag and spin (Magnus force). Contacts
last about 4 ms: rubber gives back 0.77 of the speed and grips (friction 0.9), the table 0.91 (friction 0.25), bat on ball about 0.5.

**Table tennis.** Full-size table and net. Each seed is ten serves, one every 2.4 s, with no reset between them. A serve comes from
2.75 to 3.0 m away, clears the net, bounces once on the robot's half and passes the robot's end within 55 cm of the middle,
0.88 to 1.25 m high. Spin is random (15 rad/s sd per axis). Each serve has a target point on the far half, 1.8 to 2.5 m
from the robot's end and within 50 cm of the middle. Per serve we report:
- *contact*: the ball touched the racket;
- *return*: after one racket contact the ball cleared the net and first came down on the far half of the table;
- *distance*: from target to landing point, for returns.
A fall ends the seed, and the serves left count as misses. Touching the ball with anything but the racket is a miss.

**Bat.** Each seed is ten pitches, each from a fresh stand. A pitch is released 9 m away at 10 to 13 m/s and crosses the plate
within 12 cm of the middle of the zone (0.90 m high), sideways and in height, with random spin (20 rad/s sd per axis). The
robot chooses where to stand. *Distance* runs from the plate to where the ball first lands, if it lands within 45° either side of
the pitcher; a miss or a foul counts as 0 m. We report the mean over all pitches, the mean of fair hits, the best, and falls.

**Scoring.** Development on seeds 0 to 999. The final score is seeds 1000 to 1009, run once.
