# G1 throwing

A simulated Unitree G1 with Dex3 hands throws a tennis ball for distance, a tennis ball at targets 3 to 8 m away, and
a light javelin. This is our own event, so there is no published score to compare with. No human demonstrations or
motion capture are used. **No weld is used anywhere:** the object is held by finger contact and friction alone.

| Event | Held-out seeds | Result | Legal throws | Falls | Hand-written swing, same rules |
|---|---|---|---:|---:|---:|
| Tennis ball, distance | 1000-1009 | mean **27.5 m** (sd 1.2), best 28.8, worst 24.5 | 10 of 10 | 0 | mean 3.3 m, 6 of 10 legal |
| Tennis ball, targets at 3 to 8 m | 1000-1009 | mean miss **0.16 m** (median 0.16, worst 0.41); 15, 52 and 60 of 60 within 10, 25 and 50 cm | 60 of 60 | 0 | not tried |
| Javelin (300 g), overhand and underarm | | being retrained, see round 13; earlier distances are withdrawn | | | |

![ball leaving the hand](results/still1.jpg)

![path of the best throw, drawn on the film](results/still2.jpg)

## What to know before comparing

- **Underarm.** The search tried overhand, sidearm and underarm from hand-written starts, and underarm won by a wide
  margin for the ball. Athletics allows only the overhand javelin, so the two styles are scored apart.
- **The accuracy score includes learning.** Each seed is one robot that throws six times and sees where each ball landed.
  It shifts its aim after every miss. The six throws are not independent.
- **Javelin numbers before round 13 are withdrawn.** See the rounds. One set, 12.0 m overhand and 17.1 m underarm, had already been
  scored on seeds 1000 to 1009, so the javelin is scored on 1010 to 1019 instead.
- **Fingers.** Their inertia is a guess and the object can fling them open faster than their motors could. The speed rule covers legs, waist and arms.
- **Not a claim about a real G1.** Torque and speed limits are Unitree's published ones, but heat, battery current, cable
  and gearbox limits, sensor noise and delay are not modelled.
- **The film.** The yellow dotted path is drawn on the video only.

## Every held-out throw

| Seed | Ball, m | Miss at targets 1 to 6, cm |
|---|---:|---|
| 1000 | 27.30 | 11, 0, 20, 20, 41, 10 |
| 1001 | 27.49 | 13, 22, 12, 18, 28, 15 |
| 1002 | 27.64 | 6, 4, 7, 17, 4, 6 |
| 1003 | 28.52 | 29, 2, 17, 15, 14, 17 |
| 1004 | 28.79 | 18, 3, 16, 20, 14, 7 |
| 1005 | 27.66 | 23, 27, 34, 28, 18, 18 |
| 1006 | 24.47 | 8, 11, 16, 19, 15, 11 |
| 1007 | 27.36 | 9, 14, 19, 17, 16, 33 |
| 1008 | 27.35 | 16, 1, 17, 6, 16, 28 |
| 1009 | 28.75 | 8, 23, 18, 18, 12, 20 |

## How it works

- A swing is 152 numbers: joint targets at a few moments for waist, throwing arm, other arm and legs, plus balance and
  release settings. `search.py` improves them with CMA-ES (an evolutionary search) under the full rules.
- The fingers open when the hand's direction of travel reaches a set angle. A clock was too erratic.
- 50 ms after the release (80 ms for the lob) the kit's running policy takes over the legs and steps the robot steady.
- `aim.py` bends one gentle lob smoothly with distance and direction. `calibrate.py` measures where commands land and inverts that map.
- `body.py` plans with ballistics: a release speed, an angle and a landing point for every throw.
- `referee.py` runs `embody.Loop` with four bets a throw: `wind` (still up when the swing starts), `release` (speed within
  0.5 m/s, angle within 5°), `land` (within 1 m of the called point, or 25 cm of the target) and `stand`. The landing point of a distance throw
  is called from the arm's own angles at the release. Lost bets are in `results/*-wakes.jsonl`.

| Bets kept on held-out seeds | wind | release | land | stand |
|---|---:|---:|---:|---:|
| Distance | 10 of 10 | 10 of 10 | 6 of 10 | 10 of 10 |
| Targets | 60 of 60 | 60 of 60 | 52 of 60 | 60 of 60 |

