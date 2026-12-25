# Fine motor control

Can the kitchen recipe do precise hand work? Fast code moves the hand and bets on what should happen next.
When a bet misses, a model reads the counterexample and rewrites the code. The 95-line `embody.py` is unchanged.

Every bench here is somebody else's, runs in MuJoCo on a CPU, and is scored by its own success rule.

## Where this stopped (25 December 2026)

Work was stopped on purpose, with nothing left running.

- **Normal setting, from camera images: done.** All 11 DexJoCo tasks won 150 of 150 fresh episodes.
- **Harder setting (`rand-full`), from camera images: 7 of 11 done.** Hammer, bucket, glasses, plant and iPad won 150 of 150; mouse and photograph 148.
  Tongs, Hanoi, peg and microwave are partial. Their folders say what is left.
- **Told the positions:** ALOHA 2 of 2 tasks at 100, Adroit 4 of 4 at 99.3 or more, G1 hands 3 of 3 at 99.3 or more, Shadow Hand 4 of 4 measured.
- **Next, in this order:** confirm tongs, microwave and Hanoi in the harder setting; retrain and score the peg; then drop the help we still get,
  first the simulator labels and the known object shapes. Until that is done our scores are not like for like with PyRUA-Dex.

## Read this before comparing numbers

- **No human demonstrations.** The published DexJoCo and ALOHA policies learned from them. We do not open those files.
- **In the first column our bodies are given object poses. The published policies mostly work from camera images.** That is a large
  advantage, so our scores are not a like-for-like win over theirs. The `camera` tier (15 Hz, 66 ms late, 3 mm and
  2 deg bias, jitter) narrows the gap but is still not vision. The second column is vision.
- **No simulator inside the body.** Planning by copying the simulator's state is a different claim. If a bench needs it,
  report it separately, labelled `planner`.

## Published numbers (success %)

