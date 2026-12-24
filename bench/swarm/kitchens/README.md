# Kitchens

One unchanged robot body, ten kitchens, no help. The body is [`bench/kitchen60/runs/2-unknown-k54/body`](../../kitchen60/runs/2-unknown-k54/body). The kitchens are the ten left out when its vision was trained: 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60.

Two of them are not new to it. The body was developed in kitchens 1 to 11 overnight, so it was fixed in Kitchen 6 (with object placement seed 42; here it is 777). It was also fixed in Kitchen 54, with the same seed as here. The other eight are first visits.

Each kitchen gets one visit: 8 tasks in a fixed order, each starting with the robot lying on the floor. A task counts once it stays done for 500 ticks (1 second). The next task only begins when the last one counts, so a task the body cannot do ends the score there. A visit stops after 8 tasks or 900 simulated seconds.

## Results

**54 of 80 tasks held: 16 of 16 in the two kitchens it had been in before, 38 of 64 in the eight new ones.** Four kitchens were cleared completely, two of them new (36 and 48). There were 4 falls in all.

This is one visit per kitchen, and visits vary: a second visit to Kitchen 54 was still at 6 tasks after 300 seconds, where the one below had finished. A third cleared all 8 in 284 seconds, with a fall ([receipt](rest/k54-repeat.json)). The second one ran under the hypothesis harness, see [hh-adapter](hh-adapter/).

| Kitchen | Visited before | Held | Falls | Invalid ticks | Simulated time | Ended because | Slowest task held | Stopped at |
|---:|---|---:|---:|---:|---:|---|---|---|
| 6 | yes, overnight | 8/8 | 0 | 0 | 401 s | all_held | TurnOnSinkFaucet, 186 s |  |
| 12 | no | 0/8 | 0 | 0 | 900 s | cap |  | OpenDrawer |
| 18 | no | 4/8 | 1 | 17663 | 170 s | left_the_world | StartCoffeeMachine, 19 s | OpenMicrowave |
| 24 | no | 6/8 | 0 | 13 | 900 s | cap | TurnOnSinkFaucet, 39 s | OpenCabinet |
| 30 | no | 6/8 | 0 | 0 | 900 s | cap | OpenMicrowave, 42 s | OpenCabinet |
| 36 | no | 8/8 | 1 | 40 | 834 s | all_held | TurnOnSinkFaucet, 551 s |  |
| 42 | no | 0/8 | 0 | 0 | 900 s | cap |  | OpenDrawer |
| 48 | no | 8/8 | 2 | 8 | 859 s | all_held | TurnOnSinkFaucet, 482 s |  |
| 54 | yes, twice | 8/8 | 0 | 7 | 197 s | all_held | OpenCabinet, 47 s |  |
| 60 | no | 6/8 | 0 | 11 | 900 s | cap | TurnOnSinkFaucet, 45 s | OpenCabinet |

**Kitchens 12 and 42** score 0 because the first drawer never opened, which says nothing about their other seven tasks. In Kitchen 42 the body was at the right drawer, aiming within about 5 cm of a small round knob, and missed 58 times; with another style's bar handles it opened a drawer there in 13 seconds ([k42-knob](k42-knob/)). In Kitchen 12 the body spent the whole visit pulling the drawer next to the right one. See [k12-drawer](k12-drawer/).

**Kitchen 18** ended early for an odd reason. For the two microwave tasks the robot starts on the floor in front of a doorway. It stumbled back through the doorway while getting up, and the simulator has no floor on the other side, so it could not return. Nearly all its invalid ticks come from after that. The same happened in both unscored retries in [rest](rest/), one for each microwave task. Started directly at the last two tasks, it held both.

**Kitchens 24, 30 and 60** stopped at the cabinet. See [k24-k30-cabinet](k24-k30-cabinet/) and [k48-k60](k48-k60/).

### Tasks the visits never reached

Run separately afterwards in the same scenes, and not part of the score. The body starts fresh in these, without what it saw earlier in the visit.

| Kitchen | Tasks tried | Held | Not held |
|---:|---:|---:|---|
| 12 | 7 | 6 | OpenCabinet, stopped by hand after 272 s on it |
| 18 | 4 | 2 | both microwave tasks, lost through the doorway |
| 42 | 6 | 5 | OpenCabinet; CloseDrawer was not tried |

So the cabinet is the most common obstacle: it stopped the body in five of the ten kitchens, 12 and 42 included.

Print the table again with `python3 table.py`.

## How to run one

On a fresh Ubuntu cloud machine, as root, with this repository at `/home/user/embody`:

```bash
bash /home/user/embody/bench/swarm/kitchens/setup/setup.sh        # about 2 minutes, 12 GB of disk
MUJOCO_GL=egl /home/user/sim/venv/bin/python /home/user/embody/bench/swarm/kitchens/setup/visit.py \
  --body /home/user/embody/bench/kitchen60/runs/2-unknown-k54/body --layout 6 --out /home/user/runs/k06
```

No GPU is needed. A visit uses about 6 GB of memory and runs at about 70 ticks a second on a 4-core machine, so a full 900 simulated seconds take up to 2 hours. The simulator's kitchen files are downloaded from RoboCasa and are not in this repository.

## What differs from the original runs

- **Time.** The original ran in real time on a machine with an RTX 4090. Here the simulator waits for the body on every tick. Only simulated seconds can be compared, and scene loading is not counted.
- **Eyes.** The body's vision runs beside its control loop. Because simulated time passes more slowly here, each picture reaches the body after fewer ticks than it did in real time, which may help it. The same visit can also come out slightly differently twice.
- **Floor.** The published harness thickens the floor only where it is named `floor_room_*`, as in kitchens 1 to 10. Kitchens above 10 call it `floor_1_room_*`, so the feet sank in. In Kitchen 54 the champion fell twice within 20 seconds that way, and held its first task without a fall once this was corrected. `visit.py` corrects it by default, and `--floor asis` restores the published behaviour. See [floor-fault](floor-fault/).
- **Simulator version.** The original commit was not recorded. This uses robosuite `96da5da` and RoboCasa `c95a22c`, the RoboCasa branch that knows how to place this robot in a kitchen; the main branch cannot.
