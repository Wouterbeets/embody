# fold_glasses from the camera images: 150 of 150

The same frozen body as in [REPORT.md](REPORT.md), not one line changed. It is no longer told where anything is.
`kit/pixels.py` works out the glasses, both temples, the case and the table height from the four pictures the benchmark gives its own policies.

| fresh scenes, frozen first (`FROZEN-pixels.sha256`) | success | median win |
|---|---:|---:|
| from images, no touch, seeds 6000000 to 6000149 | 150/150 | 14.8 s |
| from images, touch, the first 24 of the same scenes | 24/24 | 14.7 s |
| PyRUA-Dex, best published, told less than ours | 88.0% | |
| best policy trained on demonstrations, from the same cameras (pi0.5) | 72.0% | |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 88.0 here, and 83.3 in the harder `rand-full` setting (best trained policy there: 39.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

No errors. 150 of 150 puts the true rate above about 97.5% (95% confidence).
With nothing left to fail, touch could only save time here, so that run was kept short. It saved none: the median difference on the same scenes is under 0.1 s.

**What still differs from the trained policies**

- They learned from 100 human demonstrations and had no labels. We used no demonstrations, but our eye learned from the simulator's true poses
  in 9,000 practice pictures. Training started from the hammer_nail eye, not from nothing.
- Our eye knows each object's shape and where the fixed cameras stand. The body's plan was written for this one task.
- Object placement is randomised, camera placement and lighting are not (`rand-obj`). The harder `rand-full` setting is not attempted.
- Pictures are taken every 0.12 s and used 0.08 s later. On our CPU, drawing and reading them takes longer than that, so this is not real time.

**How well it sees.** On 12 practice episodes (all won), median and 95th percentile error:

| | mm | degrees |
|---|---:|---:|
| lenses | 0.9 / 2.6 | 0.6 / 2.1 |
| temple 0 | 1.1 / 4.0 | 0.5 / 3.3 |
| temple 1 | 1.2 / 3.7 | 0.6 / 2.0 |
| case | 0.7 / 2.1 | 0.2 / 0.6 |

The brief expected the hand to hide the glasses and their hinges. It mostly does not: three fixed cameras around the table kept every part in view on every look.
So the guessing the body learned for the `covered` setting was never needed here, and that setting is harsher than the benchmark's real cameras.
The wrist camera reads marks about six times worse than the fixed ones, because the glasses fill or leave its view up close.

Practice before freezing: 12 of 12, then 20 of 20 on seeds 0 to 19. Nothing was tuned on them.
Machine restarts cut the confirmation off twice. The 32 scenes whose records were lost that way were played again with the same frozen files. All 32 had been won the first time too.
