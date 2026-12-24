# G1 racket and bat

A simulated Unitree G1 returns table tennis balls to a target, then hits a pitched ball for distance with a bat. This is
our own event, so there is no published score to compare with. No human demonstrations or motion capture are used.

## Final score

Seeds 1000 to 1009, run once with the body frozen.

| | Table tennis, 100 serves | |
|---|---|---|
| Ball touched the racket | 98 | |
| **Returned** (over the net, onto the far half) | **85** | forehand 36 of 40, backhand 49 of 58 |
| Landed within 30 cm of the target | 67 | median 20 cm for returned balls |
| Falls | 0 | |

| | Bat, 100 pitches | |
|---|---|---|
| Ball touched the bat | 100 | |
| Fair | 98 | |
| **Mean distance over all pitches** | **66.1 m** | fair hits only 67.5 m, best 86.0 m |
| Falls | 0 | |

The 13 touched serves that were not returned fell short on the robot's own half (6) or landed off the table (7). Development scored 144
of 160, a little better than the final.

What the planning is worth, on development seeds:

| | Contacts | Good hits |
|---|---|---|
| Table tennis, blade held still in the ball's path | 80 of 80 | 0 returned |
| Table tennis, same swing for every serve | 10 of 80 | 3 returned |
| Bat, same swing for every pitch | 27 of 80 | 9 fair, 2.4 m mean |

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
- `swing.py` searches the bat swing with CMA-ES: wind-up, contact pose, joint speeds. `practice.py` then swings a thousand times at
  nothing with small changes and learns how each change moves the real bat, with the hips turning and the joints lagging, and
  takes batting practice to remove what error is left. `batter.py` uses that to bend the swing to meet each pitch.

The bets: the ball will meet the racket within 3 cm and 12 ms of the plan; it will land within 30 cm of the target. For the bat,
within 4 cm and 8 ms. Lost bets are written to `*.wakes.jsonl`, and those decided what was rewritten next.

## Rounds, table tennis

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
| 8 | robot fell late in a seed | same fault as bat round 7 below: leg training lacked the arm's feed-forward torque; retrained | 131 of 160, no falls |
| 9 | chest in the way of the forehand; body leaned into the arm's path; corrections in the last moments overshot | forehand met further in front with the waist turned, a cost on leaning in leg training, corrections stop earlier | every ball within reach |
| 10 | shoulder ran past its limit while winding up | spread the wind-up over joints that have room | 140 of 160 |
| 11 | small repeatable aim error left | learned the aim correction again for the new body | 144 of 160, 159 touched |

Weakest now: balls straight at the body, where the backhand brushes the chest, and targets near the far edge.
Before round 6 the same body returned 193 of 240 on other serves, so rounds 6 and 7 moved the rate little. What did not work:
teaching the legs to take side steps failed three ways (rewarding the place, rewarding the feet, following a stepping pattern).
The robot plays from where it stands and turns its waist for wide balls.

## Rounds, bat

| Round | What was wrong | What changed | On development pitches |
|---|---|---|---|
| 1 | nothing yet | swing search, no ball | 17 m/s at the bat, but not where the plan said |
| 2 | could not be aimed | searched again with a penalty for joints away from the plan | 16 m/s; no contact in 6 |
| 3 | the aim ignored that the hips turn in the swing | aim from a rehearsed swing | 26 contacts in 40, 12 fair, 6.6 m on average, 13 falls |
| 4 | falls | trained the legs for the swing | no falls, but the legs held the hips still and the swing was ruined |
| 5 | slow bat | bat speed added to the legs' reward, swing searched again | 25 m/s |
| 6 | aim solved by geometry jumped between arm poses | aim from a map learned by practice swings | 34 contacts in 40, 23 fair, 21 m, 19 falls |
| 7 | robot stayed up in training, fell in the test world | leg training lacked the arm's feed-forward torque; added it | 40 contacts in 40, no falls |
| 8 | bat passed too far under the ball, balls went straight up | raised the bat | 39 fair in 40, 53 m |
| 9 | uneven hits | three more rounds of batting practice | 80 contacts in 80, 77 fair, 63 m |

Distances are where the ball first lands. The scorer once stopped after 6 s and lost the highest balls; it now waits 9 s.
When the ball strikes, it kicks the wrist to as much as 1.6 times its published top speed for a few hundredths of a second. Before
contact no joint passes 0.85. A real wrist might not survive this, and the bat is bolted on, so read the distances as a simulator result.

## Run it

Needs MuJoCo 3.3.1 and NumPy. Run in this folder:

    python test_rig.py                                  # ball, table, racket and bat checks
    python referee.py --seeds 0:4 --out pong.json       # table tennis on development seeds
    python bat_referee.py --seeds 0:4 --out bat.json    # bat on development seeds

Add `--video 0 --meshes g1_raw.xml` to film seed 0. The film is drawn from the scored run and does not change it. The final
scores, serve by serve, are in `results/`.
