# G1 racket and bat

A simulated Unitree G1 returns table tennis balls to a target, then hits a pitched ball for distance with a bat. This is
our own event, so there is no published score to compare with. No human demonstrations or motion capture are used.

## Rules (written before tuning)

**Robot.** Unitree G1 with Dex3 hands, 29 driven joints, fingers fixed around the grip (`g1_body.xml`, made by
`build_body.py`). Physics steps of 0.5 ms, flat floor. Joint torque is limited to Unitree's figures and fades
from 85% of each joint's published top speed to nothing at 100%. Overspeed ticks are counted and reported.
**The racket and the bat are fixed to the right hand.** The robot does not have to hold on to them. Ball contact pushes
back on them with the full force. Racket: 170 g, 15 cm blade. Bat: 500 g, 65 cm.

**What the body may see.** Its joints, its pelvis pose and velocity, and the ball's position: 125 sightings a second,
8 ms late, with 3 mm noise per axis. Ball speed and spin are never given.

**Ball.** Table tennis: 2.7 g, 40 mm, hollow. Baseball: 145 g, 73 mm. Both feel air drag and spin (Magnus force). Contacts
last about 4 ms: rubber gives back 0.77 of the speed and grips (friction 0.9), the table 0.92 (friction 0.25). A ball fired at the held bat
comes back with 0.18 of its speed, because the bat gives way. `python test_rig.py` measures these and checks that nothing passes
through the racket or bat up to 30 m/s.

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

## How it works

- `flight.py` fits position, speed and spin to the noisy sightings, through the bounce, and runs the flight on. About 0.4 s
  ahead it is right to 1 cm. It also works out how a racket must move and tilt to send the ball to the target.
- `body.py` picks forehand or backhand (`embody.Loop` weighs how well the ball suits each stroke against how often it kept its
  bets), solves the arm pose at the contact and bends the arm's path to it every 10 ms until 30 ms before contact.
- `base.py` trains one small network with PPO (`kit/ppo.py`) that holds the pelvis with legs, waist roll and pitch while the arm swings.
- `learn.py` fits the body's systematic error between the ball it asked for and the ball it got, on development serves.
- `swing.py` searches the bat swing with CMA-ES. `batter.py` bends that swing to meet each pitch.

The bets: the ball will meet the racket within 3 cm and 12 ms of the plan; it will land within 30 cm of the target. For the bat,
within 4 cm and 8 ms. Lost bets are written to `*.wakes.jsonl`, and those decided what was rewritten next.

## Rounds

Development serves; the serve sets differ between rounds, so compare rates only roughly.

| Round | What was wrong | What changed | Returned |
|---|---|---|---|
| 1 | nothing yet | pelvis nailed in place, to test the arm and the flight model alone | 15 of 21 |
| 2 | a walking policy as legs swayed too much to hit | trained our own legs | 2 of 28 |
| 3 | fell at the start; waist and hips fought each other during late corrections | start in the pose the legs were trained from; waist yaw fixed during the swing | 15 of 28 |
| 4 | forehand elbow hit the trunk | searched new ready poses, retrained the legs | 26 of 42 |
| 5 | swayed at contact | longer leg training with more weight on a quiet contact | 34 of 42 |
| 6 | shots 0.3 to 0.5 m/s too slow in a repeatable way | learned aim correction from 221 development hits | 122 of 160 |
| 7 | backhand chosen for balls it cannot reach; the stroke was chosen before the forecast had settled | choose by the arm's reach, 0.28 s after the serve | 126 of 160 |

Before round 6 the same body returned 193 of 240 on other serves, so rounds 6 and 7 moved the rate little. What did not work:
teaching the legs to take side steps failed three ways (rewarding the place, rewarding the feet, following a stepping pattern).
The robot kept leaning instead, so balls far to either side are out of reach.
