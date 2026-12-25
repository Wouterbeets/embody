# Basketball

| Robot | Seeds 1000 to 1009, official referee | Baskets | Learned throw alone, no rehearsal |
|---|---:|---:|---:|
| with hands (`h1hand`, the published body) | **1318.7** (sd 6.1, lowest 1305.6) | **10 of 10** | **1170.7** (9 of 10) and **1083.5** (8 of 10), two finals; 156 of 160 on unused dev seeds |
| without hands (`h1`) | **1230.4** (sd 292.7, lowest 352.4) | 9 of 10 | about 14 in 100 throws |

Pass mark 1200, best published average 42. **The first two columns use rehearsal**: before throwing, the body tries throws in
its own copy of the simulator and picks one that goes in reliably. The published learners had no such copy, saw only the
benchmark's reward, and were not taught in stages. Balls trapped, carried and thrown: 10 of 10 for both robots.

![The ball in the hoop, robot still on its feet](h1hand/basket.png)

HumanoidBench `h1-basketball-v0` (robot without hands), then `h1hand-basketball-v0`. A ball comes in at 7.5 m/s from a
random side within 83 degrees and reaches the robot about 0.17 s after the start. The hoop is 5.9 m away, 2.25 m high.
No human motion data is used.

Rules worth knowing, read from the official code:

- Any contact of the ball with anything moves the episode from "catch" to "throw". A deflection counts, so we report
  *held* (ball trapped and still) separately from *touched*.
- The 1000 points need the ball's centre within 5 cm of the hoop centre at a 20 ms check, and end the episode.
- After the first touch, each step pays up to 0.8 for the ball being near the hoop. Carrying the ball to the hoop
  therefore pays more than a long throw.
- The episode ends when the ball's centre drops below 0.5 m.

Plan: three learned skills with one observation. `catch` starts from the official reset. `carry` and `shoot` start from
states in which the catch ended, so each can be trained on its own.

## Rounds

| Round | What changed | Result (official physics) |
|---|---|---|
| 1 | catch, trained 8 minutes on simplified physics (no shoulder-torso contact) | drops every ball: the arms could close further in training than they really can |
| 2 | 4 ms physics with every contact kept, 1.5 minutes more | dev seeds 0 to 7: 8/8 balls held, then falls after 1.5 to 4 s; mean 38.7 |
| 3 | catch trained 6 minutes in all | 400 of 400 practice balls held (dev resets, official physics) |
| 4 | shoot: paid at release for height, then aim; practice from 1.05 m or more, because closer balls hit the ring from below | apex 0 to 2.6 m, miss 2.5 m to 0.25 m, 11 in 100 go in, mostly off ring or board |
| 5 | carry: walk to the hoop with the ball held against the chest (15 minutes) | dev seeds 0 to 7: 8/8 carried to the hoop, no basket, mean **295.4** |

Round 5 loses every shot bet: the walk stops 0.7 to 1.1 m from the hoop, closer than the shot was trained for.
| 6 | carry taught to stop and stand still, shot practised from the states it really stops in | 97% upright with the ball at the end of the walk; holding to the end alone is worth about 351; 8 in 100 throws go in cleanly |
| 7 | rehearsal: before throwing, the body tries up to 48 throws in its own copy of the simulator, each with a small constant offset, and makes the first one that scores | dev seeds 0 to 7: **8/8 baskets, mean 1328.6** |

**Read round 7 with care.** The body plans with the same simulator that referees it, which is only possible because
the benchmark is a simulation. It starts from `qpos` and `qvel`, which the benchmark's observation contains, and needs 1 to 22 tries.
`REHEARSE=0` turns this off and leaves the learned throw on its own. The robot falls over as it throws; the episode has
ended with the basket by the time it would hit the floor.
| 8 | 80 fresh dev seeds instead of 8 | 67 of 80. Eight had been too few to see it |
| 9 | full state copy instead of recomputing positions | 37 of 80: the copy lost its contact list, so the policy was told it was not holding the ball. Restored: 67 of 80 |
| 10 | a throw must also go in five more times with small disturbances | 70 of 80 |
| 11 | traced a miss tick by tick: the ball was on course, but the toppling robot's pelvis sank below 0.5 m first, which ends the episode. Rehearsal now rejects such throws | dev seeds 8 to 87: **80 of 80, mean 1330.4**, lowest 1320.0 |
| final, no hands | frozen after round 11 (`h1/result.json`) | seeds 1000 to 1009: **9 of 10 baskets, mean 1230.4** (sd 292.7). Balls trapped 10/10, carried to the hoop 10/10, thrown 10/10. The miss (seed 1007) scored 352.4 |

Without rehearsal the learned throw scores about 14 in 100 from where the walk stops: 19 in 100 are on course after 25
more minutes of training, but in most of those the robot sinks to the floor before the ball arrives.

## With hands (`h1hand-basketball-v0`)

The published numbers are for this body. First try: the skills trained without hands, with nothing retrained and the
fingers held open. The catch holds 92 of 100 balls, 3 of 4 dev episodes carry the ball to the hoop, mean 271.9 on seeds 0
to 3. No throw goes in, not even in rehearsal, because the hands change the release. Each skill is now being retrained.

