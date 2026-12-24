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
- **What this leaves standing:** the touch grasp against the champion on seeds 100-131. The gain there is the grasp motion's as far as these tests can tell. `trust` has not been played on those seeds or against the champion.
- `trust` lives in `bench_thin.py`; grasp.py is unchanged, so `GRASP=blind` still has the faulty rule.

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
PYTHONPATH=../sensors python test_grasp.py BODY
```

## Limits

- One simulated kitchen type, eight object shapes, and a stand-in for the trained eye. These are not RoboCasa scores.
- Low or tall is decided by the object's name in the task text (`LOW` in grasp.py). An unknown name is treated as tall at the first try and low at the second.
- Where the cells sit on the fingers is an assumption of the sensor model.

## World versions

Development began in a world whose head camera sat 10 mm lower than the body believed. The first repair put the camera inside the head shell, and the robot saw nothing; those runs were thrown out. All numbers above come from worlds in which camera and body agree to 0.0 mm and the eye was checked to see the sink and the object. The confirmation used `plain_kitchen.py` a9a46641 and `g1_senses.py` a70f41e1. The development logs used an earlier copy with the same waist and head repair.