DexJoCo, 11 tasks, object placement randomised (`rand-obj`), 3 x 50 episodes ([paper](https://arxiv.org/abs/2605.16257), Table II).
Our worlds use the later v1.1 code at the commit pinned in `kit/setup.sh`.

**The number to beat is [PyRUA-Dex](https://arxiv.org/abs/2611.33144) (November 2026), and it is close kin to ours:** a coding agent writes the programs, no
demonstrations, from camera images. It is told less than we are. It uses uncalibrated cameras, a general segmentation model and no object shapes, while our eye
knows each object's shape and the fixed cameras, and learned from simulator labels. The policies in the last columns were trained on human demonstrations.

**We have two kinds of score, in two columns.** "Told the positions" is the camera-like pose tier without touch, with the exact-pose score
in brackets. It is not comparable with the published columns. "From images" uses only the benchmark's own camera pictures and
the arm and hand's own joint readings ([how](PIXELS.md)). It is the one to hold against the published scores, and even there ours differs:
the eye learned from simulator labels and knows each object's shape. Every score is 150 fresh episodes unless marked.

| task | ours, told the positions | ours, from images | PyRUA-Dex | best trained policy | by | DP-T | DP-C | ACT | pi0.5 | GR00T N1.5 |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| hammer_nail | [99.3 (100)](hammer_nail/REPORT.md) | [100](hammer_nail/PIXELS.md) | 98.0 | 84.7 | pi0.5 | 81.3 | 58.7 | 50.0 | 84.7 | 67.3 |
| click_mouse | [100 (100)](click_mouse/REPORT.md) | [100](click_mouse/PIXELS.md) | 98.7 | 85.3 | GR00T | 62.0 | 74.0 | 61.3 | 64.7 | 85.3 |
| pick_bucket | [100 (100)](pick_bucket/REPORT.md) | [100](pick_bucket/PIXELS.md) | 99.3 | 84.0 | pi0.5 | 83.3 | 70.0 | 64.0 | 84.0 | 72.0 |
| pinch_tongs | [99.3 (100)](pinch_tongs/REPORT.md) | [100](pinch_tongs/PIXELS.md) | 100 | 57.3 | DP-C | 22.7 | 57.3 | 31.3 | 24.0 | 12.7 |
| fold_glasses | [100 (100)](fold_glasses/REPORT.md), second body | [100](fold_glasses/PIXELS.md) | 88.0 | 72.0 | pi0.5 | 53.3 | 54.0 | 47.3 | 72.0 | 27.3 |
| water_plant | [100 (100)](water_plant/REPORT.md) | [100](water_plant/PIXELS.md) | 92.0 | 88.7 | pi0.5 | 84.0 | 63.3 | 47.3 | 88.7 | 72.7 |
| bimanual_unlock_ipad | [100 (100)](bimanual_unlock_ipad/REPORT.md) | [100](bimanual_unlock_ipad/PIXELS.md) | 100 | 52.0 | DP-C | 8.0 | 52.0 | 9.3 | 36.0 | 12.7 |
| bimanual_hanoi | [100 (100)](bimanual_hanoi/REPORT.md) | [100](bimanual_hanoi/PIXELS.md) | 99.3 | 24.7 | DP-T | 24.7 | 12.7 | 6.0 | 23.3 | 0.7 |
| bimanual_assembly | [100 (100)](bimanual_assembly/REPORT.md) | [100](bimanual_assembly/PIXELS.md) | 34.0 | 4.7 | DP-T | 4.7 | 3.3 | 0.0 | 2.7 | 0.7 |
| bimanual_microwave_cook | [100 (100)](bimanual_microwave_cook/REPORT.md) | [100](bimanual_microwave_cook/PIXELS.md) | 97.3 | 73.3 | DP-T | 73.3 | 54.0 | 66.0 | 60.0 | 50.7 |
| bimanual_photograph | [100 (100)](bimanual_photograph/REPORT.md) | [100](bimanual_photograph/PIXELS.md) | 66.7 | 56.7 | DP-T | 56.7 | 24.0 | 7.3 | 54.7 | 40.7 |

**The harder setting, `rand-full`:** one camera moved, lights and table tops changed, from images only ([how](PIXELS.md#the-harder-setting-rand-full)).

| task | ours, from images | PyRUA-Dex | best trained policy |
|---|---:|---:|---:|
| hammer_nail | [100](hammer_nail/PIXELS.md) | 88.0 | 38.7 |
| click_mouse | [98.7](click_mouse/PIXELS.md), level with PyRUA-Dex; 100 on 150 new seeds after a fix to the eye | 98.0 | 74.0 |
| pick_bucket | [100](pick_bucket/PIXELS.md) | 91.3 | 78.7 |
| pinch_tongs | [95.6, partial](pinch_tongs/PIXELS.md): 86 of 90, stopped before 150 | 91.3 | 28.7 |
| fold_glasses | [100](fold_glasses/PIXELS.md) | 83.3 | 39.3 |
| water_plant | [100](water_plant/PIXELS.md) | 79.3 | 75.3 |
| bimanual_unlock_ipad | [100](bimanual_unlock_ipad/PIXELS.md#the-harder-setting-rand-full), level with PyRUA-Dex | 99.3 | 32.7 |
| bimanual_hanoi | unfinished, [practice only](bimanual_hanoi/PIXELS.md) | 95.3 | 33.3 |
| bimanual_assembly | unfinished, [practice only](bimanual_assembly/PIXELS.md#with-a-moved-camera-other-lights-and-other-tables-rand-full-unfinished-no-score): the unchanged body won 4 of 14; the repaired eye and body are not scored | 19.3 (26.0 before refinement) | 1.3 |
| bimanual_microwave_cook | unfinished, [practice only](bimanual_microwave_cook/PIXELS.md#the-harder-setting-rand-full-unfinished-practice-only) | 98.0 | 69.3 |
| bimanual_photograph | [98.7](bimanual_photograph/PIXELS.md) | 47.3 | 23.3 |

The same three tasks with a Unitree G1 and its own Dex3-1 hand, standing on a 16 cm step: hammer_nail 100, click_mouse 100, pick_bucket 99.3
([report](g1_hands/REPORT.md)). No published number exists for that robot.

Shadow Hand, touch off / 92 touch sensors on. Both ours and theirs know the object's true pose; theirs is reinforcement learning
([paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC8275974/), convergence level). Scored at the last step of the episode.

| task | ours | published | |
|---|---:|---:|---|
| PenRotate | [88.0 / 88.0](HandManipulatePenRotate/REPORT.md) | 27 / 32 | it never reads touch. 80% on 400 practice episodes, so 88 is on the lucky side |
| BlockRotateXYZ | [94.0 / 93.3](HandManipulateBlockRotateXYZ/REPORT.md) | 92 / 93 | a match, not a win. Over two practice runs and 1,000 new seeds: 91.4 / 93.4 |
| Egg | 94.0 / 94.7 | 82 / 83 | [inhand/](inhand/) |
| Block | 64.6 / 77.8 on 1,000 new seeds after 35M practice steps (first confirmation, at 20M: 49.3 / 64.7) | 30 / 43 | [inhand/](inhand/) |

ALOHA, from camera images, 3 x 50 episodes ([ACT paper](https://arxiv.org/abs/2304.13705), Table I). Scripted demos / human demos:

| task | ACT | BeT | BC-ConvMLP | RT-1 | VINN | best later number found | ours told the positions |
|---|---:|---:|---:|---:|---:|---:|---:|
| transfer_cube | 86 / 50 | 27 / 1 | 1 / 0 | 2 / 0 | 3 / 0 | 95.9 / 78.1 ([DIC](https://arxiv.org/abs/2507.11296)) | [100](transfer_cube/REPORT.md) |
| insertion | 32 / 20 | 3 / 0 | 1 / 0 | 1 / 0 | 1 / 0 | 83.2 / 30.2 (same) | [100](insertion/REPORT.md) |

Adroit (Sparse-v2, 200 steps), only results reached without human demonstrations. All were trained on a dense reward.

| task | ours, told the positions | best published | by | also |
|---|---:|---:|---|---|
| door | [100 (100)](adroit/door/REPORT.md) | reaches 90 | DAPG paper, reinforcement learning from scratch, from state | |
| hammer | [99.3 (100)](adroit/hammer/REPORT.md) | 99.0 | State-to-Visual DAgger, from images | reaches 90 from state (DAPG paper); image RL 76.2 |
| pen | [99.3 (100)](adroit/pen/REPORT.md), and as good from shifted starts | reaches 90 | DAPG paper, from scratch, from state | State-to-Visual DAgger 83.7; image RL 10.5 |
| relocate | [99.3 (100)](adroit/relocate/REPORT.md) | reaches 90 | DAPG paper, from scratch, from state | State-to-Visual DAgger 48.8; image RL 0 |

Sources: [DAPG](https://arxiv.org/abs/1709.10087) Table I gives the training time to 90 % success, not a final score.
[State-to-Visual DAgger](https://arxiv.org/abs/2412.13662) Table 7 gives percentages; its teacher is trained by reinforcement learning.
With a sparse reward and no demonstrations, DAPG's baseline never learned door, hammer or relocate.
These papers may count success differently from the environment, so `run.py` prints two scores for Adroit: `success_pct`
(the goal was met at any step) and the stricter `held_pct` (met for more than 25 of the 200 steps, 20 for the pen).

Lessons that carry across hands: [lessons/](lessons/), also filed with the improvement loop.

Results are in [adroit/](adroit/README.md).

**The G1's own three-fingered hands**, at three of the DexJoCo tables, told the positions, camera tier without touch (exact in brackets):
click_mouse 100 (100), hammer_nail 100 (100), pick_bucket 99.3 (100). This pairing is ours, so it has no published score. The tables and success rules are DexJoCo's.

## Things to know about the scorers

- `obs['hinges']` (lid, trigger and door angles) is exact in every tier unless you pass `--hinges`. A camera-tier score that reads it without that flag has one perfect sense.
- `table_z` is exact in every tier but `pixels`.
- `obs['tips']` (DexJoCo) is the last finger joint. The pad is 2.9 cm further along that link, 4.3 cm for the thumb. `click_mouse/hand.py` gives pad positions.
- `--eyes covered`: an object within 9 cm of the palm or a fingertip goes unseen.
- Shadow Hand's success rule treats a rotation and its long way round as different. On BlockRotateXYZ, 20% of 400 starts need a turn of more than 180 degrees to score.
- Shadow Hand's pen: 8% of 1,000 goals fail even when the goal itself is handed in as the result, so the ceiling is about 92%.
- **Touch pays where the hand learned to turn things, and not where the plan was written.** Our written plans hold or push an object they can see, and touch added nothing measurable
  to any of them with perfect joint readings. With joints that wander, it rescued one body of five ([rough-joints](rough-joints/REPORT.md)). The Shadow Hand's practised turning reflexes do gain:
  about 2 points on BlockRotateXYZ (95% interval 0.5 to 3.4, two practice runs each), 21 points on Block after 20M practice steps (66.1 against 45.3 over 1,000 seeds) and 13 after 35M (77.8 against 64.6), and 4 on Egg (one practice run each). Practice is also faster with touch.
- Several success rules are looser than their names. Say how each win happened.

## Run it

    kit/setup.sh ~/fm && . ~/fm/v312/bin/activate        # if not ~/fm, also set FM_HOME
    python kit/run.py kit/still.py hammer_nail           # 20 development seeds
    python kit/run.py body.py TASK --confirm --out confirm.json

ALOHA also takes `--hold`, a stricter rule than the benchmark's: done, and still done for half a second.
`--blur 3` triples the camera tier's bias and jitter, to find where a body breaks once it scores 100.

See [BRIEF.md](BRIEF.md) for the rules each bench follows.