| Round | What changed | Result (official physics, `h1hand`) |
|---|---|---|
| h1 | catch retrained 6 min, carry 5 min | 99% held in practice, 98% stop at the spot |
| h2 | throw retrained 21 min | dev seeds 0 to 7: 3 of 8, mean 679.4. In 97 of 100 throws the robot sinks to the floor before the ball arrives |
| h3 | fourth skill, `land`: starts at the moment of release and stays up (8 min) | 92% still standing after the throw in practice; dev seeds 0 to 7: 7 of 8, mean 1159.1 |
| h4 | same, 80 fresh dev seeds | seeds 8 to 87: **79 of 80, mean 1302.7**. Every throw scored; the two misses so far (seeds 4, 45) dropped the ball just after the catch |
| h5 | carry and catch trained 8 to 10 more minutes to cure the two drops | seeds 88 to 187: 100 of 100 held, but only 52 of 100 baskets. The new carry holds the ball in a slightly different pose and stops 9 cm further back, and the throw did not know it |
| h6 | throw retrained 14 min on states from both carries | seeds 188 to 267: **78 of 80, mean 1286.7**. Every throw scored; two balls dropped while starting to walk. The throw without rehearsal scores 15 in 100 |

Lesson: a chain of learned skills breaks downstream when one link is retrained. Rebank the end states and retrain what follows.

| final, with hands | frozen after h6 (`h1hand/result_rehearsal.json`, made at commit `3207b29`) | seeds 1000 to 1009: **10 of 10 baskets, mean 1318.7**, no falls. 6 to 194 rehearsed throws each |

Allow for luck in that 10 of 10: on dev seeds the same version scored 78 of 80. The final `h1` score was made at commit
`68f7b80`; the current code scores 40 of 40, mean 1329.6, with that robot on dev seeds 100 to 139.

## With hands, without rehearsal

Goal: a throw that goes in without trying it first in a simulator. Scores are baskets on dev seeds 268 to 347, official
referee, nothing simulated at run time.

| Round | What changed | Result |
|---|---|---|
| n1 | the h6 throw on its own | 25 of 80, mean 644.9. The typical throw misses by 8.1 cm, and only 5 cm counts |
| n2 | throw trained longer with little exploration noise | 28 in 100 clean throws, typical miss 7.4 cm. More training alone does not get there |
| n3 | steering (`steer.py`): at nine moments of the 0.2 s throw, a small network predicts where the ball will land and a correction is solved from it | **44 of 80, mean 877.1** |
| n4 | throw trained further with the steering switched on | no real gain: 58, 60 and 58 in 100 on 2,048 clean throws for three versions. The rise seen in the training log was noise |
| n5 | choosing the moment (`pick.py`): learns from 16,000 throws which standing states lead to a basket. The best tenth scored 83 in 100, the worst 15 | **63 of 80, mean 1068.8** |
| n6 | steering learned again on good standing states, 80,000 throws in four rounds | 93 in 100 clean throws, typical miss 1.2 cm; **72 of 80, mean 1179.6** |
| n7 | the choice of moment learned again for the new steering | 72 of 80, mean 1180.6: no change |

| n8 | four more steering rounds on a wider set of standing states, picker learned again, throws allowed from tick 300 | **78 of 80, mean 1253.1**; on unused seeds 348 to 427: **77 of 80, mean 1243.5** |
| final 1 | frozen after n8 (`h1hand/result_1010.json`) | seeds 1010 to 1019: **9 of 10, mean 1170.7** (sd 327.0, lowest 192.2) |
| n9 | the miss (seed 1013) threw while still walking up at 0.42 m/s, though every practice throw began below 0.2 m/s and that is all the picker had learned from. It now waits until the robot stands still | unused seeds 428 to 507: **79 of 80, mean 1259.1** |
| final 2 | frozen after n9 (`h1hand/result_1020.json`) | seeds 1020 to 1029: **8 of 10, mean 1083.5** |

**How to read the two finals.** Both are below the pass mark of 1200, and there is no third. A miss costs about 1000
points, so ten episodes pass only if none, or at most one late one, misses. Over all 180 episodes on unused seeds the
last two versions scored 173 baskets (96 in 100), mean 1237. With rehearsal, 78 of 80 dev seeds and 10 of 10 final ones.

In n6 the first round made things worse (75 to 35 in 100): throws that were already steered well hardly vary, so the
network could not tell what a correction does. Its own bad corrections taught it that, and it recovered in the next rounds.

## Files and commands

`event.py` catch, `stages.py` carry, throw and land, `bank.py` saves the states each skill ends in for the next one to start
from, `steer.py` corrects the throw while it happens, `pick.py` chooses the moment, `body.py` facts, bets and rehearsal.
An earlier attempt to learn one fixed correction before the throw did not help (1 mm in the joints moves the landing 2 to
8 cm) and was removed.

    python kit/referee.py events/basketball/body.py --env h1hand-basketball-v0 --seeds 0:8 --out /tmp/res/b.json
    REHEARSE=60 python kit/referee.py ...      # with rehearsal, as in the first finals; needed for the robot without hands
