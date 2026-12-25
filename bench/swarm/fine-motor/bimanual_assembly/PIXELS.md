# bimanual_assembly from the benchmark's own camera images: 150 of 150

| 150 fresh seeds (6000000 to 6000149) | success | median time |
|---|---:|---:|
| from images, no touch | 150/150 | 11.4 s |
| from images, touch | 150/150 | 11.4 s |
| PyRUA-Dex, best published, told less than ours | 34.0% | |
| best policy trained on demonstrations, from images (DP-T, `rand-obj`) | 4.7% | |

**Best published method:** [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026) scores 34.0 here, and 19.3 (26.0 before its last refinement) in the harder `rand-full` setting (best trained policy there: 1.3). A coding agent writes its programs, without demonstrations. It is told less than we are: uncalibrated cameras, no object shapes, no simulator labels.

No errors. One bet missed in the 300 episodes: with touch, seed 6000107 gave up its first search for the hole, lined up again and won at 19.3 s. `body_pixels.py` (sha256 `9a9112f0...`) and `eye.npz` (`65ce2a69...`) were hashed and pushed before the run and still
matched after it. The machine stopped at episode 120; seeds 6000100 to 6000149 were then played from the start of that block, and the 20 already
played came out step for step the same. The touch run stopped the same way and was resumed from seed 6000075; of the 12 played twice, one ended a step earlier.

**The old body scored 0 of 4.** `body.py` decides once, early on, whether its eyes are exact or shaky. Readings from pictures come at half the rate it
expected, so it saw too few to tell, took them for exact, swung the peg too fast and lost it. I stopped that baseline after four practice episodes, all the same.

**What changed in the body** (`diff body.py body_pixels.py`, 22 new lines, all in how sight is read):
- it always treats sight as shaky, and allows for pictures arriving 4 ticks late, not 3;
- a resting thing is placed by the median of its last readings, so one bad picture does not move it;
- in the hand it no longer expects one steady offset for the whole episode, and far-out readings count less.

Practice before the freeze: 28 of 28 without touch, 8 of 8 with it. Nothing in the movements was touched.

**What the eye does.** Three pictures (one fixed camera, one on each wrist) every 6 ticks; a small network marks points, a fit makes poses.
Median and 95th percentile error over the 36 practice episodes won: tray in the hand 0.2 and 0.6 mm; peg in the hand 2.3 and 6.1 mm, 1.0 and 3.6 degrees.
The finger joints correct the peg: at the first try for the hole the tip was 0.85 mm off sideways (worst 1.9), with 2.4 mm to spare.
In 6 of the 36 the passing arm hid the peg for a quarter of a second to 1.7 seconds, and the eye reported it 70 to 80 degrees wrong while calling it seen. The body
recovered once the view cleared. The peg's spin is a guess and is never used.

**What it cost.** 9,000 labelled practice pictures (28 minutes) and 35 minutes of training on 4 CPU cores, starting from the hammer_nail eye.
I made practice episodes in `kit/pixels.py` run on to about step 700. Before, no picture showed the insertion.

**Touch** added nothing. The wrist force already feels the peg land; 15 of the 150 episodes ended at a different step, all 150 were won either way.

`clip-pixels.mp4` (about twice real speed): scored seed 6000000 through the fixed, right wrist and left wrist cameras, with what the body believes drawn as dots (red peg, green tray).

## Read this next to the published number

- Same cameras, picture size and placement range. Not the same recipe: our labels come from the simulator, and the eye knows the objects' shapes and
  where the cameras stand. The trained policies had neither, but learned from human demonstrations, which we did not use.
- The published scores are 3 x 50 episodes on their own seeds. Ours are 150 on seeds picked here.
- Lighting, textures and camera position stay at the `rand-obj` setting. None was varied, so expect trouble if they change.

## If you patch this

"Pose tier" numbers are from `REPORT.md`, same movements, 40 seeds.

| change first | where | what breaks |
|---|---|---|
| another peg or hole size | `TRIES`, `TIP`, `FLOOR`, `RIM`, `GAPS`, width limits in `Body.feel` | the hole search steps 3.2 mm because the gap forgives 2.4. Always trying one spot: 67.5% (pose tier) |
| another hand | `CHAIN`, `HAND`, `HOLD`, `DEPTH` | the finger-joint ruler goes wrong in silence. Without it: 57.5% (pose tier) |
| another camera rate or delay | `Sight.LATE`, `eye.held > 6`, `self.held < 6` | not measured. The counts are in pictures, not seconds |
| a new eye | the two jitter pairs in `Body.reset`, `Sight.START` | not measured. Get them from `pixels.py check` |

Weak spots: `Sight` mixes the filter with grasp bookkeeping, and `blurry` is now always true, so the branches for exact sight are dead code to delete first.
The body ignores `obs['seen']`; trusting it would not have helped in the six cases above.

## With a moved camera, other lights and other tables (`rand-full`): unfinished, no score

Stopped on 25 December 2026, before the new body and the new eye had played a single episode. Best published to compare with later: 19.3% (PyRUA-Dex).

| what | result |
|---|---|
| `body_pixels.py` with a first `rand-full` eye, practice seeds 0 to 19 | 4 of the 14 episodes that finished (`practice-full-partial.json`) |
| `body_full.py` with the present `eye-full.npz` | **never played** |
| 150 fresh episodes (8000000 to 8000149) | **not run**, seeds untouched |

Take the 4 of 14 as a rough baseline only: six episodes never finished because the machine ran out of memory, shadows were drawn coarser than the benchmark's,
and the eye's code may have changed under the later episodes.

**What the recordings of those episodes showed**
- *The eye lost the peg once the hand carried it.* Good marks seen by the wrist camera were not counted, so the last pose was kept. In seed 0 it was 345 mm off
  while the peg truly went into the hole, and the body would not believe it. Now the eye follows a thing that moves with a hand, trusts the wrist camera past
  its own fingers, and allows for not knowing exactly where the moved camera stands (`FOLLOW` in `kit/pixels.py`, this task only). Refitted offline on the
  first 90 looks of each episode, still with the first eye: held peg off by 1.7 to 7.8 mm (median per episode) in 12 of the 14. The peg was never held in
  seed 10, and seed 3 still failed.
- *A bad grasp went unnoticed* (tray in seeds 9 and 12, peg in seed 3). The finger joints show it plainly: 109 mm apart around the tray, 63 mm when it is gone;
  34 mm around the peg, 25 or less in seed 3. `body_full.py` checks this and tries again.
- *Table height was up to 14 mm off*, so `body_full.py` measures lifting from where the tray stood.

**The present eye** (`eye-full.npz`): 20,000 pictures, 45 + 90 minutes of training. Median mark error 2.6, 3.1 and 3.2 pixels of 640 (moved, right wrist, left wrist
camera) on kept-aside pictures. After the first 45 minutes it was 3.4, 2.7 and 4.3, on a different kept-aside set.

sha256: `body_full.py` 4fbaa64ee86edf2e, `eye-full.npz` f753667b8bcf6e4c. Not a freeze: nothing has been confirmed with them.

**Next step**, from `kit/`: `python run.py ../bimanual_assembly/body_full.py bimanual_assembly --eyes pixels --full --seeds 0:20` (with nothing else running, it needs about 9 GB).
Fix what fails, freeze, then `--confirm --full --seeds 8000000:8000150`. The pictures were not kept; `gather --full` makes them again in about an hour.
