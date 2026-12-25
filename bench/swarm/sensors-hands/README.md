# A grasp for counter-to-sink, with and without touch

The K54 champion pushes the object along the worktop into the sink. This module lets it pick the object up, carry it over the rim and drop it in the basin, using the 33 touch cells in each hand.

## Result on 32 fresh kitchens (seeds 100-131)

Rules and code were pushed before the first of these seeds was played ([PREREG.md](PREREG.md)). Plain MuJoCo kitchen, 90 simulated seconds, one run per seed and arm.

| arm | finished | carried over the rim | finished at the first try | median time | highest contact force: median, worst |
|---|---|---|---|---|---|
| champion (pushes) | 24 / 32 | 0 | 19 | 23.2 s | 15 N, 56 N |
| grasp, cells ignored | 28 / 32 | 27 | 28 | 24.1 s | 16 N, 21 N |
| grasp with touch | **31 / 32** | **30** | **31** | 23.8 s | 21 N, 42 N |

No falls in any arm.

- **Touch grasp against champion: confirmed.** It alone finished 8 kitchens, the champion alone 1 (p = 0.039).
- **Touch against the same grasp without cells: not shown.** Carried 30 against 27, 5 kitchens differ, 4 of them for touch (p = 0.375). All 4 that the no-touch grasp missed were bananas. A faulty rule of the no-touch arm causes that, see the next section.
- **Touch does not grip more gently.** It squeezes harder after a slip, and its peak forces are higher than the fixed grip's.
- **Its one miss** (seed 128, an apple): the apple slipped out early in the carry, and the later sweeps did not get it in either.

On the development seeds 0-31: 29 finished with touch, 25 without.

## Does touch itself help? Not shown, on 64 kitchens with thin objects (seeds 500-563)

Rules pushed first ([PREREG-THIN.md](PREREG-THIN.md)). Targets: banana, carrot, cucumber, snack bar, 16 of each.

| arm | carried over the rim | finished | banana | bar | carrot | cucumber |
|---|---|---|---|---|---|---|
| no touch, as above (`blind`) | 0 / 64 | 13 / 64 | 0 | 0 | 0 | 0 |
| no touch, faulty rule removed (`trust`) | **44 / 64** | **55 / 64** | 10 | 10 | 16 | 8 |
| touch | 38 / 64 | 47 / 64 | 8 | 11 | 11 | 8 |

The four last columns count carried, of 16.

- **The faulty rule:** without cells, grasp.py calls the hand empty when the fingers pass a fixed angle. They pass it around a thin thing too, so the hand puts down what it holds ([WHY.md](runs/thin-500-563/WHY.md)).
- **Touch beats `blind`** (38 kitchens to 0), but that measures the rule. Against `trust` it carried 2 that `trust` did not, and `trust` 8 that touch did not (p = 0.11). By the rule fixed beforehand, touch is not shown to help; the count leans the other way.
- **What this leaves standing:** the touch grasp against the champion on seeds 100-131. The grasp motion alone also beats the champion, see the next section.
- `trust` lives in `bench_thin.py`; grasp.py is unchanged, so `GRASP=blind` still has the faulty rule.

## The corrected grasp without touch beats the champion (seeds 700-795)

Rules pushed first ([PREREG-FAIR.md](PREREG-FAIR.md)). 96 kitchens, the usual eight objects, no touch, lidar or wrist cameras in either arm.

| arm | finished | carried over the rim | first try | median time | highest contact force: median, worst |
|---|---|---|---|---|---|
| champion (pushes) | 75 / 96 | 0 | 70 | 21.4 s | 12 N, 70 N |
| grasp without touch, corrected (`fair`) | **89 / 96** | **87** | **86** | 23.7 s | 15 N, 23 N |

- **Confirmed:** 20 kitchens only the grasp finished, 6 only the champion (p = 0.009). No falls.
- **Where the gain is:** cans and cups 12 of 12 each against 7 of 12, bananas 9 against 5. The other objects are level to within one. These counts are small and were not part of the rule.
- **Its 7 misses:** 3 bananas, 2 apples, a potato, a sponge.
- **Not a test of touch.** The touch grasp was not played on these seeds.
- `fair` lives in `bench_fair.py`: `GRASP=blind` with the empty-hand rule for picking from above removed. grasp.py itself still has that rule.

## In real RoboCasa kitchens the gain does not hold (layouts 13-59, seed 4242)

Rules pushed first ([PREREG-REAL.md](PREREG-REAL.md)). 40 kitchens, the sink task alone, 120 simulated seconds, real object shapes and the body's own trained eye. No tuning for them. Every kitchen: [RESULT.md](runs/real-13-59/RESULT.md).

| body | finished | carried over the rim | median time when finished | falls |
|---|---|---|---|---|
| champion (pushes) | **30 / 40** | 0 | 22.0 s | 3 |
| grasp without touch, corrected (`fair`) | 24 / 40 | 15 | 41.5 s | 1 |

