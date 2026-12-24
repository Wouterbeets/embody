# pick_bucket from the camera images

| eyes | touch | success, 150 fresh seeds (6000000-6000149) | median time to success |
|---|---|---:|---:|
| benchmark images | no | **100.0** (150/150) | 7.7 s |
| benchmark images | yes | **100.0** (150/150) | 7.3 s |

Touch saved 0.4 s per episode (median, same seeds) and there was no success left for it to add.
The touch run was interrupted after 85 seeds, all won, and the remaining 65 were run later with the same frozen files. No seed was scored twice.
Part 1 therefore survives only as its printed log, part 2 as the usual JSON.

Best published for `rand-obj`: 84.0 (pi0.5, from images). The score is fairer than our pose tiers but **still not the same setting**:

- The eye was trained on 9,000 practice pictures labelled by the simulator. It knows each object's shape and where the fixed cameras stand.
  The published policies had neither. They had 100 human demonstrations, which we did not use.
- The body was written with the scene's dimensions to hand and knows the handle's hinge.
- `rand-full`, which also moves the cameras and changes light and table, was not tried and this eye would not handle it.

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
