# The kitchen champion on the hypothesis harness

`kitchen_world.py` serves the frozen baseline world (setup/visit.py) as an `hh` world. `propose.py` and `champion_shim.py` put the unchanged
champion (bench/kitchen60/runs/2-unknown-k54/body) behind `propose(state)`. `run.sh` starts it. First built on hypothesis-harness 33fc508, then rerun on main 73aac72, which has `steer`, `min` and a wake on every miss.

## What the harness needed

| Finding | Evidence | Way round it here |
|---|---|---|
| The published `examples/robocasa_g1.py` runs, but cannot host the champion | It sends no camera image and no motor telemetry, and takes one action per 0.5 s | `kitchen_world.py`, one line per 2 ms tick |
| `--world-overlay` fails on Ubuntu 24.04 | Its bubblewrap is 0.9: `Unknown option --overlay-src`. RoboCasa writes files next to its models, so a read-only mount fails too | Built bubblewrap 0.11.0 |
| While a bet is open the harness sends `null`, and the published world then turns the motors off | In a 16-step run with a 4-step bet, 12 steps carried no action | One bet per tick. Main fixes this with `steer` |
| Bets were exact matches on top-level keys (main now has `min`, `max` and nested keys) | The champion's own bets use >=, <=, deltas and nested keys | The champion keeps its own bet loop inside |
| So the only bet the harness sees is "the next tick arrives" | It cannot fail for a robot reason: no mind is woken, even when the robot is stuck for minutes | `propose_steer.py`, for main, bets "this task is held within 2 minutes" |
| The world and the reflex share no files | The reflex jail has no extra mounts | The camera image travels in the state |
| Every state is logged in full | About 3 MB per simulated second | None |
| With `steer`, if the open bet's name is missing from what `propose` returns, no action is sent until the bet runs out, and nothing is logged. **Still so on main** | `stale_name.py` shows it in 12 steps. Here a one-tick name slip left the robot without actions for two minutes, twice, and CloseDrawer took 130 s instead of 9 s | Name the bet by something that cannot change while it is open (here, the count of tasks held) |

## Runs

Same frozen settings as the baseline. One run each, so read the times loosely. Receipts are in `receipts/`.

| Kitchen | Harness | Bet | Held | Stopped | What the harness did |
|---|---|---|---:|---|---|
| 54 | 33fc508 | next tick arrives | 6/8 | 900 s cap, stuck on OpenCabinet from 123 s | 449,999 bets kept, 0 missed. It never noticed the 13-minute stall |
| 36 | 73aac72 | this task held within 2 min | 6 | planned 240 s cap, 6 held by 198 s, 0 falls | 6 bets kept, 0 missed |
| 42 | 73aac72 | this task held within 2 min | 0 | planned 135 s cap | Bet missed at 120.0 s, wake raised (`miss`). No mind was attached, so nothing was repaired |

A first Kitchen 36 run on the older `pick` version is left out: my adapter renamed its open bet, so the robot got no actions for minutes (last row above).
That stall is fixed in the harness from 5443542 on: a `steer` bet that is no longer proposed now counts as missed at once. The runs here predate that fix.

Kitchen 54 without the harness, for comparison: 8/8 in 197 s (scored), then 8/8 in 284 s with 1 fall(s) (unscored repeat, `../rest/k54-repeat.json`). OpenCabinet took 68.2 s in the repeat and 47 s in the scored visit. Visits vary a lot, so one stall under the harness does not show that the harness caused it.
