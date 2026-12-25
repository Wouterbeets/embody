# hammer_nail from the camera images: 150 of 150

The same frozen body as in [REPORT.md](REPORT.md), not one line changed. It is no longer told where anything is.
`kit/pixels.py` works out the hammer, nail, wood and table height from the four pictures the benchmark gives its own policies.

| 150 fresh episodes (seeds 6000000 to 6000149), frozen first | success | median win |
|---|---:|---:|
| from images, no touch | 150/150 | 5.7 s |
| from images, touch | 150/150 | 5.7 s |
| PyRUA-Dex, best published: agent-written programs from the same cameras, told less than ours | 98.0 | |
| best policy trained on demonstrations (pi0.5) | 84.7 | |

No errors and no missed bets. 150 of 150 puts the true rate above about 97.5% (95% confidence).

**What still differs from the published policies**

- They learned from 100 human demonstrations and had no labels. We used no demonstrations, but our eye learned from the simulator's true poses
  in 9,000 practice pictures.
- Our eye knows each object's shape and where the fixed cameras stand. The body's plan was written for this one task.
- Object placement is randomised, camera placement and lighting are not (the benchmark's `rand-obj` setting). The harder `rand-full` setting is below.
- Pictures are taken every 0.12 s and used 0.08 s later. Drawing and reading them takes longer than that on our CPU, so this is not real time yet.

**How well it sees.** Marks land within half a pixel of 640 (median, fixed cameras) and about 6 pixels in the moving wrist camera. In one practice episode
the median error was 1.2 mm and 0.8 degrees for the hammer, 3.0 mm for the nail and under 0.3 mm for the table.

Practice first: 20 of 20 on seeds 0 to 19. Nothing was tuned after that. Files: `eye.npz`, `FROZEN-pixels.sha256`, `results/confirm-pixels.json`, `results/confirm-pixels-touch.json`.

## With a moved camera, other lights and other table tops (`rand-full`): 150 of 150

The body is still the same frozen file. Only the eye is new (`eye-full.npz`), and it is never told where the moved camera stands.

| `rand-full`, from images, no touch | success |
|---|---:|
| ours, 150 fresh episodes (seeds 8000000 to 8000149), frozen first | 150/150 |
| PyRUA-Dex, best published: agent-written programs, told less than ours | 88.0 |
| best policy trained on demonstrations (GR00T N1.5) | 38.7 |
| ours before the new eye, practice episodes | 4 of 12 |

Median win 5.9 s, no errors. 150 of 150 puts the true rate above about 97.5% (95% confidence).

**What it took.** 12,000 practice pictures and 45 minutes of training gave 34 of 36 practice episodes. Both failures had a nail placed wrongly, by up to 4 cm.
Hidden behind the arm it was still reported with confidence, and in one of them the moved camera was also placed 5 cm off. The kit now works out which views the arm
blocks, and uses the things on the table to place the camera. After that 28 of 28 practice episodes were won, the two failures among them, and nothing was changed again.

**Still easier than the published setting:** the eye learned from simulator labels under the same kinds of light and table top, and it knows each object's shape,
where the two other fixed cameras stand, and the moved camera's focal length. PyRUA-Dex has none of that.

Files: `eye-full.npz`, `FROZEN-full.sha256`, `results/confirm-full.json`.

`kit/pixels.py` gained a fix to the table-height fit after this run, found on click_mouse. The version scored here is the one in commit 4bab918.
