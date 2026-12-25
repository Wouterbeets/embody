# fold_glasses: 150 of 150 with camera-like poses, 96.7% when the hand hides the glasses

An Allegro hand on a Franka arm folds both temples of a pair of glasses, picks them up and sets them in an open case.
`body.py` was frozen and pushed before its confirmation. No errors in any run.

| success %, 150 episodes each | no touch | touch |
|---|---:|---:|
| exact object poses | 100 | 100 |
| camera-like poses (15 Hz, 66 ms late, 3 mm / 2 deg bias, jitter) | 100 | 100 |
| the same with bias and jitter doubled | 92.7 | 94.0 |
| camera-like, and blind to the glasses within 9 cm of the hand | 96.7 | 96.0 |

**From the benchmark's own camera images, the same body won 150 of 150 fresh scenes: see [PIXELS.md](PIXELS.md).** With a moved camera, other lights and other tables, a slightly changed body (`body_pixels.py`) also won 150 of 150.

The best published scores are 88.0 ([PyRUA-Dex](https://arxiv.org/abs/2611.33144), a coding agent) and 72.0 (pi0.5, trained on human demonstrations). **This is not a like-for-like win.** Both work from camera images.
This body is handed object poses in every row of this table, and had none of the demonstrations. The median win takes about 14 s of the 24 s allowed.
150 of 150 puts the true rate above about 97.5% (95% confidence). The rows share scenes, so they are not independent.

## Two bodies, two confirmations

The first frozen body (`history/04b-first-confirmed.py`, scores in `first-confirm/`) ran on the standard confirmation seeds:
100 exact, 98.0 camera, the same with touch. In the hidden-by-the-hand setting it won 0 of 25 practice scenes, so it was rebuilt.
The table above is the second body on seeds 4000000 to 4000149, unused until then (the files say `dev` because of that flag).
The rebuild also had the first body's three failures to learn from. All three were the glasses moving or reading differently from what the hand assumed.

## How it folds

A finger nudges the glasses away from the table edge. The first finger sweeps one temple shut, the ring finger brings the other most of the way,
and the hand closes on both with a stiff thumb as the anvil, which finishes the fold. Then lift, carry, lower, rest, and let go if it has not counted.

Practice wins without one part (first body, camera poses, 20 scenes; the full body won 19):
second temple swept all the way 11, no letting go 17, no guard on changing hand shape low down 17, no nudge 19, softer grip 19.
The second body, blind near the hand, won 11 of 16 without the nudge and 15 of 16 with it.

## What each sense was worth

- **Fingertip touch: nothing measurable, in any row.** The body uses it only to confirm a grip and to notice landing on a temple.
  Finger joint angles already say when something is held: thumb and middle finger stop 5 to 8 cm apart instead of closing.
- **A guess at what the hand hides: from 0 of 25 to 96.7%.** While the glasses are unseen, the body assumes that pushed lenses stay in front of the finger,
  a swept temple is where the finger is, and gripped glasses move with the hand. This was worth far more than the extra sensor.

## What still fails

All 11 blind failures ran out of time after the first grip was judged a miss. The six with touch also missed at least one lift.
Three were replayed. Each time the hand had folded the glasses and held them, but let go again. It only trusts its fingers when thumb and middle finger
stop 5 to 7.8 cm apart, and these grips stopped at 8 to 8.7 cm. In one of the three the first grip had also stopped short of folded, and the clock ran out while lowering into the case.
Accepting the wider grip when the first finger has closed further is the obvious next change. It is in `body_pixels.py`, not in this body, and has shown no measurable gain so far.

## For another hand

1. Check what the scorer measures. Here it is the centre of mass, in the lenses, not the object's origin. An early version put the glasses in the case and scored 0 of 20.
2. Make one side of a grip rigid and bring the other to it. Two compliant sides slide past each other.
3. Do not finish a fold with a sweep. The last part drags the object; let the grip do it.
4. With biased eyes, push until the thing moves, not until the hand arrives.
5. Change hand shape only above the object. Fingers hook frames.
6. The arm lags about 0.4 s. Ask for `here + 0.4 * velocity`.

`history/` holds the earlier versions in order. `clip.mp4` is a practice scene, played blind near the hand, without touch.
