# bimanual_assembly: 150 of 150 held-out seeds, from object poses

The left hand lifts the tray, the right hand stands the peg up and pushes it home. Success is the task's own rule: peg
touching the hole's floor for 30 steps in a row.

| 3 x 50 held-out seeds, body frozen first | success | median time |
|---|---:|---:|
| exact poses, no touch | 150/150 | 7.0 s |
| exact poses, touch | 150/150 | 7.0 s |
| camera-like poses, no touch | 150/150 | 11.7 s |
| camera-like poses, touch | 150/150 | 11.7 s |
| best published (DP-T, camera images, learned from demonstrations) | 4.7% | |

**This is not a like-for-like win.** Published policies see images. This body is told where the peg and tray are.
With 150 wins in 150, the true rate is above about 98% (95% confidence).

- The "8 mm" peg is scaled up 4.5 times in this benchmark: 36 mm wide, with 2.4 mm to spare on each side.
- The success rule does not ask for the tray to be lifted. We lift it anyway. In a re-run of 120 held-out episodes the tray was
  about 8 cm or more above the table at the end every time.
- The body knows how the camera tier is built (66 ms late, how large its bias and jitter are), though not the bias it drew.
  Grasp shapes and one constant (how deep the peg settles in the pinch) were worked out offline on development seeds,
  where simulator state was used for debugging. While it runs, the body sees only `obs`.

## How it got there

| step (`history/`) | seeds 200-239, exact | camera-like |
|---|---:|---:|
| 01 right hand alone, tray on the table | 50% | not run |
| 02 turn the wrist to where its joints have room | 97.5% | 0 of 20 (seeds 200-219) |
| 03 left hand lifts the tray | 20 of 20 (seeds 0-19) | not run |
| 04 pads correct the camera, then peck for the hole | 30 of 30 (100-129) | 40 of 40 (100-139) |
| 05 wrist feels the peg land (`body.py`) | the table above | the table above |

## What each part is worth (camera-like poses, 40 development seeds)

| taken out | success |
|---|---:|
| nothing, object masses varied by 25% | 100% |
| finger joint angles as a ruler (`no_pads`) | 57.5% |
| looking for the hole: always try the same spot (`no_search`) | 67.5% |
| wrist force and fingertip force (`no_wrist`) | 95% |
| wrist force, fingertips kept (`tips_not_wrist`) | 100% |
| fingertip force, wrist kept (`wrist_not_tips`) | 100% |

**Touch added nothing measurable here,** because wrist force already says when the peg lands. Fingertip force can stand in for it.
The sense that mattered was free: joint angles give the peg's sideways position to under a millimetre and its lean to about 0.2 degrees.

## Failures that remain

None in the held-out seeds. Two weak points: leaning about 1.5 times harder while searching failed often before the wrist was used,
and the search only covers about 1 cm either way along the tray's uncertain axis.

## Lessons for another hand

1. **Check joint limits before tuning.** Half of the first runs failed, mostly with the wrist at its stop. A round peg can be spun to suit the arm.
2. **Pinch gently and in line.** Above roughly 5 N between round tips the peg buckled out of the pinch. Finger and thumb contacts
   must be at the same height.
3. **A pinch is a soft spring,** several millimetres per newton. The arm keeps moving after the peg has landed, so
   watch force, not motion.
4. **Hop, do not slide.** A sliding peg stuck to the rim and tilted. Short pecks at the likeliest spots found the hole.
5. **A camera's error stays put while the hand moves.** The known table height, a turn of the wrist and the pads together reveal it.
6. **Two bets at once** need no change to `embody.py`: 'right' is the subject on even ticks, 'left' on odd ones.

Clip: `clip.mp4` (camera-like poses). Run: `python ../kit/run.py body.py bimanual_assembly --eyes camera`.
