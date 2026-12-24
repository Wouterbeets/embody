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
- **Touch against the same grasp without cells: not shown.** Carried 30 against 27, 5 kitchens differ, 4 of them for touch (p = 0.375). All 4 that the no-touch grasp missed were bananas, which also gave it trouble in development. That is a lead for a test with many thin objects, not a finding.
- **Touch does not grip more gently.** It squeezes harder after a slip, and its peak forces are higher than the fixed grip's.
- **Its one miss** (seed 128, an apple): the apple slipped out early in the carry, and the later sweeps did not get it in either.

On the development seeds 0-31: 29 finished with touch, 25 without.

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
- **`GRASP=blind`:** same grasp, cells ignored. **`GRASP=off`:** nothing is added.
- It applies on top of the lidar and wrist patches in `../sensors`. That combination has only been loaded and unit-tested, not played.

```bash
PYTHONPATH=../sensors python bench.py --body BODY --arm touch --seed 3 --out runs/x     # MuJoCo 3.3.1
python score.py runs/confirm-100-131
PYTHONPATH=../sensors python test_grasp.py BODY
```

## Limits

- One simulated kitchen type, eight object shapes, and a stand-in for the trained eye. These are not RoboCasa scores.
- Low or tall is decided by the object's name in the task text (`LOW` in grasp.py). An unknown name is treated as tall at the first try and low at the second.
- Where the cells sit on the fingers is an assumption of the sensor model.

## World versions

Development began in a world whose head camera sat 10 mm lower than the body believed. The first repair put the camera inside the head shell, and the robot saw nothing; those runs were thrown out. All numbers above come from worlds in which camera and body agree to 0.0 mm and the eye was checked to see the sink and the object. The confirmation used `plain_kitchen.py` a9a46641 and `g1_senses.py` a70f41e1. The development logs used an earlier copy with the same waist and head repair.
