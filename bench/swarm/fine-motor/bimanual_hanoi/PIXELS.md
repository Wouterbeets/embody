# Hanoi with two hands, from the camera images: 150 of 150

The same body as in [REPORT.md](REPORT.md), not one line changed, played from the pictures DexJoCo gives its policies.
Every board, disc and table reading comes out of those pictures through `kit/pixels.py`.

| success %, `rand-obj` | episodes | |
|---|---:|---|
| **this body, camera images, no touch** | 150 | **100** |
| this body, camera images, touch | 150 | 100 |
| PyRUA-Dex, best published, told less than ours | 150 | 99.3 |
| best policy trained on demonstrations, camera images (DP-T) | 150 | 24.7 |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 99.3 here, and 95.3 in the harder `rand-full` setting (best trained policy there: 33.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

No errors and no missed bets in either run, and touch changed nothing: all 150 episodes took exactly as many steps with it as without. The median win takes 13.7 s of the 30 s allowed. 150 of 150 puts the true rate above about 97.5% (95% confidence).
Body and eye were frozen and pushed first, then run on seeds 6000000 to 6000149, in batches.
The touch run was cut off twice by machine stops and started again from its first seed. The 20 episodes finished before those stops were all wins and are not counted.

- `body.py`: `d575d5f1da7e3e2e0cce28997a163c9527e6a8080974d32206254ae4605eb448`
- `eye.npz`: `cb85d07466b306c73cba04a06fc157ac1d0d0cea2e59aa5d670788fe9fa4f763`

**Not identical to the published setting.** Our eye was trained on simulator labels, and it knows each object's shape and where the fixed cameras stand.
The trained policies had neither. They had 100 human demonstrations, which we did not use. Moved cameras, changed lights and new table tops (`rand-full`) are untested.

## The first eye failed: 0 of 8

It was trained on 5,000 pictures, starting from hammer_nail's eye. It read the right hand's half to about 1 mm, then lost the left hand's half.
Nearly every practice episode had ended before the left hand did anything, so the eye had almost never seen that stage.
The cause was in the kit: practice called the body's `sense` twice per tick, which breaks a body that counts ticks there. This is fixed for every task.

The second eye had 3,000 more pictures, all from step 330 on, and 40 more minutes of training. On practice episodes:

| part | median error | 95% of readings within |
|---|---:|---:|
| board with posts | 1.2 mm, 0.3 deg | 5.7 mm, 1.2 deg |
| medium disc (right hand) | 1.2 mm, 1.0 deg | 3.9 mm, 2.1 deg |
| small disc (left hand) | 0.6 mm, 0.6 deg | 2.6 mm, 2.5 deg |
| table height | 0.9 mm | 2.3 mm |

These come from 8 episodes drawn with coarser shadows. The unchanged body won all 8, and 8 of 8 with full pictures.

## What this says about the hidden disc

With the `covered` sensor setting, where a disc near a hand cannot be seen, this body scores 0. The real cameras still found the disc in the hand,
so that setting was harsher than the pictures are. `body_pixels.py` is a second body that trusts its grip while the disc is out of sight. It won 12 of 12
practice episodes with `covered`, and 5 of 8 with the first eye, where the frozen body won none. It was not needed and has no confirmed score.

## What to change first

- For worse cameras, start from `body_pixels.py`. `USUAL` (where a disc normally sits in the hand) and `DOUBT` (15 ticks of contradicting sightings before it believes a drop) are its two tolerances.
- Before training an eye on a long task, count the practice pictures from each stage.
