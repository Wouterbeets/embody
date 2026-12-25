# bimanual_microwave_cook from the benchmark's own camera images: 150 of 150, after one repair

| | success % | episodes | median time |
|---|---:|---:|---:|
| from images, no touch, fresh seeds 6000000 to 6000149 | 100 | 150 | 13.3 s |
| from images, touch, same seeds | 100 | 150 | 13.3 s |
| the earlier frozen `body.py`, unchanged, practice seeds 0 to 19 | 70 | 20 | |
| PyRUA-Dex, best published, told less than ours | 97.3 | 3 x 50 | |
| best policy trained on demonstrations, from images (DP-T, `rand-obj`) | 73.3 | 3 x 50 | |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 97.3 here, and 98.0 in the harder `rand-full` setting (best trained policy there: 69.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

`body_pixels.py`, `body.py` and `eye.npz` were hashed and pushed before the fresh seeds were played ([FROZEN.txt](FROZEN.txt)). No errors in either run.
The touch run was interrupted by a machine restart after 8 episodes, all won, and started again from the first seed with the same files.

**What failed first.** Unchanged, the body won 14 of 20. All six losses had one cause: an arm hides the food from the cameras,
the eye still reports a place for it (up to 7 cm off, and up to 40 cm while the food is carried), and the body believed that.

**The repair.** `body_pixels.py` keeps its own belief about the food. While it lies still, that is the median of up to nine looks.
While pinched, it is where the hand is. After release, it is straight below where the hand opened, until three looks disagree.
Just before pinching, the arm goes home if the food has not been seen well. The door angle ignores one odd look when no hand is on the door.
It then won all 8 of the practice seeds rerun (7 and 11 to 17), and 30 of 30 on new practice seeds 20 to 49.

**The eye.** One fixed camera and the two on the wrists. A small network marks points on each object and a fit turns them into poses.
In the traces checked: microwave within about 2 mm, table height 1 mm, food within about 10 mm when in view.
It learned from 5,064 pictures of our own practice episodes in 35 minutes on 4 CPU cores, starting from the hammer_nail eye.

**Touch** added nothing here: the same score and the same median time.

## Read this next to the published number

- Same cameras, picture size and placement range. Not the same recipe: our labels come from the simulator, and the eye knows the
  objects' shapes and where the cameras stand. The trained policies had neither, but learned from human demonstrations, which we did not use.
- The eye looks every 15 ticks, 3.3 times a second, not the kit's usual 8, because drawing the pictures is slow on this machine.
  That makes the task harder for the body, not easier. Repeat with `--eyes pixels --every 15`.
- The published scores are 3 x 50 episodes on their own seeds. Ours are 150 on seeds picked here.
- Lighting, table texture and camera position stay at the `rand-obj` setting and were not varied.
- The result files say `kind: dev` only because the seeds were given by hand. Apart from the touch restart, each was played once per setting.

## If you patch this

The body stays as frozen. It predates the patchability rule, so these are the places to start, and none of the tolerances below has had its range measured.

- **First change:** `Body.eye` in `body_pixels.py` does three jobs in one function: the door angle filter, the food's place in the hand, and the food's
  place at rest. Split it in three before touching a number. The skills only read `self.food`, `self.angle` and `self.box`, so they need no change.
- **Other food or another hand:** `HANG`, where the food sits in a closed pinch (6.3 cm along the fingers, 8.8 cm out of the palm). If it is wrong, the food is
  looked for in the wrong place after a drop. The .118 m thumb gap in `body.py` `feel` is what says "holding" without touch.
- **A slower or later camera:** `deaf = 22` ticks (0.44 s), how long looks are ignored after touching the food. It must stay longer than one look interval plus the delay.
- **A noisier eye:** .15 rad for an odd door look, and .03 m for a food height that cannot be real. Too tight and the body ignores the truth.
- After any patch, rerun practice seeds 7, 11 to 14 and 16. The unchanged body lost those.

## The harder setting, `rand-full`: unfinished, practice only

Stopped on 2026-12-25 before the confirm. **There is no held-out score here**, so nothing to hold against the published 98.0 (PyRUA-Dex) or 69.3 (best trained policy).
All of it is practice, from images, without touch, `--every 15` ([practice-full.json](practice-full.json)):

| body and eye | practice seeds | won |
|---|---|---:|
| `body_pixels.py` unchanged, first `eye-full.npz` | 0 to 11 | 9 of 12 |
| `body_full.py`, same eye | the 6 losses among the unchanged body's first runs (0, 5, 6, 90004, 90010, 90011) and 2 slow wins (7, 90002) | 6 of 8 |
| `body_full.py`, retrained eye | the same 8 | 8 of 8 |
| `body_full.py`, retrained eye | 12 to 19, not used for the fix | 7 of 8 |

The unchanged body also won 9 of 12 in `check` (seeds 90000 to 90011, a look every 6 ticks, before the kit's table height fix). 90004, 90010 and 90011 come from there.

**Why it lost.** Every loss of the unchanged body was the same: the moved camera often has an arm between it and the food, so the food was never seen
well enough to grasp, and the body waited for a better look until time ran out. The microwave, door and table stayed within a few millimetres.

**The change.** `body_full.py` adds one reflex: before each grasp the right hand holds its own wrist camera over the food, and only looks from there count.
The eye had never seen food from above, so 6,000 pictures from that angle were added to the first 12,000 (`gaze.py` plays them) and it trained 30 minutes more, after a first 45 that started from `eye.npz`.

**The one loss left, seed 19.** The food's position was known to about 5 mm and the pinch still missed four times, after the first one nudged the food. So it is not the position.
The cause was not found. The food's direction, which sets how the hand turns, was not checked and is the first thing to look at.

**Next steps**

1. Record seed 19 and compare `along` with the food's true direction; patch the pinch if that is not it.
2. Play 20 new practice seeds, from 20 up. Rerun 0, 5, 6, 7, 90002, 90004, 90010 and 90011.
3. Hash `body_full.py`, `body_pixels.py`, `body.py`, `eye-full.npz` and the kit, push, then score once. Seeds 8000000 to 8000149 have not been played by this task:
   `python run.py ../bimanual_microwave_cook/body_full.py bimanual_microwave_cook --eyes pixels --full --every 15 --seeds 8000000:8000150`

The practice pictures were not kept in the repository. The two `gather` commands (in `gaze.py` and in [the brief](../PIXELS.md)) make them again in about 40 minutes.
