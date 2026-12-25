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
The trained policies had neither. They had 100 human demonstrations, which we did not use. Moved cameras, changed lights and new table tops (`rand-full`) are below, unfinished.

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
so that setting was harsher than the pictures are. A second body that trusts its grip while the disc is out of sight (`history/06-trust-the-grip.py`) won 12 of 12
practice episodes with `covered`, and 5 of 8 with the first eye, where the frozen body won none. It was not needed here and has no confirmed score.

## Harder setting, `rand-full`: PARTIAL, practice only, no score

One camera moved, other lights and table tops. Work stopped before the confirmation, so nothing here compares with the published 95.3 (PyRUA-Dex)
or 33.3 (best trained policy). Seeds 8000000 to 8000149 have not been opened.

| body, all with the same `eye-full.npz` | practice episodes from images |
|---|---:|
| `body.py`, unchanged | 0 of 12 |
| `history/06-trust-the-grip.py` | 9 of 12 |
| rewritten `body_pixels.py`, first version | 22 of 23 (15 of 16, then 7 of 7 new) |
| + better placing of the board | 4 of 4, all of them episodes lost before |
| + left pinch aimed 3 mm deeper: **the version in this folder** | **not played from images yet** |

These were drawn with coarser shadows (`FM_SHADOW=1024`), and the later versions were changed after looking at some of the same episodes.
The current version also won 47 of 48 with `covered` and 47 of 48 with `camera` (made-up pose errors, seeds 424 to 471). Seed 443 was lost in both, during the left hand's half; the cause is not traced.

- `body_pixels.py`: `524130ae58a5944a3dafd433da881ad80c10c92cb668e6dba82169d69eff3c6d`
- `eye-full.npz`: `926bbf2bdae65c524a1b8e8b67b87858f02a5a4361e11375635fbf68edfa7faf` (12,000 pictures, 4,000 of them from step 330 on; 45 minutes of training from `eye.npz`)

**Why the unchanged body lost.** The moved camera is the only one not on a wrist, and an arm often stands between it and the discs.
The kit then rightly says "not seen" (medium disc seen in 12% of looks), and that body cannot work with an unseen disc.

**What the rewrite does.** It finds the board once, from the known start layout. After that a disc is on its first post, in the hand, or on post C, and sight only overrules that
when it disagrees by 4 cm for 0.3 s. The pick itself says how the disc sits in the hand, so an error in the board's place cancels at the other post.

**Placing the board.** An arm in the way gives whole runs of readings that are centimetres off. Horizontal error over 25 practice starts:

| way to combine the looks before the pick | median | worst |
|---|---:|---:|
| mean of all four things | 1.8 mm | 7.8 mm |
| median of all four | 1.0 mm | 3.4 mm |
| median of board and small disc (used) | 0.6 mm | 2.2 mm |

**How much error the body takes.** With exact poses and the board shifted on purpose, it won at 4, 6 and 8 mm both ways along each axis, except 6 and 8 mm towards -x, where the left pinch slipped (0 of 8).
Aiming that pinch 3 mm deeper fixed it: 36 of 36 along x, up to 8 mm either way. The y and z shifts were not repeated after that change.

**Next steps**

1. Play 20 new practice episodes from images with full pictures: `python run.py ../bimanual_hanoi/body_pixels.py bimanual_hanoi --eyes pixels --full --seeds 0:20`, from `kit/`.
2. Freeze body and eye, push, then `--confirm --full --seeds 8000000:8000150`. Expect about two hours on 4 cores. Run it in parts, because a machine stop loses the part in progress.

## What to change first

- For worse cameras, start from `body_pixels.py`. Its tolerances are `FAR` (4 cm) and `DOUBT` (15 ticks), for when sight overrules the grip, and `DEEPER` (3 mm), the left pinch's aim. After changing them, re-run `covered` and `camera`.
- Before training an eye on a long task, count the practice pictures from each stage.
