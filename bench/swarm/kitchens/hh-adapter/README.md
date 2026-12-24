# The kitchen champion on the hypothesis harness

`kitchen_world.py` serves the frozen baseline world (setup/visit.py) as an `hh` world. `propose.py` and `champion_shim.py` put the unchanged
champion (bench/kitchen60/runs/2-unknown-k54/body) behind `propose(state)`. `run.sh` starts it. Harness: hypothesis-harness 33fc508.

## What the harness needed

| Finding | Evidence | Way round it here |
|---|---|---|
| The published `examples/robocasa_g1.py` runs, but cannot host the champion | It sends no camera image and no motor telemetry, and takes one action per 0.5 s | `kitchen_world.py`, one line per 2 ms tick |
| `--world-overlay` fails on Ubuntu 24.04 | Its bubblewrap is 0.9: `Unknown option --overlay-src`. RoboCasa writes files next to its models, so a read-only mount fails too | Built bubblewrap 0.11.0 |
| While a bet is open the harness sends `null`, and the published world then turns the motors off | In a 16-step run with a 4-step bet, 12 steps carried no action | One bet per tick. `pick` fixes this with `steer` |
| Bets are exact matches on top-level keys | The champion's own bets use >=, <=, deltas and nested keys | The champion keeps its own bet loop inside |
| So the only bet the harness sees is "the next tick arrives" | It cannot fail for a robot reason: no mind is woken, even when the robot is stuck for minutes | `propose_pick.py` bets "this task is held within 2 minutes" |
| The world and the reflex share no files | The reflex jail has no extra mounts | The camera image travels in the state |
| Every state is logged in full | About 3 MB per simulated second | None |
