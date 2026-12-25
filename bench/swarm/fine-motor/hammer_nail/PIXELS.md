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
