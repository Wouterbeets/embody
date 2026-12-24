# Kitchens

One robot body, kitchens it has never seen, no help. The body is the unchanged champion, [`bench/kitchen60/runs/2-unknown-k54/body`](../../kitchen60/runs/2-unknown-k54/body). The kitchens are the ones held out of its training: 6, 12, 18, 24, 30, 36, 42, 48, 54 and 60. It has already visited 54, and was fixed there, so 54 is not a first visit.

Each kitchen gets one visit: 8 tasks in a fixed order, each starting with the robot lying on the floor. A task counts once it stays done for 500 ticks (1 second). The next task only begins when the last one counts, so a task the body cannot do ends the score there. A visit stops after 8 tasks or 900 simulated seconds.

## Results

Visits are running. Each finished one adds a receipt to `receipts/`, and `python3 table.py` prints the table.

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