```sh
sh setup.sh
~/tv/bin/python referee.py distance --seeds 1000:1010 --out results/distance.json     # also aim; javelin and javelin_under on 1010:1020
MUJOCO_GL=osmesa ~/tv/bin/python referee.py distance --seeds 1004:1005 --video 1004 --out /tmp/v/distance.json
~/tv/bin/python search.py --kind ball --style under --minutes 15 --out /tmp/ball.npz
~/tv/bin/python calibrate.py javelin javelin_under
~/tv/bin/python flight_check.py                                                      # javelin flight against two other integrators
```

The weights came from the staged rounds below, not from one run of these commands.

## Rules (written before tuning)

**Robot.** `mujoco_menagerie` G1 with hands, pinned in `setup.sh`, 1 ms steps, 0.25 ms while the object leaves the hand, the javelin's flight in RK4 at 0.25 ms, infinitely deep floor. Each motor is
limited to Unitree's published torque, and the torque fades to zero at its published top speed (`rig.py`, `MOTOR`).
Above that speed a motor only brakes, and a throw in
which any leg, waist or arm joint passes its top speed by more than 5% before the release does not count (added after round 8, whose
search had learned to whip the wrist at 1.6 times its limit). Fingers can be flung open faster by the object itself.
**Object.** Tennis ball: 58 g, 67 mm. Javelin: 300 g, 69 cm, 25 mm shaft, small tail fins. It starts inside the closed
fingers and is held by contact and friction alone. There is no weld and no force on it except contact, gravity and air.
**Start.** Standing still behind the line x = 0, facing along x, front toe 5 cm behind the line.
**Noise per seed.** Object mass ±5%, friction 0.8 to 1.0, every motor's strength ±3%, every joint's start angle
0.01 rad (1 sigma).
**Foul (scores zero).** Any part of a foot past the line, or any other part of the robot on the ground, before 2 s
after landing; or a landing outside the ±14.46° sector (distance events only).
**Distance.** From the line, along x, to the object's first contact with the ground. The javelin must land point
first, and once clear of the hand its point must stay within 90° of its direction of flight (the second half was added
after round 12, whose throws tumbled end over end); its mark is where the point lands. Best and mean of the ten seeds are both reported, one throw per seed.
**Accuracy.** Each seed is six throws, one in each distance band 3-4, 4-5, 5-6, 6-7, 7-8 m and one anywhere in 3-8 m, at a random
bearing within ±15°. The target is a point on the ground. Error is the distance to it from the first contact. A hit is
within 25 cm (a 50 cm hoop). Report mean error, hits at 10, 25 and 50 cm, and fouls. A foul counts as a miss.
**What the body may read.** Its own joints, the pelvis pose and velocity, and the target. In the hand, the ball's position
comes from joint angles, not from the simulator.

## Rounds

Development seeds, metres. "Legal" is out of the throws checked.

| Round | What failed | Change | After |
|---|---|---|---|
| 1 | hand-written swings topple or step over the line | full-rule score in the search | first legal throws |
| 2 | the search found a sidearm dive: falling was barely punished | falls cost more the earlier they happen | dive gone |
| 3 | release on a clock scattered the ball | release on the hand's direction of travel | steadier landing |
| 4 | robot toppled after the throw | hand-tuned balance reflex | still fell often |
| 5 | same | the kit's running policy takes over after the release | falls nearly gone |
| 6 | 1 ms steps at the release flattered the ball by about 3 m | 0.25 ms steps while it leaves the hand | honest distances |
| 7 | ball 20 to 21 m, 7 of 8 legal | longer search | 25 to 26 m |
| 8 | that swing whipped the wrist at 1.6 times its motor's top speed | brake-only above top speed, 5% rule, swing thrown out | 23 m |
| 9 | | longer search inside the limit | **27.2 m, 20 of 20 legal; frozen** |
| 10 | flat accuracy throw too sensitive: 0.8 m average miss | gentle underarm lob, release timed on the predicted landing | 0.45 m before calibration |
| 11 | fixed offsets | calibrated map, correction after each miss | **0.15 m, 1 foul in 72; frozen** |
| 12 | javelin: MuJoCo's first-order steps carried the spinning shaft too far (28 m became 17 m with finer steps) | own RK4 flight | 12.0 m overhand, 17.1 m underarm on 1000-1009, **withdrawn** |
| 13 | the film showed the shaft tumbling. The RK4 took the spin as world-frame when it is body-frame, so the attitude was wrong; and the rule let a tumbling stick count if it happened to land point down | frame fixed and checked against two other integrators; rule on staying point first; the search charges for tumbling | in progress |
