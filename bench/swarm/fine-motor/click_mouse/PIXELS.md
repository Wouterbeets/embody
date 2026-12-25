# click_mouse from the benchmark's own camera images: 150 of 150, body unchanged

| 150 fresh seeds (6000000 to 6000149) | success % | median time |
|---|---:|---:|
| from images, no touch | 100 | 3.9 s |
| from images, touch | 100 | 3.9 s |
| PyRUA-Dex, best published, told less than ours | 98.7 | |
| best policy trained on demonstrations, from images (GR00T N1.5, `rand-obj`) | 85.3 | |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 98.7 here, and 98.0 in the harder `rand-full` setting (best trained policy there: 74.0). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

`body.py` is the file frozen for the earlier scores. It, the eye and the kit files were hashed and pushed before the run
(`FROZEN-pixels.txt`) and still matched after it. No errors. Every win in both runs came after a deliberate press from above.
Before that the same pair won 20 of 20 practice scenes, so nothing was tuned between the first try and the final score.

**What the eye does.** Every 6 ticks it takes the four pictures the policies get (three fixed cameras and one on the wrist).
A small network marks points on each object and a fit turns them into poses, which reach the body 4 ticks later.
Error over 12 practice episodes, median and 95th percentile: mouse 0.6 and 1.5 mm, 0.5 and 1.3 degrees; table height 0.3 and 1.2 mm; pad centre 2.0 and 6.1 mm.

**What it cost.** 9,000 labelled practice pictures (21 minutes) and 35 minutes of training on 4 CPU cores, starting from the hammer_nail eye.

## Read this next to the published number

- Same cameras, picture size and placement range. Not the same recipe: our labels come from the simulator, and the eye knows
  the objects' shapes and where the cameras stand. The trained policies had neither, but learned from 100 human demonstrations, which we did not use.
- The published scores are 3 x 50 episodes on their own seeds. Ours are 150 on seeds picked here.
- The success rule is loose: any 1 mm nudge of the button on the pad counts (see [REPORT.md](REPORT.md)).
- Lighting, table texture and camera position stay at the `rand-obj` setting here. The next section changes all three.

**Touch** added nothing again. The eye had the mouse in sight in every picture of the 12 checked episodes, so touch had no gap to fill.

## The harder setting, `rand-full`: 148 of 150, then 150 of 150 after one fix

One camera is moved, and the lights and table top change. The body is still the same file. The eye is new (`eye-full.npz`).

| from images, no touch, 150 fresh seeds each | success % | median time |
|---|---:|---:|
| **first frozen run**, seeds 8000000 to 8000149 (`FROZEN-full.txt`) | **98.7** (148) | 3.9 s |
| table height fixed, frozen again, seeds 8000150 to 8000299 (`FROZEN-full-2.txt`) | 100 (150) | 3.9 s |
| PyRUA-Dex, best published, 3 x 50 | 98.0 | |
| best policy trained on demonstrations (GR00T N1.5) | 74.0 | |

**This is level with PyRUA-Dex, not a win over it.** The gap is within chance, and it is told less than we are (see the top of this page).

- **Both misses had one cause, in the shared kit.** The mouse was placed to within 5 mm, but the table height was off by 5 cm in one episode and 48 cm in the other.
  A table mark beside or behind the wrist camera's lens was misread once. There a pixel means almost no height, so the fit gave that one reading
  100 to 1000 times the weight of all others and never forgot it. Marks closer than 15 cm to the lens, or more than 6 cm from the usual height, are now skipped.
  Both missed seeds then succeed; they are practice seeds now and are not counted above.
- **Clicks.** 146 of the 148 and 143 of the 150 wins followed a deliberate press. In the rest the button was nudged before the press.
- **Eye error** over 12 practice episodes, before the fix, median and 95th percentile: mouse 0.8 and 2.3 mm; table height 0.6 and 3.6 mm; the moved camera 4.8 and 11.5 mm.
- **Cost:** 12,000 pictures (25 minutes) and 45 minutes of training on 4 CPU cores, starting from `eye.npz`. Practice before each freeze: 32 of 32, then 20 of 20.
- **Not run:** touch in this setting.

**Lesson.** Check the measurement everything stands on. The body already bets on "beside the mouse" and that bet missed at once, but its only answer was to try the same thing again.
A body that felt the table with a fingertip could have caught the bad height by itself.

`clip-pixels-full.mp4`: seeds 8000071 (a miss before the fix), 8000150 and 8000200, all with the fixed kit. The moved camera is on the left.

`clip-pixels.mp4`: three of the scored scenes through the left, right and wrist cameras, with the eye's estimate drawn as dots (green mouse body, orange left button). The dots trail a moving mouse because the eye reports 0.08 to 0.2 s late.
