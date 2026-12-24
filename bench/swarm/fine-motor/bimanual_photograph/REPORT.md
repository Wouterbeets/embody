# bimanual_photograph: 150/150 on fresh seeds, in all four sensor set-ups

The left hand picks up the camera by its free end and points it at the logo. The right index finger presses the shutter.

| 3 x 50 fresh seeds, body frozen | no touch | touch | median steps (limit 1000) |
|---|---:|---:|---:|
| exact poses | 100.0 | 100.0 | 263 |
| camera tier (15 Hz, 66 ms late, biased, jittery) | 100.0 | 100.0 | 269 |

Best published: 56.7 (DP-T). **Not a like-for-like win.** That policy learned from demonstrations and works from images. Ours is
hand-written, tuned on simulator runs, and is told where the camera is. With 150/150 the true rate is probably above 97.5%.
An extra 50 seeds with the camera's mass varied by 25% also gave 50/50 (camera tier, no touch).

## Two things about the bench

- **The logo's position is not in `obs`, and it is not needed.** The logo moves 10 cm sideways and 8 cm up or down, but the target
  region has a 16 cm radius. Aiming at the middle of the range always lands inside. The body never finds the logo. It does use the table height, which is exact in every tier.
- **Any contact with the shutter counts**, even from the holding hand or the table. We checked who pressed: in every winning
  stress run it was the right index finger. The confirm runs did not record this.

## What each piece was worth

`stress.py` multiplies the camera tier's bias and jitter. 20 seeds (200 to 219) per cell, touch off, one piece removed at a time.

| body | noise x1 | noise x4 (typical bias 12 mm per axis, 8 deg) |
|---|---:|---:|
| frozen body | not run on these seeds (150/150 in confirm) | 17/20 |
| without the 57 deg turn about the view axis | 0/20 | not run |
| with the narrower open hand | 20/20 | 9/20 |
| without trusting the hand while holding | 20/20 | 16/20 |

- **The turn was the unlock.** Held level, the left wrist hits its last joint limit 15 to 35 deg short. Turning the camera about its
  view axis costs nothing in the score, frees the wrist, and tips the shutter towards the right hand.
- **Opening wide matters more than anything clever.** Thumb folded aside, fingers wider, then close.
- **Tracking the held camera through the hand** did not measurably help here: 17 against 16 is noise.
- **Touch was worth nothing measurable:** 17/20 with and without at x4, and 11/20 against 10/20 at x6. The grasp is a big
  power grip and the button is 28 mm wide, so there is little for touch to settle.

## What changed, in order

Development scores on seeds 0 to 19 unless noted.

1. `01` grasps and lifts first time, but the wrist sticks 35 deg off aim. Fails the one seed tried.
2. `02` turns the camera 40 deg: 20/20 exact, 18/20 camera tier. Both misses were thresholds flickering or a wrist at its limit.
3. `03` works out the camera pose from the hand while holding: 7/8 on seeds 5 to 12, camera tier. Wrist limit again.
4. `04` turns 57 deg and has other angles to fall back on: 20/20 camera tier. At x2 noise it still knocked the camera over in 3 of 12.
5. `05` opens wider, lets go and looks again after a failed lift, and searches for the button: 12/12 at x4 on seeds 100 to 111. Frozen.

## What still fails

Only beyond the bench's noise. The main loss is a camera knocked over by the hand: the body looks again but only knows how to grasp
one resting pose. At x6 the pose error alone can also exceed the 10 deg aiming limit. A 0.5 N s shove after the lift was survived 24/24.
A shove of 3 N s, which throws the camera off the table, was survived 4/24 (measured just before the last edit to the button search).

## Lessons for another hand

- Look for freedom the score ignores, and spend it on keeping joints away from their limits.
- Drive the controller ahead of the arm by its known lag (0.4 s here). The whole job then takes about 5.3 s.
- Give "good enough" two thresholds, one to enter and a looser one to leave, or a noisy pose will flip the plan back and forth.
- Give each retry its own name. A retry that looks like the last try never restarts its clock.

Run: `python ../kit/run.py body.py bimanual_photograph --confirm --eyes camera` and `python stress.py body.py --noise 4 -v`.
