# The precise walk inside body-v5: more exact feet, no gain on the task

**Result: do not merge it for counter to sink.** On 28 seeds body-v5 held 26 and the joined body 25, and the joined one started the hand 1.7 to 1.9 s later. Nobody fell in any run.

Joined body = a copy of body-v5: walk-a to about half a metre, then the walk-b stepper to the exact footprints, then `stance.py`.

## Counter to sink (`bench_tasks.py`)

Times are the file save times, 24 December, UTC. "Own" seeds are 100-113, "fresh" seeds are 200-213. Errors are medians, sideways / depth.

| Run (file tag) | Saved | Held | Median time | Hand starts | Pelvis error | Soles error | Worst foot turn |
|---|---|---|---|---|---|---|---|
| body-v5, own (`base`) | 17:08 | 13/14 | 13.8 s | 5.77 s | 3.97 / 0.36 cm | 6.4 / 1.2 cm | 3.6° |
| joined, own (`new_same`) | 17:38 | 13/14 | 15.9 s | 7.62 s | 0.15 / 1.11 cm | 0.84 / 0.59 cm | 0.38° |
| body-v5, fresh (`base_f`) | 17:33 | 13/14 | 14.5 s | 5.80 s | 4.43 / 0.28 cm | 5.8 / 0.8 cm | 4.1° |
| joined, fresh (`new_f`) | 17:36 | 12/14 | 15.65 s | 7.48 s | 0.19 / 1.20 cm | 0.88 / 0.67 cm | 0.35° |

Two other versions were tried, so the joined body had three goes at this task:
- `n1` (17:11, own seeds): the first try, with the delivered walk-b weights. 12/14, 17.6 s. Those weights had only trained with their own arm motion and did not settle with arms tucked.
- `new_f_near` (17:41, fresh seeds): the switch at 0.25 m instead of 0.5 m. 13/14, 17.3 s, so slower still.

Misses: 109 and 213 (both bananas) fail with both bodies. The joined body also missed 201 (a can).

Full bench of the joined body (`bench_full_new.json`, 17:42): **49/49**. It does not use the precise walk in those trials, so this only shows that nothing else broke.

## How to read it

- One seed of difference in 28 is noise. What holds is that there is no sign of a gain, and that it is slower.
- body-v5 accepts up to 5 cm of error and moves its plan while walking, so part of its 4 cm is allowed, not a failure of the walk. The arm evidently makes up for it here.
- The precise stance could matter where the feet must be exact, such as handles or buttons. That is untested.

## The weights in `body/precise.npz`

Trained on (run10, 45.7 M steps) with someone else controlling the arms in 55% of segments (`env.py`). In `why.py` it then arrived 12 of 12 with tucked arms, against 0 of 12 before (read from the screen, not saved).
On its own (`results/precise_alone/`, 17:45 to 17:47) it is slightly less exact than the delivered weights: 64/64 arrive, 56 inside 1 cm and 1° (delivered: 61); pulls 63/64 (60); push 7/8 and walk 9/9 (same). So `../walk.npz` stays the delivered walk; use `body/precise.npz` with `body/stepper.py` when another part holds the arms.

## Files

`body/`: the files that differ from body-v5 (`tasks.py` differs only by logging where the feet landed). `tasks_base_measured.py`: the same logging for plain body-v5. `tb.sh`, `why.py`: how the runs were made. `results/`: every run above.