- **The call: not shown either way.** 4 kitchens only the grasp finished, 10 only the champion (p = 0.18). The count leans to the champion.
- **The grasp was slower.** It was done sooner in 7 kitchens, the champion in 27 (p = 0.0008). This was reported beside the rule, not part of it.
- **Why, as far as the logs show:** in the 24 kitchens open for study the first grasp worked in 6 and missed in 18. In the plain kitchen it finished 86 of 96 at the first try.
- **So the plain-kitchen win is a plain-kitchen win.** Do not put this grasp in the champion as it is.
- `fair_grasp.py` and `make_fair_body.py` build the body that was played; `run_real.sh` plays the test.

## Tuned for real object shapes, the grasp ties with the push (exam kitchens, seeds 9101-9103)

Rules and code pushed first ([PREREG-FIRST.md](PREREG-FIRST.md)). 16 RoboCasa kitchens set aside beforehand, 3 seeds each, 120 simulated seconds. Every scene: [RESULT.md](runs/first-exam/RESULT.md).

| body | in the sink on the first go | finished | carried over the rim | median time when finished | falls |
|---|---|---|---|---|---|
| champion (pushes) | 26 / 48 | 36 | 1 | 23.3 s | 0 |
| new grasp (`grasp_real.py`) | 26 / 48 | 32 | 15 | 24.8 s | 0 |
| new grasp's body, pushing only | 25 / 48 | **37** | 1 | 22.9 s | 0 |

- **The call: not shown either way.** On the first go, 8 scenes only the grasp, 8 only the champion (p = 1).
- **It does not finish more.** 6 scenes only the grasp, 10 only the champion (p = 0.45).
- **The better aim did not show either.** Pushing with it equals the champion.
- **Do not put this grasp in the champion.** The push stays.
- **Against the first grasp:** that one landed on the first go in 6 of 24 free kitchens. The scenes differ, so the improvement is likely but was not tested.
- **Practice looked a little better than the exam:** 7 of the first 9 practice visits with the last new seed landed on the first go, then one more missed, and the batch was stopped there.
- **Unfinished:** why the grasp misses in these kitchens is not known. The exam logs were not opened.
- `make_real_body.py` builds the body, `run_first.sh` plays the test, `score_first.py` scores it.

## How it works

- **From above** (`grasp_top`, low things): the hand comes down until the arm feels the worktop, then thumb and fingers close along it. The side that touches first waits for the other. The thumb then stays put and the fingers push against it.
- **From the side** (`grasp_side`, tall things): the open hand moves toward the sink until the palm feels something. If only the fingers do, or nothing does, it reaches 3 cm further in.
- **With cells:** each finger is pressed until it feels about 4 N, more after a slip. Closed on nothing: the hand moves to the side that felt something and tries again. Lost during the lift: it goes back down once more. Lost over the basin: it lets go.
- **Two grasps at most**, then the champion's sweeps take over.

## Use

`grasp.py` plus three changed lines in tasks.py:

```bash
cp grasp.py BODY/ && patch -d BODY -p1 < motor.patch      # or: python make_body.py CHAMPION BODY
```

- **No `state["senses"]["tactile"]`:** the grasp is not offered. On 8 seeds every joint command was identical to the champion's (`runs/nokey`).
- **`GRASP=blind`:** same grasp, cells ignored, with the faulty empty-hand rule described above. **`GRASP=off`:** nothing is added.
- It applies on top of the lidar and wrist patches in `../sensors`. That combination has only been loaded and unit-tested, not played.

```bash
PYTHONPATH=../sensors python bench.py --body BODY --arm touch --seed 3 --out runs/x     # MuJoCo 3.3.1
python score.py runs/confirm-100-131
PYTHONPATH=../sensors python bench_thin.py --body BODY --arm trust --seed 500 --out runs/x     # touch, blind or trust
python score_thin.py runs/thin-500-563
PYTHONPATH=../sensors python bench_fair.py --body BODY --arm fair --seed 700 --out runs/x      # champion: the champion's own body
python score_fair.py runs/fair-700-795
PYTHONPATH=../sensors python test_grasp.py BODY
```

## Limits

- One simulated kitchen type, eight object shapes, and a stand-in for the trained eye. Those are not RoboCasa scores, and the win over the champion did not carry over to RoboCasa.
- Low or tall is decided by the object's name in the task text (`LOW` in grasp.py). An unknown name is treated as tall at the first try and low at the second.
- Where the cells sit on the fingers is an assumption of the sensor model.

## World versions

Development began in a world whose head camera sat 10 mm lower than the body believed. The first repair put the camera inside the head shell, and the robot saw nothing; those runs were thrown out. All numbers above come from worlds in which camera and body agree to 0.0 mm and the eye was checked to see the sink and the object. The confirmation used `plain_kitchen.py` a9a46641 and `g1_senses.py` a70f41e1. The development logs used an earlier copy with the same waist and head repair.
