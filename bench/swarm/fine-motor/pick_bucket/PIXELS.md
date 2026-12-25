# pick_bucket from the camera images

| eyes | touch | success, 150 fresh seeds (6000000-6000149) | median time to success |
|---|---|---:|---:|
| benchmark images | no | **100.0** (150/150) | 7.7 s |
| benchmark images | yes | **100.0** (150/150) | 7.3 s |

Touch saved 0.4 s per episode (median, same seeds) and there was no success left for it to add.
The touch run was interrupted after 85 seeds, all won, and the remaining 65 were run later with the same frozen files. No seed was scored twice.
Part 1 therefore survives only as its printed log, part 2 as the usual JSON.

Best published for `rand-obj` that we know of: **99.3** ([PyRUA-Dex](https://arxiv.org/pdf/2611.33144), 3 x 50 episodes), programs written by coding agents, from
images, with no demonstrations and no camera calibration. So this score is level with the best, not ahead of it. An earlier version of this page named
84.0 (pi0.5, the best in the original benchmark paper) as the best published. **It is not the same setting** either:

- The eye was trained on 9,000 practice pictures labelled by the simulator. It knows each object's shape and where the fixed cameras stand.
  PyRUA-Dex mentions neither for its programs; it finds objects with a pretrained segmentation model (SAM 3). The benchmark paper's policies learned from 100 human demonstrations.
- The body was written with the scene's dimensions to hand and knows the handle's hinge.
- This eye would not handle `rand-full`. A second one does, below.

**The body is the frozen one from [REPORT.md](REPORT.md), unchanged.** It won 20/20 development seeds on the first try, so nothing was tuned
on images. Body, eye and kit were hashed and pushed before the scored seeds ran (`FROZEN-pixels.sha256`). The JSON says `kind: dev`
only because the runner uses that word whenever seeds are given by hand.

## The eye
Pictures came from episodes played by the frozen body and by `history/05`, on practice seeds. Learning took 35 minutes on 4 cores and started
from `hammer_nail/eye.npz`, another task's network, for everything but the last layers. Error over 12 practice episodes (12/12 won), median and 95th percentile:

| | seen | position, mm | angle, deg |
|---|---:|---:|---:|
| bucket | 100% | 0.7 / 2.3 | 0.2 / 1.2 |
| handle | 100% | 0.7 / 2.3 | 0.3 / 1.3 |
| food box | 98% | 1.5 / 10.1 | 2.0 / 17.1 |
| table height | 100% | 0.4 / 1.8 | |

That is better than the camera tier (3 mm, 2 deg) for the bucket and handle. The box is read worst; we did not break that down by stage.
Poses arrive 0.08 to 0.2 s after the picture. The body had been stress-tested at three times the camera tier's error, which left room to spare.

## The harder setting: `rand-full`

One camera moved, lights and table top changed. Same frozen body, still not one line changed.

| 150 fresh seeds (8000000-8000149), frozen first | success | median time to success |
|---|---:|---:|
| ours, from images, no touch | **100.0** (150/150) | 7.7 s |
| best published: [PyRUA-Dex](https://arxiv.org/pdf/2611.33144) (3 x 50 episodes) | 91.3 | |
| best trained policy in the benchmark paper: pi0.5 | 78.7 | |

The differences listed at the top hold here too. The one that matters most: our eye learned from simulator labels in this very setting and is told where
the three cameras that do not move stand. PyRUA-Dex gets no calibration at all. The eye is not told where the moved camera stands and works it out.

The eye (`eye-full.npz`) is the kit's `--full` recipe: 12,000 new practice pictures, 45 minutes of learning from `eye.npz`. On 12 practice episodes (12/12 won), median / 95th percentile:
bucket and handle 1.0 / 2.2 mm, box 1.7 / 8.0 mm, table 2.4 / 6.3 mm, place of the moved camera 8 / 33 mm. Then 20/20 development seeds, freeze (`FROZEN-pixels-full.sha256`), confirm.

The run was cut off once, after 84 seeds, all won. The remaining 66 ran later with the same frozen files and no seed was scored twice.
Seeds 8000060-8000083 therefore survive only as a printed log. Touch was not run in this setting.
